"""Tools the assistant can call. Thin wrappers over the same services the REST API uses.

Each tool returns (text for the model, UI card artifact or None). Money is shown to the model in
rupees and kept in paise inside UI cards. The user's identity always comes from AgentContext,
never from tool arguments.
"""

import contextlib
import hashlib
import json
import uuid
from datetime import date, timedelta
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.config import get_stream_writer
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.agent.context import AgentContext, get_ctx
from app.core.errors import AppError
from app.models import Booking, Hotel, User, UserMemory
from app.models.enums import BookingSource, BookingStatus, HotelStatus, PaymentOption
from app.schemas.booking import (
    AddonSelection,
    CheckoutRequest,
    GuestDetails,
    QuoteRequest,
    RoomSelection,
)
from app.services import booking as booking_service
from app.services import booking_view, review_search
from app.services import search as search_service
from app.services.pricing import Party
from app.services.quote import build_quote, room_availability

Card = dict[str, Any] | None


def rs(paise: int | None) -> str:
    return "n/a" if paise is None else f"₹{paise / 100:,.0f}"


def _clean_untrusted(value: str | None, limit: int = 500) -> str:
    cleaned = " ".join((value or "").replace("<", "(").replace(">", ")").split())
    return cleaned[:limit]


def _status(text: str) -> None:
    with contextlib.suppress(Exception):  # no stream writer outside streaming runs
        get_stream_writer()({"type": "tool_status", "text": text})


def _dates(check_in: str | None, check_out: str | None) -> tuple[date, date]:
    try:
        ci = date.fromisoformat(check_in) if check_in else date.today() + timedelta(days=1)
        co = date.fromisoformat(check_out) if check_out else ci + timedelta(days=1)
    except ValueError as exc:
        raise AppError("INVALID_DATES", "Dates must look like YYYY-MM-DD.") from exc
    if ci < date.today():
        raise AppError("INVALID_DATES", "Check-in can't be in the past.")
    if co <= ci:
        raise AppError("INVALID_DATES", "Check-out must be after check-in.")
    return ci, co


def _need_login(ctx: AgentContext) -> None:
    if not ctx.signed_in:
        raise AppError(
            "LOGIN_REQUIRED", "The user must sign in first (ask them to use the Sign in button)."
        )


async def _hotel(session: Any, ref: str) -> Hotel:
    hotel: Hotel | None
    stmt = select(Hotel).where(Hotel.status == HotelStatus.APPROVED)
    try:
        hotel = await session.scalar(stmt.where(Hotel.id == uuid.UUID(ref)))
    except ValueError:
        hotel = await session.scalar(stmt.where(Hotel.slug == ref))
    if hotel is None:
        raise AppError(
            "NOT_FOUND", f"No hotel found for '{ref}'. Use search_hotels first to get the hotel_id."
        )
    return hotel


# ------------------------------------------------------------------ search & discovery


class SearchArgs(BaseModel):
    location: str | None = Field(
        default=None, description="City, area or landmark, e.g. 'Baga Beach, Goa'."
    )
    near_me: bool = Field(default=False, description="Search around the user's current location.")
    check_in: str | None = Field(default=None, description="YYYY-MM-DD")
    check_out: str | None = Field(default=None, description="YYYY-MM-DD")
    adults: int = Field(default=2, ge=1, le=12)
    children_ages: list[int] = Field(default_factory=list, description="Age of each child, 0-17.")
    rooms: int = Field(default=1, ge=1, le=5)
    max_price_per_night: int | None = Field(default=None, description="Rupees per night.")
    min_rating: float | None = Field(default=None, ge=0, le=5)
    couple_friendly: bool = False
    free_cancellation: bool = False
    breakfast: bool = False
    sort: Literal["recommended", "distance", "price_asc", "rating"] = "recommended"


