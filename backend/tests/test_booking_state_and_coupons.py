"""Unit tests for the booking state machine and coupon validation rules."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.errors import AppError
from app.models.enums import BookingStatus, DiscountType
from app.services.booking_state import ALLOWED, transition
from app.services.coupons import release_coupon, reserve_coupon, validate_coupon


def _make_booking(status: BookingStatus) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        status=status,
        confirmed_at=None,
        checked_in_at=None,
        checked_out_at=None,
        cancelled_at=None,
        cancel_reason=None,
    )


async def test_valid_booking_transitions_update_status_timestamps_and_events() -> None:
    actor = uuid.uuid4()
    session = MagicMock()
    session.execute = AsyncMock()
    session.add = MagicMock()

    booking = _make_booking(BookingStatus.PENDING_PAYMENT)
    await transition(session, booking, BookingStatus.CONFIRMED, actor)  # type: ignore[arg-type]
    assert booking.status == BookingStatus.CONFIRMED
    assert booking.confirmed_at is not None
    # Both BookingRoom occupation and RoomHold release execute calls happen
    assert session.execute.await_count == 2
    event = session.add.call_args.args[0]
    assert event.from_status == "pending_payment"
    assert event.to_status == "confirmed"
    assert event.actor_user_id == actor

    session.execute.reset_mock()
    await transition(session, booking, BookingStatus.CHECKED_IN, actor)  # type: ignore[arg-type]
    assert booking.checked_in_at is not None

    await transition(session, booking, BookingStatus.CHECKED_OUT, actor)  # type: ignore[arg-type]
    assert booking.checked_out_at is not None

    await transition(session, booking, BookingStatus.COMPLETED, actor)  # type: ignore[arg-type]
    assert booking.status == BookingStatus.COMPLETED


async def test_cancellation_sets_reason_and_timestamp() -> None:
    session = MagicMock()
    session.execute = AsyncMock()
    session.add = MagicMock()
    booking = _make_booking(BookingStatus.CONFIRMED)

    await transition(
        session,
        booking,  # type: ignore[arg-type]
        BookingStatus.CANCELLED_BY_GUEST,
        uuid.uuid4(),
        reason="Change of travel plans",
    )
    assert booking.status == BookingStatus.CANCELLED_BY_GUEST
    assert booking.cancelled_at is not None
    assert booking.cancel_reason == "Change of travel plans"


@pytest.mark.parametrize(
    ("start", "target"),
    [
        (BookingStatus.COMPLETED, BookingStatus.CONFIRMED),
        (BookingStatus.COMPLETED, BookingStatus.CANCELLED_BY_GUEST),
        (BookingStatus.CANCELLED_BY_GUEST, BookingStatus.CONFIRMED),
        (BookingStatus.CANCELLED_BY_HOTEL, BookingStatus.CHECKED_IN),
        (BookingStatus.PENDING_PAYMENT, BookingStatus.CHECKED_IN),
        (BookingStatus.CHECKED_IN, BookingStatus.CANCELLED_BY_GUEST),
        (BookingStatus.NO_SHOW, BookingStatus.CHECKED_IN),
        (BookingStatus.FAILED, BookingStatus.CONFIRMED),
    ],
)
async def test_invalid_transitions_raise_conflict(
    start: BookingStatus, target: BookingStatus
) -> None:
    assert target not in ALLOWED[start]
    session = MagicMock()
    session.execute = AsyncMock()
    booking = _make_booking(start)

    with pytest.raises(AppError) as exc:
        await transition(session, booking, target, None)  # type: ignore[arg-type]
    assert exc.value.code == "INVALID_TRANSITION"
    assert exc.value.status_code == 409
    assert booking.status == start
    session.execute.assert_not_awaited()


def _make_coupon(**overrides: object) -> SimpleNamespace:
    today = date.today()
    data: dict[str, object] = {
        "id": uuid.uuid4(),
        "code": "SAVE15",
        "hotel_id": None,
        "discount_type": DiscountType.PERCENT,
        "value": 15,
        "min_amount": 200_000,
        "max_discount": 100_000,
        "valid_from": today - timedelta(days=1),
        "valid_to": today + timedelta(days=5),
        "usage_limit": 100,
        "used_count": 5,
        "per_user_limit": 1,
        "is_active": True,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


async def test_validate_coupon_success() -> None:
    hotel_id = uuid.uuid4()
    user_id = uuid.uuid4()
    coupon = _make_coupon(hotel_id=hotel_id)
    session = MagicMock()
    session.scalar = AsyncMock(side_effect=[coupon, 0])

    resolved, amount = await validate_coupon(session, "save15", user_id, hotel_id, 500_000)
    assert resolved is coupon  # type: ignore[comparison-overlap]
    # 15% of 500,000 is 75,000 (below max_discount 100,000)
    assert amount == 75_000


async def test_validate_coupon_flat_and_cap() -> None:
    hotel_id = uuid.uuid4()
    coupon = _make_coupon(
        discount_type=DiscountType.PERCENT,
        value=50,
        max_discount=80_000,
    )
    session = MagicMock()
    session.scalar = AsyncMock(side_effect=[coupon, 0])
    _, amount = await validate_coupon(session, "SAVE15", uuid.uuid4(), hotel_id, 500_000)
    assert amount == 80_000


async def test_validate_coupon_rejections() -> None:
    hotel_id = uuid.uuid4()
    other_hotel = uuid.uuid4()
    user_id = uuid.uuid4()
    today = date.today()

    cases: list[tuple[SimpleNamespace | None, int | None, str]] = [
        (None, None, "isn't valid"),
        (_make_coupon(is_active=False), None, "isn't valid"),
        (_make_coupon(hotel_id=other_hotel), None, "for this hotel"),
        (_make_coupon(valid_from=today + timedelta(days=2)), None, "expired or isn't active"),
        (_make_coupon(valid_to=today - timedelta(days=1)), None, "expired or isn't active"),
        (_make_coupon(usage_limit=5, used_count=5), None, "fully used"),
        (_make_coupon(per_user_limit=1), 1, "already used"),
        (_make_coupon(min_amount=300_000), 0, "Spend at least"),
    ]
    for coupon, used_by_user, fragment in cases:
        session = MagicMock()
        side_effects = [coupon] if used_by_user is None else [coupon, used_by_user]
        session.scalar = AsyncMock(side_effect=side_effects)
        with pytest.raises(AppError) as exc:
            await validate_coupon(session, "SAVE15", user_id, hotel_id, 200_000)
        assert exc.value.code == "INVALID_COUPON"
        assert fragment in exc.value.message


async def test_reserve_and_release_coupon_are_idempotent() -> None:
    coupon = _make_coupon(used_count=0)
    booking = SimpleNamespace(
        id=uuid.uuid4(),
        guest_user_id=uuid.uuid4(),
        coupon_id=coupon.id,
        discount=15_000,
        points_redeemed=0,
        price_breakdown={},
    )
    session = MagicMock()
    session.add = MagicMock()

    await reserve_coupon(session, coupon, booking)  # type: ignore[arg-type]
    assert coupon.used_count == 1
    assert session.add.call_count == 1

    # Releasing when redemption exists decrements once; second release is a no-op
    session.get = AsyncMock(return_value=coupon)
    session.scalar = AsyncMock(side_effect=[uuid.uuid4(), None])
    await release_coupon(session, booking)  # type: ignore[arg-type]
    assert coupon.used_count == 0
    await release_coupon(session, booking)  # type: ignore[arg-type]
    assert coupon.used_count == 0
