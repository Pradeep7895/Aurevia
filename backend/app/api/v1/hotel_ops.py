"""Hotel partner operations: today view, bookings, room grid, check-in/out, rates, earnings."""

import csv
import io
import secrets
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError

from app.core.deps import CurrentHotel, HotelUser, SessionDep
from app.core.errors import AppError, NotFoundError
from app.models import (
    Booking,
    BookingRoom,
    FolioCharge,
    Hotel,
    HotelCancelRequest,
    LedgerEntry,
    Payment,
    Payout,
    RateOverride,
    Room,
    RoomHold,
    RoomType,
)
from app.models.enums import (
    BookingStatus,
    HousekeepingStatus,
    PaymentPurpose,
    PaymentStatus,
    RequestStatus,
    RoomStatus,
)
from app.services import booking_view, payments, platform_settings
from app.services.audit import audit
from app.services.booking_state import transition
from app.services.documents import verify_checkin_token
from app.services.inventory import free_rooms, load_pricing
from app.services.notifications import notify, notify_admins
from app.services.pricing import season_pct

router = APIRouter(prefix="/hotel", tags=["hotel: operations"])
IST = timedelta(hours=5, minutes=30)


def _bounds(rng: Range[date]) -> tuple[date, date]:
    assert rng.lower is not None and rng.upper is not None
    return rng.lower, rng.upper


def today_ist() -> date:
    return (datetime.now(UTC) + IST).date()


async def _hotel_booking(session: SessionDep, hotel: Hotel, code: str) -> Booking:
    booking = await session.scalar(
        select(Booking).where(Booking.code == code.upper(), Booking.hotel_id == hotel.id)
    )
    if booking is None:
        raise NotFoundError("Booking not found")
    return booking


# ------------------------------------------------------------------ today


@router.get("/dashboard/today")
async def today_view(hotel: CurrentHotel, session: SessionDep) -> dict[str, Any]:
    today = today_ist()
    base = select(Booking).where(Booking.hotel_id == hotel.id)
    arrivals = (
        await session.scalars(
            base.where(Booking.check_in == today, Booking.status == BookingStatus.CONFIRMED)
        )
    ).all()
    departures = (
        await session.scalars(
            base.where(Booking.check_out <= today, Booking.status == BookingStatus.CHECKED_IN)
        )
    ).all()
    in_house = (await session.scalars(base.where(Booking.status == BookingStatus.CHECKED_IN))).all()
    overdue = (
        await session.scalars(
            base.where(Booking.check_in < today, Booking.status == BookingStatus.CONFIRMED)
        )
    ).all()
    recent = (
        await session.scalars(
            base.where(
                Booking.confirmed_at >= datetime.now(UTC) - timedelta(hours=24),
                Booking.status.in_([BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN]),
            ).order_by(Booking.confirmed_at.desc())
        )
    ).all()
    total_rooms = int(
        await session.scalar(
            select(func.count()).where(Room.hotel_id == hotel.id, Room.status == RoomStatus.ACTIVE)
        )
        or 0
    )
    tonight = Range(today, today + timedelta(days=1))
    occupied = int(
        await session.scalar(
            select(func.count())
            .select_from(BookingRoom)
            .join(Booking, Booking.id == BookingRoom.booking_id)
            .where(
                Booking.hotel_id == hotel.id,
                BookingRoom.is_active.is_(True),
                BookingRoom.stay_range.op("&&")(tonight),
            )
        )
        or 0
    )
    tonight_revenue = 0
    for br in (
        await session.scalars(
            select(BookingRoom)
            .join(Booking, Booking.id == BookingRoom.booking_id)
            .where(
                Booking.hotel_id == hotel.id,
                BookingRoom.is_active.is_(True),
                BookingRoom.stay_range.op("&&")(tonight),
            )
        )
    ).all():
        tonight_revenue += next(
            (int(n["price"]) for n in br.nightly_prices if n["date"] == today.isoformat()), 0
        )
    dirty = int(
        await session.scalar(
            select(func.count()).where(
                Room.hotel_id == hotel.id, Room.housekeeping_status == HousekeepingStatus.DIRTY
            )
        )
        or 0
    )
    return {
        "date": today.isoformat(),
        "hotel_status": hotel.status.value,
        "arrivals": await booking_view.summaries(session, list(arrivals), with_risk=True),
        "departures": await booking_view.summaries(session, list(departures), with_risk=True),
        "in_house": await booking_view.summaries(session, list(in_house), with_risk=True),
        "overdue_arrivals": await booking_view.summaries(session, list(overdue), with_risk=True),
        "new_bookings": await booking_view.summaries(session, list(recent)[:10], with_risk=True),
        "stats": {
            "total_rooms": total_rooms,
            "occupied_tonight": occupied,
            "occupancy_pct": round(occupied * 100 / total_rooms, 1) if total_rooms else 0,
            "tonight_revenue": tonight_revenue,
            "dirty_rooms": dirty,
            "arrivals": len(arrivals),
            "departures": len(departures),
            "in_house": len(in_house),
        },
    }


