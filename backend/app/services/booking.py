"""Checkout, payment confirmation and cancellation.

Flow: checkout -> PENDING_PAYMENT with 10-minute room holds -> payment captured ->
confirm_booking (instant confirmation) -> CONFIRMED.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.models import (
    Booking,
    BookingAddon,
    BookingEvent,
    BookingRoom,
    Coupon,
    CouponRedemption,
    Hotel,
    LedgerEntry,
    Payment,
    RoomHold,
    User,
)
from app.models.enums import (
    BookingSource,
    BookingStatus,
    PaymentOption,
    PaymentStatus,
)
from app.schemas.booking import (
    AddonSelection,
    CheckoutRequest,
    CheckoutResponse,
    QuoteRequest,
    RazorpayCheckout,
    RoomSelection,
)
from app.services import payments, platform_settings
from app.services.booking_state import transition
from app.services.codes import booking_code
from app.services.coupons import release_coupon, reserve_coupon
from app.services.inventory import FreeRoom, free_rooms, load_pricing
from app.services.notifications import notify, notify_hotel
from app.services.pricing import free_cancellation_until, refund_amount
from app.services.quote import build_quote
from app.services.tasks import enqueue

logger = logging.getLogger(__name__)
IST = timedelta(hours=5, minutes=30)


async def _lock_hotel(session: AsyncSession, hotel_id: uuid.UUID) -> None:
    """Serialise checkouts per hotel for the rest of this transaction."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"hotel:{hotel_id}"}
    )


def _pick_rooms(
    free: dict[uuid.UUID, list[FreeRoom]], wanted: list[tuple[uuid.UUID, int, int]]
) -> list[FreeRoom] | None:
    """wanted = [(room_type_id, band_min_floor, band_max_floor)] -> one free room each."""
    taken: set[uuid.UUID] = set()
    picked: list[FreeRoom] = []
    for rt_id, lo, hi in wanted:
        room = next(
            (r for r in free.get(rt_id, []) if lo <= r.floor <= hi and r.id not in taken), None
        )
        if room is None:
            return None
        taken.add(room.id)
        picked.append(room)
    return picked


async def _razorpay_payload(booking: Booking, hotel: Hotel, order_id: str) -> RazorpayCheckout:
    g = booking.guest_details
    return RazorpayCheckout(
        key_id=payments.public_key_id(),
        order_id=order_id,
        amount=booking.amount_payable_now - booking.amount_paid,
        currency="INR",
        name="AUREVIA",
        description=f"{hotel.name} · {booking.code}",
        prefill={
            "name": g.get("name", ""),
            "email": g.get("email", ""),
            "contact": g.get("phone", ""),
        },
        mock=payments.is_mock(),
    )


async def checkout_response(session: AsyncSession, booking: Booking) -> CheckoutResponse:
    hotel = await session.get(Hotel, booking.hotel_id)
    assert hotel is not None
    rp = None
    if booking.status == BookingStatus.PENDING_PAYMENT:
        payment = await session.scalar(
            select(Payment)
            .where(Payment.booking_id == booking.id, Payment.status == PaymentStatus.CREATED)
            .order_by(Payment.created_at.desc())
        )
        if payment:
            rp = await _razorpay_payload(booking, hotel, payment.razorpay_order_id)
    return CheckoutResponse(
        booking_code=booking.code,
        status=booking.status,
        amount_payable_now=booking.amount_payable_now,
        total=booking.total,
        hold_expires_at=booking.hold_expires_at,
        razorpay=rp,
    )


