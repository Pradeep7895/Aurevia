"""Builds full price quotes and per-room-type availability for a hotel and stay."""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import Addon, Coupon, Hotel, RatePlan, User
from app.models.enums import HotelStatus, PaymentOption
from app.schemas.booking import QuoteRequest, RoomSelection
from app.services import deals, pricing
from app.services.coupons import validate_coupon
from app.services.inventory import (
    Band,
    FreeRoom,
    HotelPricing,
    caps_of,
    free_rooms,
    load_pricing,
    plan_of,
)
from app.services.risk import guest_risk


@dataclass
class PricedRoom:
    selection: RoomSelection
    band: Band
    floor_guaranteed: bool
    occupancy: pricing.Occupancy
    line: pricing.RoomLine
    plan: RatePlan


@dataclass
class Quote:
    hotel: Hotel
    ctx: HotelPricing
    rooms: list[PricedRoom]
    addons: list[dict[str, Any]]
    totals: pricing.Totals
    payable_now: int
    coupon: Coupon | None
    cancellation: dict[str, Any]
    nights: int
    points_used: int = 0
    deal: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        t = self.totals
        return {
            "hotel_id": str(self.hotel.id),
            "nights": self.nights,
            "rooms": [
                {
                    "room_type_id": str(r.selection.room_type_id),
                    "room_type_name": self.ctx.room_types[r.selection.room_type_id].name,
                    "rate_plan_id": str(r.plan.id),
                    "rate_plan_name": r.plan.name,
                    "meal_plan": r.plan.meal_plan.value,
                    "refundable": r.plan.refundable,
                    "floor_band": r.band.code,
                    "floor_band_label": r.band.label,
                    "floor_guaranteed": r.floor_guaranteed,
                    "adults": r.selection.adults,
                    "children_ages": r.selection.children_ages,
                    "extra_beds": r.occupancy.extra_beds,
                    "nights": [{"date": d.isoformat(), "price": p} for d, p in r.line.nights],
                    "subtotal": r.line.subtotal,
                    "tax": r.line.tax,
                }
                for r in self.rooms
            ],
            "addons": self.addons,
            "room_subtotal": t.room_subtotal,
            "addons_subtotal": t.addons_subtotal,
            "subtotal": t.subtotal,
            "discount": t.discount,
            "coupon_code": self.coupon.code if self.coupon else None,
            "points_used": self.points_used,
            "points_discount": self.points_used * pricing.POINT_VALUE,
            "deal": self.deal,
            "tax": t.tax,
            "total": t.total,
            "payable_now": self.payable_now,
            "due_at_hotel": t.total - self.payable_now,
            "cancellation": self.cancellation,
        }


async def get_bookable_hotel(session: AsyncSession, hotel_id: uuid.UUID) -> Hotel:
    hotel = await session.get(Hotel, hotel_id)
    if hotel is None or hotel.status != HotelStatus.APPROVED:
        raise NotFoundError("Hotel not found")
    return hotel


def _band_rooms(free: list[FreeRoom], band: Band) -> list[FreeRoom]:
    return [r for r in free if band.contains(r.floor)]


def cheapest_band_with_rooms(ctx: HotelPricing, free: list[FreeRoom], need: int) -> Band | None:
    bands = ctx.bands or [Band("all", "Any floor", 0, 999, 100)]
    for band in sorted(bands, key=lambda b: (b.multiplier_pct, b.min_floor)):
        if len(_band_rooms(free, band)) >= need:
            return band
    return None


