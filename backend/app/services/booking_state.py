"""Booking state machine. Every status change goes through `transition`."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Booking, BookingEvent, BookingRoom, RoomHold
from app.models.enums import OCCUPYING_STATUSES, BookingStatus

S = BookingStatus
ALLOWED: dict[BookingStatus, set[BookingStatus]] = {
    S.PENDING_PAYMENT: {S.CONFIRMED, S.EXPIRED, S.FAILED, S.CANCELLED_BY_GUEST},
    # a payment that arrives after the hold expired can still confirm (if rooms are free)
    S.EXPIRED: {S.CONFIRMED, S.FAILED},
    S.CONFIRMED: {S.CHECKED_IN, S.CANCELLED_BY_GUEST, S.CANCELLED_BY_HOTEL, S.NO_SHOW},
    S.CHECKED_IN: {S.CHECKED_OUT},
    S.CHECKED_OUT: {S.COMPLETED},
    S.COMPLETED: set(),
    S.CANCELLED_BY_GUEST: set(),
    S.CANCELLED_BY_HOTEL: set(),
    S.NO_SHOW: set(),
    S.FAILED: set(),
}

_TIMESTAMPS = {
    S.CONFIRMED: "confirmed_at",
    S.CHECKED_IN: "checked_in_at",
    S.CHECKED_OUT: "checked_out_at",
    S.CANCELLED_BY_GUEST: "cancelled_at",
    S.CANCELLED_BY_HOTEL: "cancelled_at",
}


async def transition(
    session: AsyncSession,
    booking: Booking,
    to: BookingStatus,
    actor_id: uuid.UUID | None,
    reason: str | None = None,
) -> None:
    current = booking.status
    if to not in ALLOWED[current]:
        raise AppError(
            "INVALID_TRANSITION",
            f"A {current.value.replace('_', ' ')} booking can't become "
            f"{to.value.replace('_', ' ')}.",
            409,
        )
    booking.status = to
    attr = _TIMESTAMPS.get(to)
    if attr:
        setattr(booking, attr, datetime.now(UTC))
    if to in (S.CANCELLED_BY_GUEST, S.CANCELLED_BY_HOTEL) and reason:
        booking.cancel_reason = reason
    # rooms are occupied only while confirmed / checked in
    await session.execute(
        update(BookingRoom)
        .where(BookingRoom.booking_id == booking.id)
        .values(is_active=to in OCCUPYING_STATUSES)
    )
    if to != S.PENDING_PAYMENT:
        await session.execute(
            update(RoomHold).where(RoomHold.booking_id == booking.id).values(released=True)
        )
    session.add(
        BookingEvent(
            booking_id=booking.id,
            from_status=current.value,
            to_status=to.value,
            actor_user_id=actor_id,
            reason=reason,
        )
    )