async def checkout(
    session: AsyncSession,
    user: User,
    req: CheckoutRequest,
    source: BookingSource = BookingSource.WEB,
) -> CheckoutResponse:
    existing = await session.scalar(
        select(Booking).where(
            Booking.guest_user_id == user.id, Booking.idempotency_key == req.idempotency_key
        )
    )
    if existing:
        return await checkout_response(session, existing)

    await _lock_hotel(session, req.hotel_id)
    quote = await build_quote(session, req, user.id, lock_coupon=True)
    hotel = quote.hotel
    free = await free_rooms(session, [hotel.id], req.check_in, req.check_out)
    rooms = _pick_rooms(
        free,
        [(r.selection.room_type_id, r.band.min_floor, r.band.max_floor) for r in quote.rooms],
    )
    if rooms is None:
        raise AppError("ROOM_UNAVAILABLE", "Those rooms were just taken. Please choose again.", 409)

    hold_minutes = int(await platform_settings.get_setting(session, "hold_minutes"))
    now = datetime.now(UTC)
    t = quote.totals
    children = [a for r in req.rooms for a in r.children_ages]
    booking = Booking(
        code=await _unique_code(session),
        guest_user_id=user.id,
        hotel_id=hotel.id,
        check_in=req.check_in,
        check_out=req.check_out,
        nights=quote.nights,
        adults=sum(r.adults for r in req.rooms),
        children_ages=children,
        rooms_count=len(req.rooms),
        traveller_type=req.traveller_type,
        status=BookingStatus.PENDING_PAYMENT,
        payment_option=req.payment_option,
        source=source,
        subtotal=t.subtotal,
        discount=t.discount,
        tax=t.tax,
        total=t.total,
        amount_payable_now=quote.payable_now,
        coupon_id=quote.coupon.id if quote.coupon else None,
        points_redeemed=quote.points_used,
        price_breakdown=quote.as_dict(),
        cancellation_policy=quote.cancellation,
        special_requests=req.special_requests,
        request_tags=req.request_tags,
        guest_details=req.guest.model_dump(),
        gst_details=req.gst_details.model_dump() if req.gst_details else None,
        idempotency_key=req.idempotency_key,
        hold_expires_at=now + timedelta(minutes=hold_minutes),
    )
    session.add(booking)
    await session.flush()
    if quote.coupon is not None:
        await reserve_coupon(session, quote.coupon, booking)
    await _add_points(session, user.id, -quote.points_used)
    stay = Range(req.check_in, req.check_out)
    for priced, room in zip(quote.rooms, rooms, strict=True):
        session.add(
            BookingRoom(
                booking_id=booking.id,
                room_type_id=priced.selection.room_type_id,
                room_id=room.id,
                rate_plan_id=priced.plan.id,
                floor_band=priced.band.code,
                floor_guaranteed=priced.floor_guaranteed,
                adults=priced.selection.adults,
                children_ages=priced.selection.children_ages,
                extra_beds=priced.occupancy.extra_beds,
                nightly_prices=[{"date": d.isoformat(), "price": p} for d, p in priced.line.nights],
                subtotal=priced.line.subtotal,
                stay_range=stay,
                is_active=False,
            )
        )
        session.add(
            RoomHold(
                room_id=room.id,
                booking_id=booking.id,
                user_id=user.id,
                stay_range=stay,
                expires_at=booking.hold_expires_at,
            )
        )
    for a in quote.addons:
        session.add(
            BookingAddon(
                booking_id=booking.id,
                addon_id=uuid.UUID(a["addon_id"]),
                name=a["name"],
                quantity=a["quantity"],
                total=a["total"],
            )
        )
    session.add(
        BookingEvent(
            booking_id=booking.id,
            from_status=None,
            to_status=BookingStatus.PENDING_PAYMENT.value,
            actor_user_id=user.id,
            reason=f"checkout via {source.value}",
        )
    )
    await session.commit()

    if booking.amount_payable_now == 0:
        # pay at hotel: nothing to collect now, confirm instantly
        await confirm_booking(session, booking.id, actor_id=user.id)
        await session.refresh(booking)
        return await checkout_response(session, booking)

    try:
        await payments.create_order(session, booking, booking.amount_payable_now)
        await session.commit()
    except AppError:
        await transition(session, booking, BookingStatus.FAILED, None, "payment order failed")
        await release_coupon(session, booking)
        await release_points(session, booking)
        await session.commit()
        raise
    return await checkout_response(session, booking)


async def _add_points(session: AsyncSession, user_id: uuid.UUID, delta: int) -> None:
    if delta:
        await session.execute(
            update(User)
            .where(User.id == user_id)
            .values(loyalty_points=User.loyalty_points + delta)
        )


async def release_points(session: AsyncSession, booking: Booking) -> int:
    """Give a booking's redeemed points back (cancelled, expired or failed). Idempotent."""
    points = booking.points_redeemed
    if points:
        await _add_points(session, booking.guest_user_id, points)
        booking.points_redeemed = 0
    return points