async def build_quote(
    session: AsyncSession,
    req: QuoteRequest,
    user_id: uuid.UUID | None,
    *,
    check_availability: bool = True,
    exclude_booking: uuid.UUID | None = None,
    lock_coupon: bool = False,
    fixed_discount: int | None = None,
) -> Quote:
    """`lock_coupon` (checkout) also locks the guest's points balance; `fixed_discount` carries an
    existing booking's discount over instead of re-applying its coupon and points."""
    hotel = await get_bookable_hotel(session, req.hotel_id)
    ctx = await load_pricing(session, hotel, req.check_in, req.check_out)
    nights = (req.check_out - req.check_in).days

    free = (
        await free_rooms(
            session,
            [hotel.id],
            req.check_in,
            req.check_out,
            exclude_booking=exclude_booking,
        )
        if check_availability
        else {}
    )
    # rooms already claimed by earlier selections in this request, per (room type, band)
    claimed: dict[tuple[uuid.UUID, str], int] = {}

    priced: list[PricedRoom] = []
    for sel in req.rooms:
        rt = ctx.room_types.get(sel.room_type_id)
        if rt is None:
            raise AppError("INVALID_ROOM", "This room type isn't available.")
        plan = next((p for p in rt.rate_plans if p.id == sel.rate_plan_id and p.is_active), None)
        if plan is None:
            raise AppError("INVALID_PLAN", "This rate plan isn't available.")
        restriction = pricing.stay_restriction(req.check_in, req.check_out, ctx.context(rt.id))
        if restriction:
            raise AppError("STAY_RESTRICTED", restriction)
        occ = pricing.occupancy_for(
            caps_of(rt), pricing.Party(sel.adults, tuple(sel.children_ages)), ctx.child_rules
        )
        if not occ.fits:
            raise AppError("OCCUPANCY_EXCEEDED", f"{rt.name}: {occ.reason}")

        guaranteed = sel.floor_band is not None
        type_free = free.get(rt.id, [])
        bands = sorted(
            ctx.bands or [Band("all", "Any floor", 0, 999, 100)],
            key=lambda b: (b.multiplier_pct, b.min_floor),
        )

        def remaining(b: Band, rt_id: uuid.UUID = rt.id, tf: list[FreeRoom] = type_free) -> int:
            return len(_band_rooms(tf, b)) - claimed.get((rt_id, b.code), 0)

        if guaranteed:
            chosen = ctx.band(sel.floor_band)
            if chosen is None:
                raise AppError("INVALID_FLOOR", "Unknown floor band.")
            if check_availability and remaining(chosen) < 1:
                raise AppError(
                    "FLOOR_UNAVAILABLE",
                    f"No {rt.name} rooms left on {chosen.label.lower()}.",
                    409,
                )
        elif check_availability:
            found = next((b for b in bands if remaining(b) >= 1), None)
            if found is None:
                raise AppError(
                    "ROOM_UNAVAILABLE",
                    f"Not enough {rt.name} rooms left for these dates.",
                    409,
                )
            chosen = found
        else:
            chosen = bands[0]
        band = chosen
        claimed[(rt.id, band.code)] = claimed.get((rt.id, band.code), 0) + 1

        nights_prices = pricing.nightly_prices(
            caps_of(rt),
            plan_of(plan),
            band.multiplier_pct,
            occ,
            req.check_in,
            req.check_out,
            ctx.context(rt.id),
        )
        priced.append(
            PricedRoom(
                selection=sel,
                band=band,
                floor_guaranteed=guaranteed,
                occupancy=occ,
                line=pricing.room_line(nights_prices, ctx.gst_slabs),
                plan=plan,
            )
        )

    persons = sum(r.occupancy.persons_eating for r in priced)
    addon_rows: list[dict[str, Any]] = []
    if req.addons:
        addons = {
            a.id: a
            for a in (
                await session.scalars(
                    select(Addon).where(
                        Addon.id.in_([a.addon_id for a in req.addons]),
                        Addon.hotel_id == hotel.id,
                        Addon.is_active.is_(True),
                    )
                )
            ).all()
        }
        for sel_addon in req.addons:
            addon = addons.get(sel_addon.addon_id)
            if addon is None:
                raise AppError("INVALID_ADDON", "One of the selected add-ons isn't available.")
            amount = pricing.addon_amount(
                addon.pricing_unit.value, addon.price, sel_addon.quantity, nights, persons
            )
            addon_rows.append(
                {
                    "addon_id": str(addon.id),
                    "name": addon.name,
                    "quantity": sel_addon.quantity,
                    "unit": addon.pricing_unit.value,
                    "unit_price": addon.price,
                    "total": amount,
                }
            )

    addons_total = sum(a["total"] for a in addon_rows)
    pre_discount = sum(r.line.subtotal for r in priced) + addons_total
    coupon: Coupon | None = None
    discount = 0
    points_used = 0
    deal_row: dict[str, Any] | None = None
    if fixed_discount is not None:
        discount = min(fixed_discount, pre_discount)
    else:
        deal = deals.best_deal(
            await deals.active_deals(session, hotel.id), req.check_in, req.check_out, date.today()
        )
        if deal is not None:
            amount = pricing.round_rupee(pre_discount * deal.discount_pct / 100)
            deal_row = {"name": deal.name, "discount_pct": deal.discount_pct, "amount": amount}
            discount = amount
        if req.coupon_code:
            coupon, coupon_amount = await validate_coupon(
                session,
                req.coupon_code,
                user_id,
                hotel.id,
                pre_discount - discount,
                for_update=lock_coupon,
            )
            discount += coupon_amount
        if req.use_points and user_id is not None:
            stmt = select(User.loyalty_points).where(User.id == user_id)
            balance = int(
                await session.scalar(stmt.with_for_update() if lock_coupon else stmt) or 0
            )
            points_used = max(0, min(balance, (pre_discount - discount) // pricing.POINT_VALUE))
            discount += points_used * pricing.POINT_VALUE
    totals = pricing.totals([r.line for r in priced], addons_total, ctx.addon_gst_pct, discount)

    option = req.payment_option
    if option == PaymentOption.PAY_AT_HOTEL and not hotel.pay_at_hotel_enabled:
        raise AppError("PAYMENT_OPTION_UNAVAILABLE", "This hotel doesn't accept pay-at-hotel.")
    if option == PaymentOption.PART and not hotel.part_pay_enabled:
        raise AppError("PAYMENT_OPTION_UNAVAILABLE", "This hotel doesn't accept part payment.")
    if option == PaymentOption.PAY_AT_HOTEL and user_id is not None and fixed_discount is None:
        risk = (await guest_risk(session, {user_id}))[user_id]
        if risk["level"] == "high":
            raise AppError(
                "PAY_ONLINE_REQUIRED",
                "Pay-at-hotel isn't available for this booking. Please pay online.",
            )
    now_amount = pricing.payable_now(totals.total, option.value, hotel.part_pay_pct)

    # the strictest policy across the selected plans applies to the whole booking
    def strictness(p: Any) -> int:
        if not p.is_refundable:
            return 10**6
        return max((int(r.get("hours_before", 0)) for r in p.rules), default=0)

    strictest = max((r.plan.cancellation_policy for r in priced), key=strictness)
    deadline = pricing.free_cancellation_until(req.check_in, hotel.check_in_time, strictest.rules)
    cancellation = {
        "policy_id": str(strictest.id),
        "code": strictest.code,
        "name": strictest.name,
        "description": strictest.description,
        "rules": strictest.rules,
        "is_refundable": strictest.is_refundable,
        "free_until": deadline.isoformat() if deadline else None,
    }
    return Quote(
        hotel=hotel,
        ctx=ctx,
        rooms=priced,
        addons=addon_rows,
        totals=totals,
        payable_now=now_amount,
        coupon=coupon,
        cancellation=cancellation,
        nights=nights,
        points_used=points_used,
        deal=deal_row,
    )


async def room_availability(
    session: AsyncSession,
    hotel: Hotel,
    check_in: date,
    check_out: date,
    parties: list[pricing.Party],
) -> dict[str, Any]:
    """Every room type with free counts and prices per floor band and rate plan.

    Prices are for the first requested room's party; `fits` says which requested rooms the
    type can hold.
    """
    ctx = await load_pricing(session, hotel, check_in, check_out)
    free = await free_rooms(session, [hotel.id], check_in, check_out)
    party = parties[0] if parties else pricing.Party(2)
    bands = ctx.bands or [Band("all", "Any floor", 0, 999, 100)]
    result = []
    options: list[pricing.RoomOption] = []
    for rt in sorted(ctx.room_types.values(), key=lambda r: r.base_price):
        type_free = free.get(rt.id, [])
        rctx = ctx.context(rt.id)
        restriction = pricing.stay_restriction(check_in, check_out, rctx)
        caps = caps_of(rt)
        occ = pricing.occupancy_for(caps, party, ctx.child_rules)
        fits = [pricing.occupancy_for(caps, p, ctx.child_rules).fits for p in parties]
        band_rows: list[dict[str, Any]] = []
        for band in bands:
            band_free = len(_band_rooms(type_free, band))
            plans: list[dict[str, Any]] = []
            for plan in sorted(rt.rate_plans, key=lambda p: (p.meal_plan.value, not p.refundable)):
                if not plan.is_active:
                    continue
                prices = pricing.nightly_prices(
                    caps, plan_of(plan), band.multiplier_pct, occ, check_in, check_out, rctx
                )
                total = sum(p for _, p in prices)
                plans.append(
                    {
                        "rate_plan_id": str(plan.id),
                        "name": plan.name,
                        "meal_plan": plan.meal_plan.value,
                        "refundable": plan.refundable,
                        "policy": plan.cancellation_policy.name,
                        "policy_description": plan.cancellation_policy.description,
                        "total": total,
                        "avg_nightly": total // max(1, len(prices)),
                    }
                )
            band_rows.append(
                {
                    "code": band.code,
                    "label": band.label,
                    "multiplier_pct": band.multiplier_pct,
                    "available": band_free,
                    "plans": plans,
                }
            )
        cheapest = min(
            (p["avg_nightly"] for b in band_rows if b["available"] for p in b["plans"]),
            default=None,
        )
        if cheapest is not None and not restriction:
            options.append(pricing.RoomOption(str(rt.id), caps, len(type_free), cheapest))
        result.append(
            {
                "room_type_id": str(rt.id),
                "name": rt.name,
                "category": rt.category.value,
                "description": rt.description,
                "size_sqft": rt.size_sqft,
                "bed_type": rt.bed_type.value,
                "max_adults": rt.max_adults,
                "max_children": rt.max_children,
                "max_occupancy": rt.max_occupancy,
                "extra_beds_allowed": rt.extra_beds_allowed,
                "amenities": [
                    {"code": a.code, "name": a.name, "icon": a.icon} for a in rt.amenities
                ],
                "photos": [p.url for p in rt.photos if p.room_type_id == rt.id],
                "available": 0 if restriction else len(type_free),
                "restriction": restriction,
                "fits": fits,
                "occupancy_note": occ.reason,
                "extra_beds_needed": occ.extra_beds if occ.fits else None,
                "from_price": cheapest,
                "bands": band_rows,
            }
        )
    total_adults = sum(p.adults for p in parties) or 2
    all_kids = [a for p in parties for a in p.children_ages]
    suggestions = pricing.suggest_combinations(total_adults, all_kids, options, ctx.child_rules)
    names = {str(rt.id): rt.name for rt in ctx.room_types.values()}
    for s in suggestions:
        for r in s["rooms"]:
            r["room_type_name"] = names[r["key"]]
            r["room_type_id"] = r.pop("key")
    return {
        "hotel_id": str(hotel.id),
        "check_in": check_in.isoformat(),
        "check_out": check_out.isoformat(),
        "nights": (check_out - check_in).days,
        "room_types": result,
        "suggestions": suggestions,
    }
