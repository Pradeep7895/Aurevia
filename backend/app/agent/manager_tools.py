"""Hotel Manager operational tools for Aurevia Intelligence (strictly single-hotel scoped)."""

from __future__ import annotations

import contextlib
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.config import get_stream_writer
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import AgentContext, get_ctx
from app.core.errors import AppError
from app.models import Booking, BookingRoom, Hotel, Review, Room, RoomType
from app.models.enums import BookingStatus, HousekeepingStatus, ReviewStatus, Role, RoomStatus
from app.services import booking_view

Card = dict[str, Any] | None
IST = timedelta(hours=5, minutes=30)


def _rs(paise: int | None) -> str:
    return "n/a" if paise is None else f"₹{paise / 100:,.0f}"


def _clean_untrusted(value: str | None, limit: int = 300) -> str:
    cleaned = " ".join((value or "").replace("<", "(").replace(">", ")").split())
    return cleaned[:limit]


def _status(text: str) -> None:
    with contextlib.suppress(Exception):
        get_stream_writer()({"type": "tool_status", "text": text})


def _today_ist() -> date:
    return (datetime.now(UTC) + IST).date()


async def _require_manager_hotel(ctx: AgentContext, session: AsyncSession) -> Hotel:
    """Resolve and authorize the single hotel owned by this Hotel Manager."""
    if not ctx.signed_in or ctx.user_role != Role.HOTEL:
        raise AppError(
            "FORBIDDEN", "Only signed-in hotel managers can access hotel operations tools.", 403
        )
    if ctx.hotel_id is None:
        hotel = await session.scalar(select(Hotel).where(Hotel.owner_user_id == ctx.user_id))
    else:
        hotel = await session.scalar(
            select(Hotel).where(Hotel.id == ctx.hotel_id, Hotel.owner_user_id == ctx.user_id)
        )
    if hotel is None:
        raise AppError(
            "HOTEL_NOT_FOUND",
            "No hotel is linked to your account yet. Complete onboarding at /hotel/property.",
            404,
        )
    return hotel


async def _booking_rooms_map(
    session: AsyncSession, booking_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[str]]:
    if not booking_ids:
        return {}
    rows = await session.execute(
        select(BookingRoom.booking_id, Room.room_number)
        .outerjoin(Room, Room.id == BookingRoom.room_id)
        .where(BookingRoom.booking_id.in_(booking_ids))
    )
    out: dict[uuid.UUID, list[str]] = {bid: [] for bid in booking_ids}
    for bid, room_num in rows:
        if room_num:
            out[bid].append(room_num)
    return out


class EmptyArgs(BaseModel):
    pass