async def _commission_pct(session: AsyncSession, hotel: Hotel | None) -> float:
    if hotel is not None and hotel.commission_pct is not None:
        return float(hotel.commission_pct)
    return float(await platform_settings.get_setting(session, "commission_pct"))


async def _unique_code(session: AsyncSession) -> str:
    for _ in range(10):
        code = booking_code()
        if not await session.scalar(select(Booking.id).where(Booking.code == code)):
            return code
    raise AppError("CODE_GENERATION_FAILED", "Please try again.", 500)


async def _reassign_rooms(
    session: AsyncSession, booking: Booking, booking_rooms: list[BookingRoom]
) -> bool:
    """A room was taken while the guest paid: find replacements on the same floor band."""
    hotel = await session.get(Hotel, booking.hotel_id)
    assert hotel is not None
    ctx = await load_pricing(session, hotel)
    free = await free_rooms(
        session, [hotel.id], booking.check_in, booking.check_out, exclude_booking=booking.id
    )
    wanted = []
    for br in booking_rooms:
        band = ctx.band(br.floor_band)
        lo, hi = (band.min_floor, band.max_floor) if band else (0, 999)
        wanted.append((br.room_type_id, lo, hi))
    picked = _pick_rooms(free, wanted)
    if picked is None:
        return False
    for br, room in zip(booking_rooms, picked, strict=True):
        br.room_id = room.id
    return True


async def confirm_booking(
    session: AsyncSession, booking_id: uuid.UUID, actor_id: uuid.UUID | None = None
) -> Booking:
    """Idempotent instant confirmation after payment (or for pay-at-hotel bookings)."""
    booking = await session.scalar(
        select(Booking).where(Booking.id == booking_id).with_for_update()
    )
    if booking is None:
        raise NotFoundError("Booking not found")
    await session.refresh(booking, ["rooms"])
    captured = sum(
        p.amount
        for p in (
            await session.scalars(
                select(Payment).where(
                    Payment.booking_id == booking.id, Payment.status == PaymentStatus.CAPTURED
                )
            )
        ).all()
    )
    booking.amount_paid = captured

    if booking.status in (BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN):
        await session.commit()
        return booking
    if booking.status not in (BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED):
        # paid for a booking that's already cancelled/failed -> give the money back
        if captured > booking.amount_refunded:
            await payments.refund(
                session, booking, captured - booking.amount_refunded, "booking not active", None
            )
        await session.commit()
        return booking
    if captured < booking.amount_payable_now:
        await session.commit()
        return booking

    await _lock_hotel(session, booking.hotel_id)
    try:
        async with session.begin_nested():
            await transition(
                session, booking, BookingStatus.CONFIRMED, actor_id, "payment received"
            )
            await session.flush()
    except IntegrityError:
        # the database refused an overlapping room -> try replacements, else refund
        await session.refresh(booking)
        booking_rooms = list(
            (
                await session.scalars(
                    select(BookingRoom)
                    .where(BookingRoom.booking_id == booking.id)
                    .execution_options(populate_existing=True)
                )
            ).all()
        )
        reassigned = await _reassign_rooms(session, booking, booking_rooms)
        if reassigned:
            async with session.begin_nested():
                await transition(
                    session,
                    booking,
                    BookingStatus.CONFIRMED,
                    actor_id,
                    "payment received (reassigned)",
                )
                await session.flush()
        else:
            await transition(
                session, booking, BookingStatus.FAILED, None, "rooms no longer available"
            )
            await release_coupon(session, booking)
            await release_points(session, booking)
            await payments.refund(session, booking, captured, "rooms no longer available", None)
            notify(
                session,
                booking.guest_user_id,
                "booking_failed",
                "Booking couldn't be completed",
                f"The rooms for {booking.code} were taken. Your payment is being refunded in full.",
                {"code": booking.code},
            )
            await session.commit()
            await enqueue("send_booking_email", str(booking.id), "failed")
            return booking

    await _finalise_confirmation(session, booking)
    await session.commit()
    await enqueue("send_booking_email", str(booking.id), "confirmed")
    return booking