# ------------------------------------------------------------------ bookings


@router.get("/bookings")
async def list_bookings(
    hotel: CurrentHotel,
    session: SessionDep,
    status: BookingStatus | None = None,
    q: str | None = Query(default=None, max_length=60),
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    stmt = select(Booking).where(
        Booking.hotel_id == hotel.id,
        Booking.status.not_in([BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED]),
    )
    if status:
        stmt = stmt.where(Booking.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Booking.code.ilike(like), Booking.guest_details["name"].astext.ilike(like))
        )
    if date_from:
        stmt = stmt.where(Booking.check_out > date_from)
    if date_to:
        stmt = stmt.where(Booking.check_in <= date_to)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.scalars(
            stmt.order_by(Booking.check_in.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    return {
        "items": await booking_view.summaries(session, list(rows), with_risk=True),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/bookings/{code}")
async def booking_detail(code: str, hotel: CurrentHotel, session: SessionDep) -> dict[str, Any]:
    booking = await _hotel_booking(session, hotel, code)
    return await booking_view.detail(session, booking, with_risk=True)


class TokenIn(BaseModel):
    token: str = Field(min_length=5, max_length=120)


@router.post("/verify-token")
async def verify_token(data: TokenIn, hotel: CurrentHotel, session: SessionDep) -> dict[str, Any]:
    """Scan a voucher QR (or type a booking code) at the front desk."""
    code = verify_checkin_token(data.token) or data.token.strip().upper()
    booking = await _hotel_booking(session, hotel, code)
    return {"code": booking.code, "status": booking.status.value}


class AssignRoomIn(BaseModel):
    booking_room_id: uuid.UUID
    room_id: uuid.UUID


@router.post("/bookings/{code}/assign-room")
async def assign_room(
    code: str, data: AssignRoomIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> dict[str, Any]:
    booking = await _hotel_booking(session, hotel, code)
    if booking.status not in (BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN):
        raise AppError("INVALID_STATUS", "Only confirmed or in-house bookings can be moved.", 409)
    br = await session.get(BookingRoom, data.booking_room_id)
    room = await session.get(Room, data.room_id)
    if br is None or br.booking_id != booking.id or room is None or room.hotel_id != hotel.id:
        raise NotFoundError("Room not found")
    if room.room_type_id != br.room_type_id:
        raise AppError("TYPE_MISMATCH", "Rooms can only be swapped within the same room type.")
    ctx = await load_pricing(session, hotel)
    current_band = ctx.band(br.floor_band)
    target_band = ctx.band_for_floor(room.floor)
    if current_band and target_band.multiplier_pct < current_band.multiplier_pct:
        raise AppError("BAND_DOWNGRADE", "The guest paid for a higher floor band.")
    if (
        br.floor_guaranteed
        and current_band
        and not current_band.contains(room.floor)
        and target_band.multiplier_pct <= current_band.multiplier_pct
    ):
        raise AppError("BAND_DOWNGRADE", "This guest has a guaranteed floor band.")
    old = br.room_id
    br.room_id = room.id
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("ROOM_TAKEN", "That room is booked for these dates.", 409) from exc
    audit(
        session,
        user.id,
        "booking.assign_room",
        "booking",
        booking.id,
        {"room_id": str(old)},
        {"room_id": str(room.id)},
    )
    await session.commit()
    return {"booking_room_id": str(br.id), "room_number": room.room_number}


@router.get("/bookings/{code}/room-options")
async def room_options(code: str, hotel: CurrentHotel, session: SessionDep) -> dict[str, Any]:
    """Free rooms a booking could be moved to (same type)."""
    booking = await _hotel_booking(session, hotel, code)
    await session.refresh(booking, ["rooms"])
    free = await free_rooms(session, [hotel.id], booking.check_in, booking.check_out)
    return {
        str(br.id): [
            {"room_id": str(r.id), "room_number": r.room_number, "floor": r.floor}
            for r in free.get(br.room_type_id, [])
        ]
        for br in booking.rooms
    }


class CheckInIn(BaseModel):
    id_type: str = Field(pattern=r"^(aadhaar|passport|driving_licence|voter_id|pan|other)$")
    id_last4: str = Field(pattern=r"^[A-Za-z0-9]{4}$")
    collect_amount: int = Field(default=0, ge=0)
    payment_method: str | None = Field(default=None, pattern=r"^(cash|card|upi|other)$")


async def _record_offline_payment(
    session: SessionDep, booking: Booking, amount: int, method: str | None
) -> None:
    if amount <= 0:
        return
    remaining = max(0, booking.total + booking.extra_charges - booking.amount_paid)
    if amount > remaining:
        raise AppError(
            "INVALID_AMOUNT",
            "Collected amount exceeds the remaining booking balance.",
            400,
        )
    session.add(
        Payment(
            booking_id=booking.id,
            purpose=PaymentPurpose.BALANCE,
            razorpay_order_id=f"{payments.OFFLINE_ORDER_PREFIX}{secrets.token_hex(8)}",
            amount=amount,
            method=f"{method or 'other'} (at hotel)",
            status=PaymentStatus.CAPTURED,
        )
    )
    booking.amount_paid += amount


@router.post("/bookings/{code}/check-in")
async def check_in(
    code: str, data: CheckInIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> dict[str, Any]:
    booking = await _hotel_booking(session, hotel, code)
    today = today_ist()
    if booking.status != BookingStatus.CONFIRMED:
        raise AppError("INVALID_STATUS", "Only confirmed bookings can be checked in.", 409)
    if not booking.check_in <= today < booking.check_out:
        raise AppError("WRONG_DATE", f"This booking starts on {booking.check_in:%d %b}.", 409)
    booking.id_verification = {
        "id_type": data.id_type,
        "id_last4": data.id_last4.upper(),
        "verified_by": str(user.id),
        "at": datetime.now(UTC).isoformat(),
    }
    await _record_offline_payment(session, booking, data.collect_amount, data.payment_method)
    await transition(session, booking, BookingStatus.CHECKED_IN, user.id, "front desk check-in")
    notify(
        session,
        booking.guest_user_id,
        "checked_in",
        f"Welcome to {hotel.name}!",
        "Enjoy your stay.",
        {"code": booking.code},
    )
    await session.commit()
    return {"status": booking.status.value}


class ChargeIn(BaseModel):
    description: str = Field(min_length=2, max_length=200)
    amount: int = Field(gt=0, le=10_000_000)


@router.post("/bookings/{code}/charges")
async def add_charge(
    code: str, data: ChargeIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> dict[str, Any]:
    booking = await _hotel_booking(session, hotel, code)
    if booking.status != BookingStatus.CHECKED_IN:
        raise AppError("INVALID_STATUS", "Charges can be added only for in-house guests.", 409)
    session.add(
        FolioCharge(
            booking_id=booking.id,
            description=data.description,
            amount=data.amount,
            created_by=user.id,
        )
    )
    booking.extra_charges += data.amount
    await session.commit()
    return {"extra_charges": booking.extra_charges}


class CheckOutIn(BaseModel):
    collect_amount: int = Field(default=0, ge=0)
    payment_method: str | None = Field(default=None, pattern=r"^(cash|card|upi|other)$")


@router.post("/bookings/{code}/check-out")
async def check_out(
    code: str, data: CheckOutIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> dict[str, Any]:
    booking = await _hotel_booking(session, hotel, code)
    if booking.status != BookingStatus.CHECKED_IN:
        raise AppError("INVALID_STATUS", "Only in-house guests can be checked out.", 409)
    await _record_offline_payment(session, booking, data.collect_amount, data.payment_method)
    balance = booking.total + booking.extra_charges - booking.amount_paid
    if balance > 0:
        raise AppError(
            "BALANCE_DUE",
            f"Collect the remaining ₹{balance / 100:,.0f} before check-out.",
            409,
            details={"balance": balance},
        )
    await session.refresh(booking, ["rooms"])
    for br in booking.rooms:
        if br.room_id:
            room = await session.get(Room, br.room_id)
            if room:
                room.housekeeping_status = HousekeepingStatus.DIRTY
    if booking.extra_charges:
        session.add(
            LedgerEntry(
                booking_id=booking.id,
                hotel_id=hotel.id,
                kind="extra",
                gross=booking.extra_charges,
                commission=0,
                tax=0,
                net_to_hotel=booking.extra_charges,
            )
        )
    await transition(session, booking, BookingStatus.CHECKED_OUT, user.id, "front desk check-out")
    await session.commit()
    return {"status": booking.status.value}


@router.post("/bookings/{code}/no-show")
async def no_show(
    code: str, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> dict[str, Any]:
    booking = await _hotel_booking(session, hotel, code)
    cutoff_hour = int(await platform_settings.get_setting(session, "no_show_cutoff_hour"))
    cutoff = datetime.combine(booking.check_in + timedelta(days=1), time(cutoff_hour)) - IST
    if datetime.now(UTC) < cutoff.replace(tzinfo=UTC):
        raise AppError(
            "TOO_EARLY",
            f"No-show can be marked after {cutoff_hour}:00 the day after arrival.",
            409,
        )
    await transition(session, booking, BookingStatus.NO_SHOW, user.id, "guest did not arrive")
    notify(
        session,
        booking.guest_user_id,
        "no_show",
        f"Booking {booking.code} marked as no-show",
        "Contact the hotel if this is a mistake.",
        {"code": booking.code},
    )
    await session.commit()
    return {"status": booking.status.value}


class CancelRequestIn(BaseModel):
    reason: str = Field(min_length=10, max_length=1000)


@router.post("/bookings/{code}/request-cancel")
async def request_cancel(
    code: str, data: CancelRequestIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> dict[str, Any]:
    booking = await _hotel_booking(session, hotel, code)
    if booking.status != BookingStatus.CONFIRMED:
        raise AppError("INVALID_STATUS", "Only confirmed bookings can be cancelled.", 409)
    existing = await session.scalar(
        select(HotelCancelRequest).where(
            HotelCancelRequest.booking_id == booking.id,
            HotelCancelRequest.status == RequestStatus.PENDING,
        )
    )
    if existing:
        raise AppError("ALREADY_REQUESTED", "A cancellation request is already pending.", 409)
    session.add(HotelCancelRequest(booking_id=booking.id, hotel_id=hotel.id, reason=data.reason))
    await notify_admins(
        session,
        "hotel_cancel_request",
        f"{hotel.name} wants to cancel {booking.code}",
        data.reason,
        {"code": booking.code},
    )
    audit(
        session,
        user.id,
        "booking.request_cancel",
        "booking",
        booking.id,
        None,
        {"reason": data.reason},
    )
    await session.commit()
    return {"status": "requested"}


# ------------------------------------------------------------------ room grid


@router.get("/room-grid")
async def room_grid(
    hotel: CurrentHotel,
    session: SessionDep,
    start: date | None = None,
    days: int = Query(14, ge=1, le=31),
) -> dict[str, Any]:
    start = start or today_ist()
    end = start + timedelta(days=days)
    span = Range(start, end)
    types = {
        rt.id: rt.name
        for rt in (
            await session.scalars(select(RoomType).where(RoomType.hotel_id == hotel.id))
        ).all()
    }
    rooms = (
        await session.scalars(
            select(Room)
            .where(Room.hotel_id == hotel.id)
            .order_by(Room.floor.desc(), Room.room_number)
        )
    ).all()
    segments: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    rows = await session.execute(
        select(BookingRoom, Booking)
        .join(Booking, Booking.id == BookingRoom.booking_id)
        .where(
            Booking.hotel_id == hotel.id,
            BookingRoom.room_id.is_not(None),
            BookingRoom.stay_range.op("&&")(span),
            or_(
                BookingRoom.is_active.is_(True),
                Booking.status.in_([BookingStatus.CHECKED_OUT, BookingStatus.COMPLETED]),
            ),
        )
    )
    for br, b in rows:
        assert br.room_id is not None
        segments[br.room_id].append(
            {
                "code": b.code,
                "guest": (b.guest_details or {}).get("name", "Guest"),
                "status": b.status.value,
                "start": max(b.check_in, start).isoformat(),
                "end": min(b.check_out, end).isoformat(),
                "check_in": b.check_in.isoformat(),
                "check_out": b.check_out.isoformat(),
                "booking_room_id": str(br.id),
            }
        )
    holds = await session.execute(
        select(RoomHold.room_id, RoomHold.stay_range).where(
            RoomHold.room_id.in_([r.id for r in rooms]),
            RoomHold.released.is_(False),
            RoomHold.expires_at > datetime.now(UTC),
            RoomHold.stay_range.op("&&")(span),
        )
    )
    for room_id, rng in holds:
        lo, hi = _bounds(rng)
        segments[room_id].append(
            {
                "code": None,
                "guest": "Held at checkout",
                "status": "held",
                "start": max(lo, start).isoformat(),
                "end": min(hi, end).isoformat(),
            }
        )
    return {
        "start": start.isoformat(),
        "days": days,
        "rooms": [
            {
                "id": str(r.id),
                "room_number": r.room_number,
                "floor": r.floor,
                "room_type_id": str(r.room_type_id),
                "room_type": types.get(r.room_type_id, ""),
                "status": r.status.value,
                "housekeeping_status": r.housekeeping_status.value,
                "segments": sorted(segments.get(r.id, []), key=lambda s: s["start"]),
            }
            for r in rooms
        ],
    }


# ------------------------------------------------------------------ rates calendar


@router.get("/rates")
async def rates_calendar(
    hotel: CurrentHotel,
    session: SessionDep,
    start: date | None = None,
    days: int = Query(default=31, ge=1, le=62),
) -> dict[str, Any]:
    start = start or today_ist()
    end = start + timedelta(days=days)
    ctx = await load_pricing(session, hotel, start, end, only_active=False)
    room_counts = dict(
        (
            await session.execute(
                select(Room.room_type_id, func.count())
                .where(Room.hotel_id == hotel.id, Room.status == RoomStatus.ACTIVE)
                .group_by(Room.room_type_id)
            )
        ).all()
    )
    booked: dict[tuple[uuid.UUID, date], int] = defaultdict(int)
    rows = await session.execute(
        select(BookingRoom.room_type_id, BookingRoom.stay_range)
        .join(Booking, Booking.id == BookingRoom.booking_id)
        .where(
            Booking.hotel_id == hotel.id,
            BookingRoom.is_active.is_(True),
            BookingRoom.stay_range.op("&&")(Range(start, end)),
        )
    )
    for rt_id, rng in rows:
        lo, hi = _bounds(rng)
        d = max(lo, start)
        while d < min(hi, end):
            booked[(rt_id, d)] += 1
            d += timedelta(days=1)
    out = []
    for rt in sorted(ctx.room_types.values(), key=lambda r: r.base_price):
        overrides = ctx.overrides.get(rt.id, {})
        cells = []
        for i in range(days):
            d = start + timedelta(days=i)
            o = overrides.get(d)
            base = o.price if o and o.price is not None else rt.base_price
            weekend = hotel.weekend_multiplier_pct if d.weekday() in (4, 5) else 100
            cells.append(
                {
                    "date": d.isoformat(),
                    "price": o.price if o else None,
                    "effective_price": round(
                        base * weekend / 100 * season_pct(d, ctx.seasons) / 100 / 100
                    )
                    * 100,
                    "closed": bool(o and o.closed),
                    "min_stay": o.min_stay if o else None,
                    "booked": booked.get((rt.id, d), 0),
                    "total_rooms": int(room_counts.get(rt.id, 0)),
                }
            )
        out.append(
            {
                "room_type_id": str(rt.id),
                "name": rt.name,
                "base_price": rt.base_price,
                "days": cells,
            }
        )
    return {"start": start.isoformat(), "days": days, "room_types": out}


class RatesUpdateIn(BaseModel):
    room_type_ids: list[uuid.UUID] = Field(min_length=1)
    start: date
    end: date  # inclusive
    weekdays: list[int] | None = Field(default=None, description="0=Mon..6=Sun; omit for all days")
    price: int | None = Field(default=None, ge=10000)
    reset_price: bool = False
    closed: bool | None = None
    min_stay: int | None = Field(default=None, ge=1, le=30)
    reset_min_stay: bool = False


@router.put("/rates")
async def update_rates(
    data: RatesUpdateIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> dict[str, Any]:
    if data.end < data.start or (data.end - data.start).days > 366:
        raise AppError("INVALID_RANGE", "Choose a date range of up to one year.")
    valid = set(
        (
            await session.scalars(
                select(RoomType.id).where(
                    RoomType.hotel_id == hotel.id, RoomType.id.in_(data.room_type_ids)
                )
            )
        ).all()
    )
    if len(valid) != len(set(data.room_type_ids)):
        raise NotFoundError("Room type not found")
    existing = {
        (o.room_type_id, o.date): o
        for o in (
            await session.scalars(
                select(RateOverride).where(
                    RateOverride.room_type_id.in_(valid),
                    and_(RateOverride.date >= data.start, RateOverride.date <= data.end),
                )
            )
        ).all()
    }
    changed = 0
    d = data.start
    while d <= data.end:
        if data.weekdays is None or d.weekday() in data.weekdays:
            for rt_id in valid:
                o = existing.get((rt_id, d))
                if o is None:
                    o = RateOverride(room_type_id=rt_id, date=d)
                    session.add(o)
                if data.price is not None:
                    o.price = data.price
                if data.reset_price:
                    o.price = None
                if data.closed is not None:
                    o.closed = data.closed
                if data.min_stay is not None:
                    o.min_stay = data.min_stay
                if data.reset_min_stay:
                    o.min_stay = None
                changed += 1
        d += timedelta(days=1)
    audit(
        session,
        user.id,
        "hotel.update_rates",
        "hotel",
        hotel.id,
        None,
        data.model_dump(mode="json", exclude={"room_type_ids"}),
    )
    await session.commit()
    return {"updated": changed}


# ------------------------------------------------------------------ earnings


async def _earnings(session: SessionDep, hotel: Hotel, start: date, end: date) -> dict[str, Any]:
    entries = (
        await session.scalars(
            select(LedgerEntry).where(
                LedgerEntry.hotel_id == hotel.id,
                func.date(LedgerEntry.created_at) >= start,
                func.date(LedgerEntry.created_at) <= end,
            )
        )
    ).all()
    daily: dict[str, dict[str, int]] = defaultdict(
        lambda: {"gross": 0, "commission": 0, "net": 0, "bookings": 0}
    )
    for e in entries:
        key = (e.created_at + IST).date().isoformat()
        daily[key]["gross"] += e.gross
        daily[key]["commission"] += e.commission
        daily[key]["net"] += e.net_to_hotel
        if e.kind == "booking":
            daily[key]["bookings"] += 1
    total_rooms = int(
        await session.scalar(
            select(func.count()).where(Room.hotel_id == hotel.id, Room.status == RoomStatus.ACTIVE)
        )
        or 0
    )
    nights = (end - start).days + 1
    room_nights_sold = 0
    room_revenue = 0
    for br in (
        await session.scalars(
            select(BookingRoom)
            .join(Booking, Booking.id == BookingRoom.booking_id)
            .where(
                Booking.hotel_id == hotel.id,
                Booking.status.in_(
                    [
                        BookingStatus.CONFIRMED,
                        BookingStatus.CHECKED_IN,
                        BookingStatus.CHECKED_OUT,
                        BookingStatus.COMPLETED,
                    ]
                ),
                BookingRoom.stay_range.op("&&")(Range(start, end + timedelta(days=1))),
            )
        )
    ).all():
        for n in br.nightly_prices:
            if start.isoformat() <= n["date"] <= end.isoformat():
                room_nights_sold += 1
                room_revenue += int(n["price"])
    gross = sum(v["gross"] for v in daily.values())
    commission = sum(v["commission"] for v in daily.values())
    available = total_rooms * nights
    series = []
    d = start
    while d <= end:
        row = daily.get(d.isoformat(), {"gross": 0, "commission": 0, "net": 0, "bookings": 0})
        series.append({"date": d.isoformat(), **row})
        d += timedelta(days=1)
    payouts = (
        await session.scalars(
            select(Payout).where(Payout.hotel_id == hotel.id).order_by(Payout.period_end.desc())
        )
    ).all()
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "totals": {
            "gross": gross,
            "commission": commission,
            "net": gross - commission,
            "bookings": sum(v["bookings"] for v in daily.values()),
            "room_nights_sold": room_nights_sold,
            "adr": room_revenue // room_nights_sold if room_nights_sold else 0,
            "occupancy_pct": round(room_nights_sold * 100 / available, 1) if available else 0,
            "revpar": room_revenue // available if available else 0,
        },
        "series": series,
        "payouts": [
            {
                "period_start": p.period_start.isoformat(),
                "period_end": p.period_end.isoformat(),
                "amount": p.amount,
                "status": p.status.value,
                "reference": p.reference,
            }
            for p in payouts
        ],
    }


@router.get("/reports/earnings")
async def earnings(
    hotel: CurrentHotel, session: SessionDep, start: date | None = None, end: date | None = None
) -> dict[str, Any]:
    end = end or today_ist()
    start = start or end - timedelta(days=29)
    if (end - start).days > 366:
        raise AppError("INVALID_RANGE", "Choose up to one year.")
    return await _earnings(session, hotel, start, end)


@router.get("/reports/earnings.csv")
async def earnings_csv(
    hotel: CurrentHotel, session: SessionDep, start: date | None = None, end: date | None = None
) -> Response:
    end = end or today_ist()
    start = start or end - timedelta(days=29)
    data = await _earnings(session, hotel, start, end)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "bookings", "gross_inr", "commission_inr", "net_inr"])
    for row in data["series"]:
        writer.writerow(
            [
                row["date"],
                row["bookings"],
                row["gross"] / 100,
                row["commission"] / 100,
                row["net"] / 100,
            ]
        )
    return Response(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="earnings-{start}-{end}.csv"'},
    )