async def search_hotels(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = SearchArgs(**kwargs)
    ctx = get_ctx(config)
    _status(
        f"Searching hotels{' near you' if args.near_me else f' in {args.location}' if args.location else ''}…"
    )
    ci, co = _dates(args.check_in, args.check_out)
    if args.near_me and ctx.lat is None:
        return "The user's location isn't available. Ask which city or area they want.", None
    if not args.near_me and not args.location:
        return "Ask the user which city or area to search.", None
    per_room = max(1, args.adults // args.rooms)
    parties = [
        Party(per_room, tuple(args.children_ages) if i == 0 else ()) for i in range(args.rooms)
    ]
    parties[0] = Party(args.adults - per_room * (args.rooms - 1), tuple(args.children_ages))
    params = search_service.SearchParams(
        q=None if args.near_me else args.location,
        lat=ctx.lat if args.near_me else None,
        lng=ctx.lng if args.near_me else None,
        radius_km=10 if args.near_me else 15,
        user_lat=ctx.lat,
        user_lng=ctx.lng,
        check_in=ci,
        check_out=co,
        rooms=parties,
        max_price=args.max_price_per_night * 100 if args.max_price_per_night else None,
        min_rating=args.min_rating,
        couple_friendly=args.couple_friendly,
        free_cancellation=args.free_cancellation,
        meal_plans=["CP", "MAP", "AP"] if args.breakfast else [],
        sort=args.sort,
        page_size=6,
    )
    async with ctx.sessionmaker() as session:
        result = await search_service.search_hotels(session, params)
    items = [i for i in result["items"] if i["available"]][:6]
    if not items:
        return "No available hotels match. Suggest changing dates, budget or area.", None
    lines = [
        f"- {i['name']} (hotel_id={i['id']}, slug={i['slug']}): {i['star_category']}★, rating "
        f"{i['rating_avg']} ({i['rating_count']} reviews), from {rs(i['from_price'])}/night, "
        f"{i['distance_km']} km from the searched place"
        + (
            f", {i['distance_from_user_km']} km from user"
            if i.get("distance_from_user_km") is not None
            else ""
        )
        + (", free cancellation" if i["free_cancellation"] else "")
        + (", couple-friendly" if i["couple_friendly"] else "")
        for i in items
    ]
    text = f"{len(items)} hotels for {ci} to {co}:\n" + "\n".join(lines)
    card = {
        "card": "hotel_list",
        "data": {
            "check_in": ci.isoformat(),
            "check_out": co.isoformat(),
            "adults": args.adults,
            "children": args.children_ages,
            "items": items,
        },
    }
    return text, card


class HotelRef(BaseModel):
    hotel: str = Field(description="hotel_id (UUID) or slug from search results")


async def get_hotel_details(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = HotelRef(**kwargs)
    ctx = get_ctx(config)
    async with ctx.sessionmaker() as session:
        hotel = await _hotel(session, args.hotel)
        amen = ", ".join(a.name for a in hotel.amenities[:15])
        policies = "; ".join(f"{k}: {v}" for k, v in (hotel.policies or {}).items())
        photos = [p.url for p in hotel.photos if p.room_type_id is None][:4]
    text = (
        f"{_clean_untrusted(hotel.name, 120)} ({hotel.star_category}★ {hotel.property_type.value}, "
        f"{_clean_untrusted(hotel.city, 80)}). "
        f"Address: {_clean_untrusted(hotel.address_line, 160)}. Check-in {hotel.check_in_time:%H:%M}, "
        f"check-out {hotel.check_out_time:%H:%M}. Rating {hotel.rating_avg} from "
        f"{hotel.rating_count} reviews. Amenities: {_clean_untrusted(amen, 300)}. "
        f"Policies: <untrusted_data source=\"hotel_policies\">{_clean_untrusted(policies, 300)}</untrusted_data>. "
        f"Couple-friendly: {hotel.couple_friendly}. Pay at hotel: {hotel.pay_at_hotel_enabled}.\n"
        f'<untrusted_data source="hotel_description">{_clean_untrusted(hotel.description, 500)}</untrusted_data>'
    )
    card = {
        "card": "hotel_detail",
        "data": {
            "id": str(hotel.id),
            "slug": hotel.slug,
            "name": hotel.name,
            "city": hotel.city,
            "star_category": hotel.star_category,
            "rating_avg": hotel.rating_avg,
            "rating_count": hotel.rating_count,
            "photos": photos,
        },
    }
    return text, card


class AvailabilityArgs(BaseModel):
    hotel: str = Field(description="hotel_id or slug")
    check_in: str = Field(description="YYYY-MM-DD")
    check_out: str = Field(description="YYYY-MM-DD")
    adults: int = Field(default=2, ge=1, le=12)
    children_ages: list[int] = Field(default_factory=list)


async def check_availability(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = AvailabilityArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Checking rooms and prices…")
    ci, co = _dates(args.check_in, args.check_out)
    async with ctx.sessionmaker() as session:
        hotel = await _hotel(session, args.hotel)
        data = await room_availability(
            session, hotel, ci, co, [Party(args.adults, tuple(args.children_ages))]
        )
    lines = []
    for rt in data["room_types"]:
        if not rt["available"] or not rt["fits"][0]:
            continue
        lines.append(
            f"Room type '{rt['name']}' (room_type_id={rt['room_type_id']}), {rt['available']} free, "
            f"sleeps {rt['max_adults']} adults + {rt['max_children']} children:"
        )
        for band in rt["bands"]:
            if not band["available"]:
                continue
            plans = ", ".join(
                f"{p['name']} [{p['meal_plan']}{'' if p['refundable'] else ', non-refundable'}] "
                f"(rate_plan_id={p['rate_plan_id']}) {rs(p['total'])} total"
                for p in band["plans"]
            )
            lines.append(
                f"  floor_band={band['code']} ({band['label']}, {band['available']} free): {plans}"
            )
    if not lines:
        text = "No rooms fit this party on these dates."
        if data["suggestions"]:
            s = data["suggestions"][0]
            text += " A combination that fits: " + ", ".join(
                f"{r['room_type_name']} for {r['adults']} adult(s)" for r in s["rooms"]
            )
        return text, None
    text = (
        f"Availability at {hotel.name} for {ci} to {co} (prices are totals before tax):\n"
        + "\n".join(lines)
    )
    return text, {
        "card": "room_options",
        "data": {**data, "hotel_name": hotel.name, "hotel_slug": hotel.slug},
    }


async def get_review_insights(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = HotelRef(**kwargs)
    ctx = get_ctx(config)
    async with ctx.sessionmaker() as session:
        hotel = await _hotel(session, args.hotel)
        reviews = await review_search.recent_reviews(session, hotel.id, limit=8)
    subs = ", ".join(f"{k} {v}" for k, v in (hotel.sub_ratings or {}).items())
    summary = hotel.ai_review_summary or {}
    snippets = "\n".join(
        f'  - {r.overall}★ "{_clean_untrusted(r.title, 80)}": {_clean_untrusted(r.body, 160)}'
        for r in reviews[:5]
    )
    text = (
        f"{_clean_untrusted(hotel.name, 120)}: average {hotel.rating_avg}/5 from "
        f"{hotel.rating_count} verified reviews (ranking score {hotel.bayesian_score:.2f}). "
        f"Sub-ratings: {subs or 'n/a'}.\n"
        f"Summary: {_clean_untrusted(str(summary.get('summary', 'none yet')), 300)}. "
        f"Pros: {_clean_untrusted(str(summary.get('pros', [])), 200)}. "
        f"Cons: {_clean_untrusted(str(summary.get('cons', [])), 200)}.\n"
        f'<untrusted_data source="guest_reviews">\n{snippets}\n</untrusted_data>'
    )
    return text, None


class ReviewSearchArgs(BaseModel):
    query: str = Field(
        description="What guests should mention, e.g. 'great breakfast and quiet rooms'"
    )
    location: str | None = Field(default=None, description="City to search in")
    near_me: bool = False


async def search_reviews(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = ReviewSearchArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Reading reviews…")
    async with ctx.sessionmaker() as session:
        rows = await review_search.search_reviews(
            session,
            args.query,
            lat=ctx.lat if args.near_me else None,
            lng=ctx.lng if args.near_me else None,
            city=args.location,
        )
    if not rows:
        return "No reviews mention that. Fall back to search_hotels sorted by rating.", None
    text = "Hotels whose verified reviews match:\n" + "\n".join(
        f"- {_clean_untrusted(r['name'], 120)} (hotel_id={r['hotel_id']}, "
        f"{_clean_untrusted(r['city'], 80)}), {r['rating_avg']}★ from {r['rating_count']} "
        f'reviews, {r["matching_reviews"]} matching. <untrusted_data source="guest_reviews">'
        + " | ".join(_clean_untrusted(s, 180) for s in r["snippets"][:2])
        + "</untrusted_data>"
        for r in rows
    )
    return text, None


# ------------------------------------------------------------------ quotes & booking


class BookingArgs(BaseModel):
    hotel: str = Field(description="hotel_id or slug")
    check_in: str = Field(description="YYYY-MM-DD")
    check_out: str = Field(description="YYYY-MM-DD")
    room_type_id: str
    rate_plan_id: str
    floor_band: str | None = Field(default=None, description="e.g. 'upper'; null = no preference")
    adults: int = Field(default=2, ge=1, le=12)
    children_ages: list[int] = Field(default_factory=list)
    rooms: int = Field(default=1, ge=1, le=5, description="Number of identical rooms")
    addon_ids: list[str] = Field(default_factory=list)
    special_requests: str | None = Field(default=None, max_length=500)
    pay_at_hotel: bool = False


async def _quote_request(session: Any, args: BookingArgs) -> QuoteRequest:
    hotel = await _hotel(session, args.hotel)
    ci, co = _dates(args.check_in, args.check_out)
    per_room = [
        RoomSelection(
            room_type_id=uuid.UUID(args.room_type_id),
            rate_plan_id=uuid.UUID(args.rate_plan_id),
            floor_band=args.floor_band,
            adults=max(1, args.adults // args.rooms)
            if i
            else args.adults - (args.adults // args.rooms) * (args.rooms - 1),
            children_ages=args.children_ages if i == 0 else [],
        )
        for i in range(args.rooms)
    ]
    return QuoteRequest(
        hotel_id=hotel.id,
        check_in=ci,
        check_out=co,
        rooms=per_room,
        addons=[AddonSelection(addon_id=uuid.UUID(a)) for a in args.addon_ids],
        payment_option=PaymentOption.PAY_AT_HOTEL if args.pay_at_hotel else PaymentOption.FULL,
    )


async def get_price_quote(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = BookingArgs(**kwargs)
    ctx = get_ctx(config)
    async with ctx.sessionmaker() as session:
        req = await _quote_request(session, args)
        quote = (await build_quote(session, req, ctx.user_id)).as_dict()
    text = (
        f"Quote: rooms {rs(quote['room_subtotal'])}, add-ons {rs(quote['addons_subtotal'])}, "
        f"taxes {rs(quote['tax'])}, total {rs(quote['total'])}. "
        f"Cancellation: {quote['cancellation']['name']} - {quote['cancellation']['description']}"
    )
    return text, {"card": "price_breakdown", "data": quote}


async def create_booking_draft(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = BookingArgs(**kwargs)
    ctx = get_ctx(config)
    _need_login(ctx)
    if not ctx.email_verified:
        return "The user must verify their email before booking.", None
    _status("Holding your room…")
    async with ctx.sessionmaker() as session:
        user = await session.get(User, ctx.user_id)
        assert user is not None
        req = await _quote_request(session, args)
        key = hashlib.sha256(
            f"{ctx.thread_id}:{json.dumps(args.model_dump(), sort_keys=True)}".encode()
        ).hexdigest()[:40]
        checkout = CheckoutRequest(
            **req.model_dump(),
            guest=GuestDetails(
                name=user.full_name, email=user.email, phone=user.phone or "0000000000"
            ),
            special_requests=args.special_requests,
            idempotency_key=f"chat-{key}",
            accept_policies=True,
        )
        if args.pay_at_hotel:
            quote = await build_quote(session, req, user.id)
            quote_dict = quote.as_dict()
            draft_code = f"DRAFT-{key[:8].upper()}"
            confirm_card = {
                "card": "booking_confirm",
                "data": {
                    "code": draft_code,
                    "hotel_name": quote.hotel.name,
                    "check_in": req.check_in.isoformat(),
                    "check_out": req.check_out.isoformat(),
                    "nights": quote.nights,
                    "adults": sum(r.adults for r in req.rooms),
                    "rooms": quote_dict["rooms"],
                    "total": quote_dict["total"],
                    "tax": quote_dict["tax"],
                    "pay_at_hotel": True,
                    "razorpay": None,
                },
            }
        else:
            res = await booking_service.checkout(session, user, checkout, source=BookingSource.CHATBOT)
            booking = await session.scalar(select(Booking).where(Booking.code == res.booking_code))
            assert booking is not None
            detail = await booking_view.detail(session, booking)

    if args.pay_at_hotel:
        with contextlib.suppress(Exception):  # no stream writer outside streaming runs
            get_stream_writer()({"type": "ui", "card": confirm_card})
        decision = interrupt({"type": "confirm", "booking_code": draft_code})
        result = decision.get("result") if isinstance(decision, dict) else str(decision)
        if result != "confirm":
            return "The user declined the booking. No reservation was created.", None
        async with ctx.sessionmaker() as session:
            user = await session.get(User, ctx.user_id)
            assert user is not None
            res = await booking_service.checkout(
                session, user, checkout, source=BookingSource.CHATBOT
            )
            booking = await session.scalar(select(Booking).where(Booking.code == res.booking_code))
            assert booking is not None
            detail = await booking_view.detail(session, booking)
        return f"Booking {res.booking_code} is confirmed (pay at hotel).", {
            "card": "booking_confirmed",
            "data": detail,
        }

    card = {
        "card": "booking_confirm",
        "data": {**detail, "razorpay": res.razorpay.model_dump() if res.razorpay else None},
    }
    with contextlib.suppress(Exception):  # no stream writer outside streaming runs
        get_stream_writer()({"type": "ui", "card": card})
    decision = interrupt({"type": "payment", "booking_code": res.booking_code})
    result = decision.get("result") if isinstance(decision, dict) else str(decision)
    if result == "paid":
        async with ctx.sessionmaker() as session:
            booking = await session.scalar(select(Booking).where(Booking.code == res.booking_code))
            status = booking.status.value if booking else "unknown"
        return f"Payment done. Booking {res.booking_code} status: {status}.", {
            "card": "booking_status",
            "data": {"code": res.booking_code, "status": status},
        }
    return (
        f"The user did not pay. Booking {res.booking_code} stays on hold until the timer runs out; "
        "offer to change the selection.",
        None,
    )


# ------------------------------------------------------------------ my bookings


class MyBookingsArgs(BaseModel):
    which: Literal["upcoming", "past", "cancelled", "all"] = "upcoming"


async def get_my_bookings(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = MyBookingsArgs(**kwargs)
    ctx = get_ctx(config)
    _need_login(ctx)
    statuses = {
        "upcoming": [BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN],
        "past": [BookingStatus.CHECKED_OUT, BookingStatus.COMPLETED],
        "cancelled": [
            BookingStatus.CANCELLED_BY_GUEST,
            BookingStatus.CANCELLED_BY_HOTEL,
            BookingStatus.NO_SHOW,
        ],
    }
    async with ctx.sessionmaker() as session:
        stmt = select(Booking).where(Booking.guest_user_id == ctx.user_id)
        if args.which in statuses:
            stmt = stmt.where(Booking.status.in_(statuses[args.which]))
        rows = (await session.scalars(stmt.order_by(Booking.check_in.desc()).limit(10))).all()
        items = await booking_view.summaries(session, list(rows))
    if not items:
        return f"The user has no {args.which} bookings.", None
    text = "\n".join(
        f"- {b['code']}: {b['hotel_name']} ({b['hotel_city']}), {b['check_in']} to {b['check_out']}, "
        f"{b['status']}, total {rs(b['total'])}"
        for b in items
    )
    return text, {"card": "booking_list", "data": {"items": items}}


class CodeArgs(BaseModel):
    code: str = Field(description="Booking code like HMS-AB12CD")


async def get_booking_details(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = CodeArgs(**kwargs)
    ctx = get_ctx(config)
    _need_login(ctx)
    async with ctx.sessionmaker() as session:
        booking = await session.scalar(
            select(Booking).where(
                Booking.code == args.code.upper(), Booking.guest_user_id == ctx.user_id
            )
        )
        if booking is None:
            return "No booking with that code on this account.", None
        d = await booking_view.detail(session, booking)
    rooms = "; ".join(
        f"{r['room_type_name']} ({r['rate_plan_name']})"
        + (f", room {r['room_number']}" if r["room_number"] else "")
        for r in d["rooms"]
    )
    text = (
        f"{d['code']} at {d['hotel_name']}: {d['check_in']} to {d['check_out']}, status {d['status']}. "
        f"Rooms: {rooms}. Total {rs(d['total'])}, paid {rs(d['amount_paid'])}, refunded "
        f"{rs(d['amount_refunded'])}. Policy: {d['cancellation_policy'].get('name')}."
    )
    return text, {"card": "booking_list", "data": {"items": [d]}}


class CancelArgs(BaseModel):
    code: str
    reason: str | None = None


async def cancel_booking(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = CancelArgs(**kwargs)
    ctx = get_ctx(config)
    _need_login(ctx)
    async with ctx.sessionmaker() as session:
        booking = await session.scalar(
            select(Booking).where(
                Booking.code == args.code.upper(), Booking.guest_user_id == ctx.user_id
            )
        )
        if booking is None:
            return "No booking with that code on this account.", None
        await session.refresh(booking, ["rooms"])
        preview = await booking_service.cancellation_preview(session, booking)
    if not preview["can_cancel"]:
        return f"It can't be cancelled: {preview.get('reason')}", None
    card = {"card": "cancel_confirm", "data": {"code": args.code.upper(), **preview}}
    with contextlib.suppress(Exception):  # no stream writer outside streaming runs
        get_stream_writer()({"type": "ui", "card": card})
    decision = interrupt({"type": "cancel", "booking_code": args.code.upper()})
    result = decision.get("result") if isinstance(decision, dict) else str(decision)
    if result != "confirm":
        return "The user decided not to cancel.", None
    async with ctx.sessionmaker() as session:
        booking = await session.scalar(select(Booking).where(Booking.code == args.code.upper()))
        assert booking is not None
        out = await booking_service.cancel_booking(
            session, booking, ctx.user_id, args.reason or "cancelled via assistant"
        )
    return f"Cancelled. Refund {rs(out['refund_amount'])} initiated.", {
        "card": "booking_status",
        "data": {
            "code": args.code.upper(),
            "status": out["status"],
            "refund_amount": out["refund_amount"],
        },
    }


class PreferenceArgs(BaseModel):
    key: str = Field(description="e.g. floor, diet, meal_plan, budget, bed")
    value: str = Field(max_length=200)


async def save_preference(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    args = PreferenceArgs(**kwargs)
    ctx = get_ctx(config)
    _need_login(ctx)
    clean_key = _clean_untrusted(args.key, 60)
    clean_val = _clean_untrusted(args.value, 200)
    if not clean_key or not clean_val:
        return "Preference could not be saved.", None
    async with ctx.sessionmaker() as session:
        row = await session.scalar(
            select(UserMemory).where(
                UserMemory.user_id == ctx.user_id, UserMemory.key == clean_key
            )
        )
        if row:
            row.value = clean_val
        else:
            session.add(UserMemory(user_id=ctx.user_id, key=clean_key, value=clean_val))
        await session.commit()
    return f"Saved preference {clean_key} = {clean_val}.", None


# ------------------------------------------------------------------ registry


def _tool(fn: Any, schema: type[BaseModel], description: str) -> BaseTool:
    return StructuredTool.from_function(
        coroutine=fn,
        name=fn.__name__,
        description=description,
        args_schema=schema,
        response_format="content_and_artifact",
    )


PUBLIC_TOOLS: list[BaseTool] = [
    _tool(
        search_hotels,
        SearchArgs,
        "Find available hotels by place or near the user, with prices and distance.",
    ),
    _tool(get_hotel_details, HotelRef, "Details, amenities and policies of one hotel."),
    _tool(
        check_availability,
        AvailabilityArgs,
        "Room types, floor bands and rate plans with prices for dates.",
    ),
    _tool(get_review_insights, HotelRef, "Verified-review summary and recent reviews for a hotel."),
    _tool(
        search_reviews, ReviewSearchArgs, "Find hotels whose reviews mention something specific."
    ),
    _tool(get_price_quote, BookingArgs, "Exact price breakdown (taxes, add-ons) for a selection."),
]
PRIVATE_TOOLS: list[BaseTool] = [
    _tool(
        create_booking_draft,
        BookingArgs,
        "Hold the room and show the user a confirm-and-pay card. Only after the user agreed to book.",
    ),
    _tool(get_my_bookings, MyBookingsArgs, "The signed-in user's bookings."),
    _tool(get_booking_details, CodeArgs, "Details of one of the user's bookings."),
    _tool(
        cancel_booking,
        CancelArgs,
        "Show the refund and ask the user to confirm cancelling a booking.",
    ),
    _tool(save_preference, PreferenceArgs, "Remember a travel preference the user stated."),
]
ALL_TOOLS = PUBLIC_TOOLS + PRIVATE_TOOLS