async def _finalise_confirmation(session: AsyncSession, booking: Booking) -> None:
    hotel = await session.get(Hotel, booking.hotel_id)
    assert hotel is not None
    owed = int(booking.price_breakdown.get("points_used", 0))
    if owed and not booking.points_redeemed:
        # the hold expired (points went back) but the payment still came in: take them again.
        # shortcut: can leave the balance negative if they were spent meanwhile; rare, so allowed.
        await _add_points(session, booking.guest_user_id, -owed)
        booking.points_redeemed = owed
    if booking.coupon_id:
        existing_redemption = await session.scalar(
            select(CouponRedemption.id).where(CouponRedemption.booking_id == booking.id)
        )
        if existing_redemption is None:
            coupon = await session.get(Coupon, booking.coupon_id, with_for_update=True)
            if coupon:
                await reserve_coupon(session, coupon, booking)
    pct = await _commission_pct(session, hotel)
    taxable = booking.total - booking.tax
    commission = round(taxable * pct / 100)
    session.add(
        LedgerEntry(
            booking_id=booking.id,
            hotel_id=hotel.id,
            kind="booking",
            gross=booking.total,
            commission=commission,
            tax=booking.tax,
            net_to_hotel=booking.total - commission,
        )
    )
    notify(
        session,
        booking.guest_user_id,
        "booking_confirmed",
        f"Booking confirmed · {hotel.name}",
        f"{booking.code} · {booking.check_in:%d %b} - {booking.check_out:%d %b}",
        {"code": booking.code},
    )
    await notify_hotel(
        session,
        hotel.id,
        "new_booking",
        f"New booking {booking.code}",
        f"{booking.guest_details.get('name', 'Guest')} · {booking.check_in:%d %b} · "
        f"{booking.rooms_count} room(s)",
        {"code": booking.code},
    )


# ------------------------------------------------------------------ cancellation


def hours_until_check_in(booking: Booking, hotel: Hotel) -> float:
    local = datetime.combine(booking.check_in, hotel.check_in_time)
    utc = (local - IST).replace(tzinfo=UTC)
    return (utc - datetime.now(UTC)).total_seconds() / 3600


def first_night_total(booking: Booking) -> int:
    total = 0
    for br in booking.rooms:
        if br.nightly_prices:
            total += int(br.nightly_prices[0]["price"])
    return total


async def cancellation_preview(session: AsyncSession, booking: Booking) -> dict[str, Any]:
    hotel = await session.get(Hotel, booking.hotel_id)
    assert hotel is not None
    policy = booking.cancellation_policy or {}
    if booking.status == BookingStatus.PENDING_PAYMENT:
        return {
            "can_cancel": True,
            "refund_amount": booking.amount_paid,
            "amount_paid": booking.amount_paid,
            "rule": None,
            "policy_name": policy.get("name"),
        }
    if booking.status != BookingStatus.CONFIRMED:
        return {
            "can_cancel": False,
            "reason": "Only upcoming confirmed bookings can be cancelled.",
            "refund_amount": 0,
            "amount_paid": booking.amount_paid,
            "rule": None,
            "policy_name": policy.get("name"),
        }
    hours = hours_until_check_in(booking, hotel)
    amount, rule = refund_amount(
        amount_paid=booking.amount_paid - booking.amount_refunded,
        total=booking.total,
        first_night=first_night_total(booking),
        hours_before_check_in=hours,
        rules=policy.get("rules", []),
    )
    return {
        "can_cancel": True,
        "refund_amount": amount,
        "amount_paid": booking.amount_paid,
        "rule": rule,
        "policy_name": policy.get("name"),
    }


