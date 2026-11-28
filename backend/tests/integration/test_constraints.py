from typing import Any

import pytest
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, BookingRoom
from app.models.enums import BookingStatus
from tests.factories import d, make_hotel, make_user

pytestmark = pytest.mark.integration


async def _booking_room(
    session: AsyncSession, ctx: dict[str, Any], start: str, end: str, active: bool = True
) -> BookingRoom:
    guest = await make_user(session)
    booking = Booking(
        code=f"HMS-T{start[-2:]}{end[-2:]}{guest.email[4:6]}",
        guest_user_id=guest.id,
        hotel_id=ctx["hotel"].id,
        check_in=d(start),
        check_out=d(end),
        nights=(d(end) - d(start)).days,
        adults=2,
        status=BookingStatus.CONFIRMED,
    )
    session.add(booking)
    await session.flush()
    br = BookingRoom(
        booking_id=booking.id,
        room_type_id=ctx["room_type"].id,
        room_id=ctx["rooms"][0].id,
        rate_plan_id=ctx["plans"]["ep"].id,
        adults=2,
        stay_range=Range(d(start), d(end)),
        is_active=active,
    )
    session.add(br)
    await session.flush()
    return br


async def test_overlapping_active_bookings_rejected(session: AsyncSession) -> None:
    ctx = await make_hotel(session)
    await _booking_room(session, ctx, "2030-01-10", "2030-01-13")
    with pytest.raises(IntegrityError, match="no_overlapping_room_bookings"):
        await _booking_room(session, ctx, "2030-01-12", "2030-01-14")


async def test_back_to_back_and_inactive_bookings_allowed(session: AsyncSession) -> None:
    ctx = await make_hotel(session)
    await _booking_room(session, ctx, "2030-01-10", "2030-01-13")
    # check-out day == next check-in day: no overlap (ranges are [start, end))
    await _booking_room(session, ctx, "2030-01-13", "2030-01-15")
    # a cancelled (inactive) booking on the same nights doesn't block
    await _booking_room(session, ctx, "2030-01-10", "2030-01-12", active=False)
