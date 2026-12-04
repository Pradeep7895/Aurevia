from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, RoomHold
from app.services import booking as booking_service
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers, ok
from tests.integration.test_booking_flow import _next_weekday, checkout_body, pay

pytestmark = pytest.mark.integration


async def _booking(session: AsyncSession, code: str) -> Booking:
    b = await session.scalar(
        select(Booking).where(Booking.code == code).execution_options(populate_existing=True)
    )
    assert b is not None
    return b


async def test_points_pay_part_of_a_stay_and_come_back_on_cancel(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session, loyalty_points=300)
    await session.commit()
    h = await auth_headers(client, guest.email)
    body = checkout_body(ctx, _next_weekday(), use_points=True)

    plain = ok(await client.post("/api/v1/pricing/quote", json={**body, "use_points": False}))
    quote = ok(await client.post("/api/v1/pricing/quote", headers=h, json=body))
    assert quote["points_used"] == 300 and quote["points_discount"] == 30000
    assert quote["discount"] == 30000 and quote["total"] < plain["total"]

    res = ok(await client.post("/api/v1/bookings/checkout", headers=h, json=body))
    assert res["total"] == quote["total"]
    await pay(client, h, res["razorpay"]["order_id"])
    await session.refresh(guest)
    assert guest.loyalty_points == 0
    assert (await _booking(session, res["booking_code"])).points_redeemed == 300

    # a second checkout can't spend the same points again
    again = ok(await client.post("/api/v1/pricing/quote", headers=h, json=body))
    assert again["points_used"] == 0

    ok(await client.post(f"/api/v1/bookings/{res['booking_code']}/cancel", headers=h, json={}))
    await session.refresh(guest)
    assert guest.loyalty_points == 300
    assert (await _booking(session, res["booking_code"])).points_redeemed == 0


async def test_points_return_when_hold_expires_and_are_retaken_on_late_payment(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session, loyalty_points=100)
    await session.commit()
    h = await auth_headers(client, guest.email)
    res = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=h,
            json=checkout_body(ctx, _next_weekday(), use_points=True),
        )
    )
    await session.refresh(guest)
    assert guest.loyalty_points == 0

    past = datetime.now(UTC) - timedelta(minutes=5)
    await session.execute(update(Booking).values(hold_expires_at=past))
    await session.execute(update(RoomHold).values(expires_at=past))
    await session.commit()
    assert await booking_service.expire_holds(session) == 1
    await session.refresh(guest)
    assert guest.loyalty_points == 100

    # the room is still free, so the late payment confirms the discounted booking
    assert (await pay(client, h, res["razorpay"]["order_id"]))["status"] == "confirmed"
    await session.refresh(guest)
    assert guest.loyalty_points == 0
    assert (await _booking(session, res["booking_code"])).points_redeemed == 100


async def test_change_dates_refunds_a_cheaper_stay_and_charges_a_dearer_one_at_hotel(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session, floors=1, rooms_per_floor=1)  # one room: own stay mustn't block
    guest = await make_user(session)
    await session.commit()
    h = await auth_headers(client, guest.email)
    check_in = _next_weekday()
    res = ok(
        await client.post(
            "/api/v1/bookings/checkout", headers=h, json=checkout_body(ctx, check_in, nights=2)
        )
    )
    await pay(client, h, res["razorpay"]["order_id"])
    code = res["booking_code"]

    def dates(start: date, nights: int) -> dict[str, str]:
        return {
            "check_in": start.isoformat(),
            "check_out": (start + timedelta(days=nights)).isoformat(),
        }

    # one night, overlapping the current stay: half the price comes back
    shorter = dates(check_in + timedelta(days=1), 1)
    preview = ok(
        await client.post(f"/api/v1/bookings/{code}/change-preview", headers=h, json=shorter)
    )
    assert preview["new_total"] < preview["old_total"] == res["total"]
    assert preview["refund_amount"] == res["total"] - preview["new_total"]
    assert preview["due_at_hotel"] == 0
    assert (await _booking(session, code)).check_in == check_in  # preview changes nothing

    done = ok(await client.post(f"/api/v1/bookings/{code}/change-dates", headers=h, json=shorter))
    assert done == preview
    b = await _booking(session, code)
    await session.refresh(b, ["rooms"])
    assert (b.check_in, b.nights, b.total) == (
        check_in + timedelta(days=1),
        1,
        preview["new_total"],
    )
    assert b.amount_refunded == preview["refund_amount"]
    assert [r.is_active for r in b.rooms] == [True]
    assert b.rooms[0].stay_range.lower == check_in + timedelta(days=1)

    # three nights: nothing to refund, the extra is due at the hotel
    longer = dates(check_in, 3)
    grown = ok(await client.post(f"/api/v1/bookings/{code}/change-dates", headers=h, json=longer))
    assert grown["refund_amount"] == 0
    assert grown["due_at_hotel"] == grown["new_total"] - res["total"] > 0
    detail = ok(await client.get(f"/api/v1/bookings/{code}", headers=h))
    assert detail["balance_due"] == grown["due_at_hotel"]

    # another guest takes the following nights; moving onto them is refused
    other = await make_user(session)
    await session.commit()
    oh = await auth_headers(client, other.email)
    after = check_in + timedelta(days=3)
    r2 = ok(
        await client.post(
            "/api/v1/bookings/checkout", headers=oh, json=checkout_body(ctx, after, nights=2)
        )
    )
    await pay(client, oh, r2["razorpay"]["order_id"])
    blocked = await client.post(
        f"/api/v1/bookings/{code}/change-dates", headers=h, json=dates(after, 1)
    )
    assert blocked.status_code == 409

    # past the free-cancellation deadline, changes go through the hotel
    await session.execute(
        update(Booking)
        .where(Booking.code == code)
        .values(cancellation_policy={"name": "Flexible", "rules": [], "free_until": None})
    )
    await session.commit()
    late = await client.post(f"/api/v1/bookings/{code}/change-preview", headers=h, json=shorter)
    assert late.status_code == 409 and late.json()["error"]["code"] == "CHANGE_NOT_ALLOWED"

    # someone else's booking can't be changed
    stranger = await client.post(
        f"/api/v1/bookings/{code}/change-preview", headers=oh, json=shorter
    )
    assert stranger.status_code in (403, 404)