async def cancel_booking(
    session: AsyncSession,
    booking: Booking,
    actor_id: uuid.UUID | None,
    reason: str | None,
    *,
    by_hotel: bool = False,
) -> dict[str, Any]:
    locked = await session.scalar(select(Booking).where(Booking.id == booking.id).with_for_update())
    assert locked is not None
    booking = locked
    await session.refresh(booking, ["rooms"])
    if by_hotel:
        refund = booking.amount_paid - booking.amount_refunded  # hotel cancels: full refund
        status = BookingStatus.CANCELLED_BY_HOTEL
    else:
        preview = await cancellation_preview(session, booking)
        if not preview["can_cancel"]:
            raise AppError(
                "CANNOT_CANCEL", preview.get("reason") or "This booking can't be cancelled.", 409
            )
        refund = preview["refund_amount"]
        status = BookingStatus.CANCELLED_BY_GUEST
    was_pending = booking.status == BookingStatus.PENDING_PAYMENT
    await transition(session, booking, status, actor_id, reason or "cancelled")
    if was_pending:
        await release_coupon(session, booking)
    points_back = await release_points(session, booking)
    refunds = await payments.refund(session, booking, refund, reason or "cancellation", actor_id)
    if refund:
        pct = await _commission_pct(session, await session.get(Hotel, booking.hotel_id))
        commission_back = round(refund * pct / 100)
        session.add(
            LedgerEntry(
                booking_id=booking.id,
                hotel_id=booking.hotel_id,
                kind="refund",
                gross=-refund,
                commission=-commission_back,
                tax=0,
                net_to_hotel=-(refund - commission_back),
            )
        )
    notify(
        session,
        booking.guest_user_id,
        "booking_cancelled",
        f"Booking {booking.code} cancelled",
        (f"Refund of ₹{refund / 100:,.0f} initiated." if refund else "No refund applies.")
        + (f" {points_back} points returned to your account." if points_back else ""),
        {"code": booking.code},
    )
    await notify_hotel(
        session,
        booking.hotel_id,
        "booking_cancelled",
        f"Booking {booking.code} cancelled",
        reason or "",
        {"code": booking.code},
    )
    await session.commit()
    await enqueue("send_booking_email", str(booking.id), "cancelled")
    return {"status": booking.status.value, "refund_amount": refund, "refunds": len(refunds)}


# ------------------------------------------------------------------ date changes