async def get_today_operations(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Return today's IST operational summary for the manager's hotel."""
    _ = EmptyArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Checking today's front-desk summary…")
    from app.api.v1 import hotel_ops

    async with ctx.sessionmaker() as session:
        hotel = await _require_manager_hotel(ctx, session)
        today_data = await hotel_ops.today_view(hotel, session)
        room_rows = (await session.scalars(select(Room).where(Room.hotel_id == hotel.id))).all()
        today = _today_ist()
        unassigned_today = int(
            await session.scalar(
                select(func.count(func.distinct(Booking.id)))
                .select_from(Booking)
                .join(BookingRoom, BookingRoom.booking_id == Booking.id)
                .where(
                    Booking.hotel_id == hotel.id,
                    Booking.status == BookingStatus.CONFIRMED,
                    Booking.check_in >= today,
                    Booking.check_in <= today + timedelta(days=1),
                    BookingRoom.room_id.is_(None),
                )
            )
            or 0
        )

    maint = sum(1 for r in room_rows if r.status == RoomStatus.MAINTENANCE)
    blocked = sum(1 for r in room_rows if r.status == RoomStatus.BLOCKED)
    dirty = sum(1 for r in room_rows if r.housekeeping_status == HousekeepingStatus.DIRTY)
    out_of_order = sum(
        1 for r in room_rows if r.housekeeping_status == HousekeepingStatus.OUT_OF_ORDER
    )
    clean_ready = sum(
        1
        for r in room_rows
        if r.status == RoomStatus.ACTIVE
        and r.housekeeping_status in (HousekeepingStatus.CLEAN, HousekeepingStatus.INSPECTED)
    )

    stats = today_data["stats"]
    summary = (
        f"Today ({today_data['date']}) at {hotel.name} (status: {today_data['hotel_status']}): "
        f"{stats['arrivals']} arrivals, {stats['departures']} departures, "
        f"{stats['in_house']} checked-in guests, {len(today_data['overdue_arrivals'])} overdue, "
        f"{len(today_data['new_bookings'])} recent bookings (24h), "
        f"{unassigned_today} unassigned arrivals (today/tomorrow). "
        f"Occupancy {stats['occupancy_pct']}% ({stats['occupied_tonight']}/{stats['total_rooms']} "
        f"active rooms), tonight revenue {_rs(stats['tonight_revenue'])}. "
        f"Rooms: {clean_ready} clean/inspected, {dirty} dirty, {out_of_order} out-of-order, "
        f"{maint} under maintenance, {blocked} blocked."
    )
    card_data = {
        "date": today_data["date"],
        "hotel_name": hotel.name,
        "hotel_status": today_data["hotel_status"],
        "stats": {
            **stats,
            "maintenance_rooms": maint,
            "blocked_rooms": blocked,
            "out_of_order_rooms": out_of_order,
            "clean_ready_rooms": clean_ready,
            "unassigned_arrivals": unassigned_today,
            "overdue_arrivals": len(today_data["overdue_arrivals"]),
            "recent_bookings": len(today_data["new_bookings"]),
        },
        "arrivals": today_data["arrivals"][:6],
        "departures": today_data["departures"][:6],
    }
    return summary, {"card": "manager_today", "data": card_data}


class ManagerBookingsArgs(BaseModel):
    scope: Literal[
        "recent",
        "today_arrivals",
        "today_departures",
        "in_house",
        "unassigned",
        "all",
    ] = Field(
        default="recent",
        description=(
            "'recent' for latest/today bookings, 'today_arrivals', 'today_departures', "
            "'in_house' for currently checked-in guests, 'unassigned' for bookings without "
            "assigned rooms, or 'all'."
        ),
    )
    status: Literal[
        "all", "confirmed", "checked_in", "checked_out", "completed", "cancelled", "no_show"
    ] = Field(default="all", description="Optional booking status filter.")
    query: str | None = Field(
        default=None,
        max_length=80,
        description="Search by booking code (HMS-...), guest name, or guest email.",
    )
    date_from: str | None = Field(default=None, description="YYYY-MM-DD")
    date_to: str | None = Field(default=None, description="YYYY-MM-DD")
    limit: int = Field(default=10, ge=1, le=20)


async def list_hotel_bookings(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """List or search bookings for the manager's hotel."""
    args = ManagerBookingsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Loading hotel bookings…")
    today = _today_ist()

    try:
        df = date.fromisoformat(args.date_from) if args.date_from else None
        dt = date.fromisoformat(args.date_to) if args.date_to else None
    except ValueError as exc:
        raise AppError("INVALID_DATES", "Dates must use YYYY-MM-DD format.") from exc

    async with ctx.sessionmaker() as session:
        hotel = await _require_manager_hotel(ctx, session)
        stmt = select(Booking).where(
            Booking.hotel_id == hotel.id,
            Booking.status.not_in([BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED]),
        )

        if args.scope == "recent":
            stmt = stmt.order_by(
                Booking.confirmed_at.desc().nulls_last(), Booking.created_at.desc()
            )
        elif args.scope == "today_arrivals":
            stmt = stmt.where(
                Booking.check_in == today, Booking.status == BookingStatus.CONFIRMED
            ).order_by(Booking.created_at.desc())
        elif args.scope == "today_departures":
            stmt = stmt.where(
                Booking.check_out <= today, Booking.status == BookingStatus.CHECKED_IN
            ).order_by(Booking.check_out.asc())
        elif args.scope == "in_house":
            stmt = stmt.where(Booking.status == BookingStatus.CHECKED_IN).order_by(
                Booking.check_out.asc()
            )
        elif args.scope == "unassigned":
            unassigned_ids = (
                select(BookingRoom.booking_id).where(BookingRoom.room_id.is_(None)).distinct()
            )
            stmt = stmt.where(
                Booking.status == BookingStatus.CONFIRMED,
                Booking.check_out > today,
                Booking.id.in_(unassigned_ids),
            ).order_by(Booking.check_in.asc())
        else:
            stmt = stmt.order_by(Booking.check_in.desc(), Booking.created_at.desc())

        if args.status == "cancelled":
            stmt = stmt.where(
                Booking.status.in_(
                    [BookingStatus.CANCELLED_BY_GUEST, BookingStatus.CANCELLED_BY_HOTEL]
                )
            )
        elif args.status != "all":
            stmt = stmt.where(Booking.status == BookingStatus(args.status))

        if args.query:
            like = f"%{args.query.strip()}%"
            stmt = stmt.where(
                or_(
                    Booking.code.ilike(like),
                    Booking.guest_details["name"].astext.ilike(like),
                    Booking.guest_details["email"].astext.ilike(like),
                )
            )
        if df:
            stmt = stmt.where(Booking.check_out > df)
        if dt:
            stmt = stmt.where(Booking.check_in <= dt)

        rows = (await session.scalars(stmt.limit(args.limit))).all()
        if not rows:
            return (
                f"No bookings matched (scope={args.scope}) for {hotel.name}.",
                {"card": "manager_bookings", "data": {"scope": args.scope, "items": []}},
            )

        summaries = await booking_view.summaries(session, list(rows))
        rooms_map = await _booking_rooms_map(session, [b.id for b in rows])

    enriched: list[dict[str, Any]] = []
    lines: list[str] = []
    for b, item in zip(rows, summaries, strict=True):
        gd = b.guest_details or {}
        assigned = rooms_map.get(b.id, [])
        balance_due = (
            max(0, b.total + b.extra_charges - b.amount_paid)
            if b.status not in (BookingStatus.CANCELLED_BY_GUEST, BookingStatus.CANCELLED_BY_HOTEL)
            else 0
        )
        guest_name = _clean_untrusted(str(gd.get("name") or item.get("guest_name") or "Guest"), 80)
        enriched.append(
            {
                **item,
                "guest_name": guest_name,
                "guest_phone": gd.get("phone"),
                "guest_email": gd.get("email"),
                "assigned_rooms": assigned,
                "balance_due": balance_due,
            }
        )
        room_str = f"rooms {','.join(assigned)}" if assigned else "unassigned"
        lines.append(
            f"- {b.code} | <untrusted_data>{guest_name}</untrusted_data> | "
            f"{b.check_in}->{b.check_out} ({b.rooms_count} rm, {room_str}) | "
            f"{b.status.value} | total {_rs(b.total)}, due {_rs(balance_due)}"
        )

    return (
        f"Found {len(enriched)} booking(s) ({args.scope}) for {hotel.name}:\n" + "\n".join(lines),
        {"card": "manager_bookings", "data": {"scope": args.scope, "items": enriched}},
    )


class ManagerBookingLookupArgs(BaseModel):
    code_or_guest: str = Field(
        min_length=2,
        max_length=80,
        description="Booking code (e.g. HMS-123456) or guest name/email.",
    )


async def get_hotel_booking_guest_detail(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Retrieve full guest and room details for one booking at the manager's hotel."""
    args = ManagerBookingLookupArgs(**kwargs)
    ctx = get_ctx(config)
    term = args.code_or_guest.strip()
    _status(f"Looking up booking/guest '{term}'…")

    async with ctx.sessionmaker() as session:
        hotel = await _require_manager_hotel(ctx, session)
        booking = await session.scalar(
            select(Booking).where(Booking.hotel_id == hotel.id, Booking.code == term.upper())
        )
        if booking is None:
            like = f"%{term}%"
            matches = (
                await session.scalars(
                    select(Booking)
                    .where(
                        Booking.hotel_id == hotel.id,
                        Booking.status.not_in(
                            [BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED]
                        ),
                        or_(
                            Booking.code.ilike(like),
                            Booking.guest_details["name"].astext.ilike(like),
                            Booking.guest_details["email"].astext.ilike(like),
                        ),
                    )
                    .order_by(Booking.check_in.desc())
                    .limit(6)
                )
            ).all()
            if not matches:
                raise AppError("NOT_FOUND", f"No booking found matching '{term}' in your hotel.")
            if len(matches) > 1:
                summaries = await booking_view.summaries(session, list(matches))
                rooms_map = await _booking_rooms_map(session, [m.id for m in matches])
                items = [
                    {**s, "assigned_rooms": rooms_map.get(m.id, []), "balance_due": 0}
                    for m, s in zip(matches, summaries, strict=True)
                ]
                return (
                    f"Multiple bookings match '{term}'. Ask the manager which booking code they want.",
                    {"card": "manager_bookings", "data": {"scope": "search", "items": items}},
                )
            booking = matches[0]

        detail = await booking_view.detail(session, booking)

    gd = detail.get("guest_details") or {}
    guest_name = _clean_untrusted(str(gd.get("name") or detail.get("guest_name") or "Guest"), 100)
    guest_email = _clean_untrusted(str(gd.get("email") or ""), 120)
    guest_phone = _clean_untrusted(str(gd.get("phone") or ""), 30)
    special = _clean_untrusted(detail.get("special_requests") or "", 300)
    rooms_desc = [
        f"{r['room_type_name']} (room {r['room_number'] or 'unassigned'}, "
        f"{r['meal_plan'] or ''}, {r['adults']} adults)"
        for r in detail["rooms"]
    ]
    text = (
        f"Booking {detail['code']} ({detail['status']}): "
        f"Guest <untrusted_data>{guest_name}</untrusted_data> "
        f"(email: {guest_email or 'n/a'}, phone: {guest_phone or 'n/a'}). "
        f"Stay {detail['check_in']} -> {detail['check_out']} ({detail['nights']} nights). "
        f"Rooms: {'; '.join(rooms_desc)}. "
        f"Total {_rs(detail['total'])}, paid {_rs(detail['amount_paid'])}, "
        f"extras {_rs(detail['extra_charges'])}, balance due {_rs(detail['balance_due'])}."
    )
    if special:
        text += f" Special requests: <untrusted_data>{special}</untrusted_data>."

    card = {
        "code": detail["code"],
        "status": detail["status"],
        "check_in": detail["check_in"],
        "check_out": detail["check_out"],
        "nights": detail["nights"],
        "guest_name": guest_name,
        "guest_email": gd.get("email"),
        "guest_phone": gd.get("phone"),
        "special_requests": detail.get("special_requests"),
        "total": detail["total"],
        "amount_paid": detail["amount_paid"],
        "extra_charges": detail["extra_charges"],
        "balance_due": detail["balance_due"],
        "rooms": detail["rooms"],
    }
    return text, {"card": "manager_booking_detail", "data": card}


class ManagerRoomsArgs(BaseModel):
    operational_status: Literal["all", "active", "maintenance", "blocked"] = Field(
        default="all", description="Filter by room operational status."
    )
    housekeeping_status: Literal["all", "clean", "dirty", "inspected", "out_of_order"] = Field(
        default="all", description="Filter by housekeeping state ('dirty' = not clean yet)."
    )
    floor: int | None = Field(default=None, ge=0, le=99)


async def list_hotel_rooms(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """List rooms for the manager's hotel filtered by maintenance or housekeeping state."""
    args = ManagerRoomsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Checking room maintenance and housekeeping…")

    async with ctx.sessionmaker() as session:
        hotel = await _require_manager_hotel(ctx, session)
        room_types = {
            rt.id: rt.name
            for rt in (
                await session.scalars(select(RoomType).where(RoomType.hotel_id == hotel.id))
            ).all()
        }
        all_rooms = (
            await session.scalars(
                select(Room)
                .where(Room.hotel_id == hotel.id)
                .order_by(Room.floor.asc(), Room.room_number.asc())
            )
        ).all()

        active_occ = await session.execute(
            select(BookingRoom.room_id, Booking.code, Booking.guest_details, Booking.status)
            .join(Booking, Booking.id == BookingRoom.booking_id)
            .where(
                Booking.hotel_id == hotel.id,
                BookingRoom.room_id.is_not(None),
                BookingRoom.is_active.is_(True),
                Booking.status == BookingStatus.CHECKED_IN,
            )
        )
        occ_map: dict[uuid.UUID, tuple[str, str]] = {}
        for rid, code, gd, _st in active_occ:
            if rid is not None:
                occ_map[rid] = (code, _clean_untrusted((gd or {}).get("name") or "Guest", 60))

    counts = {
        "total": len(all_rooms),
        "active": sum(1 for r in all_rooms if r.status == RoomStatus.ACTIVE),
        "maintenance": sum(1 for r in all_rooms if r.status == RoomStatus.MAINTENANCE),
        "blocked": sum(1 for r in all_rooms if r.status == RoomStatus.BLOCKED),
        "dirty": sum(1 for r in all_rooms if r.housekeeping_status == HousekeepingStatus.DIRTY),
        "clean": sum(1 for r in all_rooms if r.housekeeping_status == HousekeepingStatus.CLEAN),
        "inspected": sum(
            1 for r in all_rooms if r.housekeeping_status == HousekeepingStatus.INSPECTED
        ),
        "out_of_order": sum(
            1 for r in all_rooms if r.housekeeping_status == HousekeepingStatus.OUT_OF_ORDER
        ),
    }

    filtered = [
        r
        for r in all_rooms
        if (args.operational_status == "all" or r.status.value == args.operational_status)
        and (
            args.housekeeping_status == "all"
            or r.housekeeping_status.value == args.housekeeping_status
        )
        and (args.floor is None or r.floor == args.floor)
    ]

    room_items = []
    for r in filtered:
        occ = occ_map.get(r.id)
        room_items.append(
            {
                "id": str(r.id),
                "room_number": r.room_number,
                "floor": r.floor,
                "room_type": room_types.get(r.room_type_id, ""),
                "status": r.status.value,
                "housekeeping_status": r.housekeeping_status.value,
                "occupied_by": occ[1] if occ else None,
                "booking_code": occ[0] if occ else None,
            }
        )

    lines = [
        f"Room {r['room_number']} (Floor {r['floor']}, {r['room_type']}): "
        f"status={r['status']}, housekeeping={r['housekeeping_status']}"
        + (f", occupied by {r['booking_code']}" if r["booking_code"] else "")
        for r in room_items[:25]
    ]
    summary = (
        f"Rooms for {hotel.name} — totals: {counts['total']} total, "
        f"{counts['maintenance']} maintenance, {counts['blocked']} blocked, "
        f"{counts['dirty']} dirty, {counts['out_of_order']} out-of-order, "
        f"{counts['clean']} clean, {counts['inspected']} inspected. "
        f"Matching filter ({len(room_items)}):\n"
        + ("\n".join(lines) if lines else "No rooms match that filter.")
    )
    return summary, {
        "card": "manager_rooms",
        "data": {"counts": counts, "rooms": room_items[:30], "total_matching": len(room_items)},
    }


class ManagerEarningsArgs(BaseModel):
    days: int = Field(default=30, ge=1, le=366, description="Number of days ending today.")
    start_date: str | None = Field(default=None, description="Optional YYYY-MM-DD start.")
    end_date: str | None = Field(default=None, description="Optional YYYY-MM-DD end.")


async def get_hotel_earnings_summary(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Return revenue, commission, net payout, occupancy %, ADR, and RevPAR for the hotel."""
    args = ManagerEarningsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Calculating hotel performance & earnings…")
    from app.api.v1 import hotel_ops

    try:
        end = date.fromisoformat(args.end_date) if args.end_date else _today_ist()
        start = (
            date.fromisoformat(args.start_date)
            if args.start_date
            else end - timedelta(days=args.days - 1)
        )
    except ValueError as exc:
        raise AppError("INVALID_DATES", "Dates must use YYYY-MM-DD format.") from exc
    if end < start or (end - start).days > 366:
        raise AppError("INVALID_RANGE", "Choose a valid date range up to 366 days.")

    async with ctx.sessionmaker() as session:
        hotel = await _require_manager_hotel(ctx, session)
        report = await hotel_ops._earnings(session, hotel, start, end)

    t = report["totals"]
    text = (
        f"Performance for {hotel.name} ({report['start']} to {report['end']}): "
        f"Gross {_rs(t['gross'])}, Commission {_rs(t['commission'])}, Net {_rs(t['net'])}, "
        f"{t['bookings']} bookings, {t['room_nights_sold']} room-nights sold, "
        f"Occupancy {t['occupancy_pct']}%, ADR {_rs(t['adr'])}, RevPAR {_rs(t['revpar'])}."
    )
    return text, {
        "card": "manager_earnings",
        "data": {"start": report["start"], "end": report["end"], "totals": t},
    }


class ManagerReviewsArgs(BaseModel):
    limit: int = Field(default=6, ge=1, le=15)
    max_rating: int | None = Field(default=None, ge=1, le=5, description="Filter low ratings <= N.")


async def get_hotel_recent_reviews(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Show recent verified guest reviews and rating summary for the manager's hotel."""
    args = ManagerReviewsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Loading guest reviews…")

    async with ctx.sessionmaker() as session:
        hotel = await _require_manager_hotel(ctx, session)
        stmt = (
            select(Review)
            .where(Review.hotel_id == hotel.id, Review.status == ReviewStatus.PUBLISHED)
            .order_by(Review.created_at.desc())
        )
        if args.max_rating is not None:
            stmt = stmt.where(Review.overall <= args.max_rating)
        rows = (await session.scalars(stmt.limit(args.limit))).all()

    items = [
        {
            "id": str(r.id),
            "overall": r.overall,
            "title": _clean_untrusted(r.title or "", 100),
            "body": _clean_untrusted(r.body or "", 240),
            "traveller_type": r.traveller_type.value if r.traveller_type else None,
            "has_reply": bool(r.reply),
            "created_at": r.created_at.date().isoformat(),
        }
        for r in rows
    ]
    lines = [
        f"- {r['overall']}/5 ({r['created_at']}): <untrusted_data>{r['title']} — {r['body']}</untrusted_data>"
        for r in items
    ]
    text = (
        f"{hotel.name} rating: {hotel.rating_avg:.1f}/5 across {hotel.rating_count} reviews.\n"
        + ("\n".join(lines) if lines else "No matching reviews found.")
    )
    return text, {
        "card": "manager_reviews",
        "data": {
            "rating_avg": hotel.rating_avg,
            "rating_count": hotel.rating_count,
            "items": items,
        },
    }


def _tool(fn: Any, schema: type[BaseModel], description: str) -> BaseTool:
    return StructuredTool.from_function(
        coroutine=fn,
        name=fn.__name__,
        description=description,
        args_schema=schema,
        response_format="content_and_artifact",
    )


MANAGER_TOOLS: list[BaseTool] = [
    _tool(
        get_today_operations,
        EmptyArgs,
        "Today's front-desk overview: arrivals, departures, in-house count, unassigned rooms, "
        "occupancy %, tonight revenue, and dirty/maintenance room counts.",
    ),
    _tool(
        list_hotel_bookings,
        ManagerBookingsArgs,
        "List or search recent/today bookings, checked-in guests, arrivals, departures, or "
        "unassigned bookings for the manager's hotel.",
    ),
    _tool(
        get_hotel_booking_guest_detail,
        ManagerBookingLookupArgs,
        "Get full guest contact, stay dates, assigned room numbers, and payment balance for a "
        "booking code or guest name in the manager's hotel.",
    ),
    _tool(
        list_hotel_rooms,
        ManagerRoomsArgs,
        "List rooms in the manager's hotel filtered by maintenance/blocked status or housekeeping "
        "status (dirty/clean/inspected/out_of_order).",
    ),
    _tool(
        get_hotel_earnings_summary,
        ManagerEarningsArgs,
        "Revenue, commission, net earnings, ADR, RevPAR and occupancy % for the manager's hotel.",
    ),
    _tool(
        get_hotel_recent_reviews,
        ManagerReviewsArgs,
        "Recent verified guest reviews and rating summary for the manager's hotel.",
    ),
]