async def change_dates(
    session: AsyncSession,
    booking: Booking,
    check_in: date,
    check_out: date,
    actor_id: uuid.UUID,
    *,
    apply: bool,
) -> dict[str, Any]:
    """Preview (apply=False) or move a confirmed stay to new dates with the same rooms and plans.

    Allowed only while free cancellation still applies, so a non-refundable rate can't be moved
    for free. The original discount carries over. A cheaper stay refunds the difference online;
    a dearer one adds the difference to what's due at the hotel.
    """
    if apply:
        locked = await session.scalar(
            select(Booking).where(Booking.id == booking.id).with_for_update()
        )
        assert locked is not None
        booking = locked
        await _lock_hotel(session, booking.hotel_id)
    await session.refresh(booking, ["rooms", "addons"])
    if booking.status != BookingStatus.CONFIRMED:
        raise AppError("CANNOT_CHANGE", "Only upcoming confirmed bookings can be changed.", 409)
    if (check_in, check_out) == (booking.check_in, booking.check_out):
        raise AppError("SAME_DATES", "Pick dates different from your current stay.")
    free_until = (booking.cancellation_policy or {}).get("free_until")
    if not free_until or datetime.fromisoformat(free_until) <= datetime.now(UTC):
        raise AppError(
            "CHANGE_NOT_ALLOWED",
            "This booking can no longer be changed online. Please contact the hotel.",
            409,
        )

    req = QuoteRequest(
        hotel_id=booking.hotel_id,
        check_in=check_in,
        check_out=check_out,
        rooms=[
            RoomSelection(
                room_type_id=br.room_type_id,
                rate_plan_id=br.rate_plan_id,
                floor_band=br.floor_band if br.floor_guaranteed else None,
                adults=br.adults,
                children_ages=br.children_ages,
            )
            for br in booking.rooms
        ],
        addons=[
            AddonSelection(addon_id=a.addon_id, quantity=a.quantity)
            for a in booking.addons
            if a.addon_id
        ],
        payment_option=booking.payment_option,
    )
    quote = await build_quote(
        session,
        req,
        booking.guest_user_id,
        exclude_booking=booking.id,
        fixed_discount=booking.discount,
    )
    t = quote.totals
    paid = booking.amount_paid - booking.amount_refunded
    refund = max(0, paid - t.total)
    result = {
        "check_in": check_in.isoformat(),
        "check_out": check_out.isoformat(),
        "nights": quote.nights,
        "old_total": booking.total,
        "new_total": t.total,
        "difference": t.total - booking.total,
        "refund_amount": refund,
        "due_at_hotel": max(0, t.total + booking.extra_charges - booking.amount_paid),
    }
    if not apply:
        return result

    free = await free_rooms(
        session, [booking.hotel_id], check_in, check_out, exclude_booking=booking.id
    )
    current = {br.room_id for br in booking.rooms}
    # keep the guest's own rooms where they're still free
    free = {k: sorted(v, key=lambda r: r.id not in current) for k, v in free.items()}
    rooms = _pick_rooms(
        free, [(r.selection.room_type_id, r.band.min_floor, r.band.max_floor) for r in quote.rooms]
    )
    if rooms is None:
        raise AppError("ROOM_UNAVAILABLE", "Those dates were just taken. Please choose again.", 409)

    old_dates = f"{booking.check_in:%d %b} - {booking.check_out:%d %b}"
    old_total, old_tax = booking.total, booking.tax
    # deactivate first so rooms swapping between this booking's own rows can't trip the
    # no-overlap constraint mid-update
    for br in booking.rooms:
        br.is_active = False
    await session.flush()
    stay = Range(check_in, check_out)
    for br, priced, room in zip(booking.rooms, quote.rooms, rooms, strict=True):
        br.room_id = room.id
        br.floor_band = priced.band.code
        br.nightly_prices = [{"date": d.isoformat(), "price": p} for d, p in priced.line.nights]
        br.subtotal = priced.line.subtotal
        br.stay_range = stay
        br.is_active = True
    hotel = quote.hotel
    rules = booking.cancellation_policy.get("rules", [])
    until = free_cancellation_until(check_in, hotel.check_in_time, rules)
    booking.check_in, booking.check_out, booking.nights = check_in, check_out, quote.nights
    booking.subtotal, booking.discount, booking.tax, booking.total = (
        t.subtotal,
        t.discount,
        t.tax,
        t.total,
    )
    booking.amount_payable_now = min(booking.amount_payable_now, t.total)
    old_pb = booking.price_breakdown
    booking.price_breakdown = {
        **quote.as_dict(),
        "coupon_code": old_pb.get("coupon_code"),
        "points_used": old_pb.get("points_used", 0),
        "points_discount": old_pb.get("points_discount", 0),
        "deal": old_pb.get("deal"),
    }
    booking.cancellation_policy = {
        **booking.cancellation_policy,
        "free_until": until.isoformat() if until else None,
    }
    booking.reminder_sent = False
    session.add(
        BookingEvent(
            booking_id=booking.id,
            from_status=BookingStatus.CONFIRMED.value,
            to_status=BookingStatus.CONFIRMED.value,
            actor_user_id=actor_id,
            reason=f"dates changed from {old_dates}",
        )
    )
    await payments.refund(session, booking, refund, "dates changed", actor_id)
    diff = t.total - old_total
    if diff:
        pct = await _commission_pct(session, hotel)
        commission = round(((t.total - t.tax) - (old_total - old_tax)) * pct / 100)
        session.add(
            LedgerEntry(
                booking_id=booking.id,
                hotel_id=hotel.id,
                kind="date_change",
                gross=diff,
                commission=commission,
                tax=t.tax - old_tax,
                net_to_hotel=diff - commission,
            )
        )
    new_dates = f"{check_in:%d %b} - {check_out:%d %b}"
    notify(
        session,
        booking.guest_user_id,
        "booking_changed",
        f"Booking {booking.code} moved to {new_dates}",
        f"Refund of ₹{refund / 100:,.0f} initiated." if refund else "",
        {"code": booking.code},
    )
    await notify_hotel(
        session,
        hotel.id,
        "booking_changed",
        f"Booking {booking.code} moved to {new_dates}",
        f"Was {old_dates}.",
        {"code": booking.code},
    )
    await session.commit()
    await enqueue("send_booking_email", str(booking.id), "changed")
    return result


async def expire_holds(session: AsyncSession) -> int:
    """Worker job: unpaid bookings past their hold become EXPIRED."""
    now = datetime.now(UTC)
    rows = (
        await session.scalars(
            select(Booking)
            .where(
                Booking.status == BookingStatus.PENDING_PAYMENT,
                Booking.hold_expires_at < now - timedelta(minutes=1),
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    for b in rows:
        await transition(session, b, BookingStatus.EXPIRED, None, "hold expired")
        await release_coupon(session, b)
        await release_points(session, b)
    await session.commit()
    return len(rows)


def payment_option_label(option: PaymentOption) -> str:
    return {
        PaymentOption.FULL: "Paid in full",
        PaymentOption.PART: "Part paid",
        PaymentOption.PAY_AT_HOTEL: "Pay at hotel",
    }[option]
