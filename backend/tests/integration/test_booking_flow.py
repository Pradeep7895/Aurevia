import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, BookingRoom, Coupon, CouponRedemption, LedgerEntry, Refund, RoomHold
from app.models.enums import BookingStatus, DiscountType
from app.services import booking as booking_service
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers, ok

pytestmark = pytest.mark.integration


def _next_weekday(offset_days: int = 10) -> date:
    d = date.today() + timedelta(days=offset_days)
    while d.weekday() >= 4:  # avoid weekend multipliers to keep numbers simple
        d += timedelta(days=1)
    return d


def checkout_body(
    ctx: dict[str, Any], check_in: date, nights: int = 2, **kw: Any
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "hotel_id": str(ctx["hotel"].id),
        "check_in": check_in.isoformat(),
        "check_out": (check_in + timedelta(days=nights)).isoformat(),
        "rooms": [
            {
                "room_type_id": str(ctx["room_type"].id),
                "rate_plan_id": str(ctx["plans"]["ep"].id),
                "floor_band": kw.pop("floor_band", None),
                "adults": 2,
                "children_ages": [],
            }
        ],
        "addons": kw.pop("addons", []),
        "payment_option": kw.pop("payment_option", "full"),
        "guest": {"name": "Riya Sharma", "email": "riya@example.com", "phone": "9876543210"},
        "idempotency_key": kw.pop("idempotency_key", uuid.uuid4().hex),
        "accept_policies": True,
    }
    body.update(kw)
    return body


async def pay(client: AsyncClient, headers: dict[str, str], order_id: str) -> dict[str, Any]:
    signed = ok(
        await client.post(
            "/api/v1/payments/mock/complete", headers=headers, json={"order_id": order_id}
        )
    )
    result: dict[str, Any] = ok(
        await client.post("/api/v1/payments/verify", headers=headers, json=signed)
    )
    return result


async def test_quote_matches_checkout_and_payment_confirms(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    await session.commit()
    h = await auth_headers(client, guest.email)
    check_in = _next_weekday()

    body = checkout_body(
        ctx,
        check_in,
        floor_band="upper",
        addons=[{"addon_id": str(ctx["addon"].id), "quantity": 1}],
    )
    quote = ok(await client.post("/api/v1/pricing/quote", json=body))
    # 3000 x 1.2 (upper band) = 3600 per night x 2 nights + pickup 1200
    assert quote["room_subtotal"] == 720000
    assert quote["addons_subtotal"] == 120000
    assert quote["tax"] == 720000 * 5 // 100 + 120000 * 18 // 100
    assert quote["rooms"][0]["floor_band"] == "upper"

    res = ok(await client.post("/api/v1/bookings/checkout", headers=h, json=body))
    assert res["status"] == "pending_payment"
    assert res["total"] == quote["total"]
    assert res["razorpay"]["mock"] is True
    code = res["booking_code"]

    # idempotent: same key returns the same booking
    again = ok(await client.post("/api/v1/bookings/checkout", headers=h, json=body))
    assert again["booking_code"] == code

    confirmed = await pay(client, h, res["razorpay"]["order_id"])
    assert confirmed["status"] == "confirmed"
    detail = ok(await client.get(f"/api/v1/bookings/{code}", headers=h))
    assert detail["amount_paid"] == quote["total"]
    assert detail["rooms"][0]["floor"] >= 8  # guaranteed upper floor
    assert detail["rooms"][0]["room_number"]
    # ledger entry with commission
    ledger = await session.scalar(
        select(LedgerEntry).where(LedgerEntry.booking_id == uuid.UUID(detail["id"]))
    )
    assert ledger is not None and ledger.commission > 0

    # documents
    pdf = await client.get(f"/api/v1/bookings/{code}/voucher.pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    inv = await client.get(f"/api/v1/bookings/{code}/invoice.pdf", headers=h)
    assert inv.status_code == 200 and inv.content.startswith(b"%PDF")

    # another guest can't see it
    other = await make_user(session)
    await session.commit()
    oh = await auth_headers(client, other.email)
    assert (await client.get(f"/api/v1/bookings/{code}", headers=oh)).status_code == 404

    mine = ok(await client.get("/api/v1/bookings/me?tab=upcoming", headers=h))
    assert mine["items"][0]["code"] == code


async def test_last_room_race_only_one_wins(app: FastAPI, session: AsyncSession) -> None:
    ctx = await make_hotel(session, floors=1, rooms_per_floor=1)
    guests = [await make_user(session) for _ in range(8)]
    await session.commit()
    check_in = _next_weekday()

    async def attempt(email: str) -> int:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            h = await auth_headers(c, email)
            r = await c.post(
                "/api/v1/bookings/checkout", headers=h, json=checkout_body(ctx, check_in)
            )
            return r.status_code

    codes = await asyncio.gather(*(attempt(g.email) for g in guests))
    assert codes.count(200) == 1, codes
    assert all(c == 409 for c in codes if c != 200), codes


async def test_cancel_refund_follows_policy(client: AsyncClient, session: AsyncSession) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    await session.commit()
    h = await auth_headers(client, guest.email)
    res = ok(
        await client.post(
            "/api/v1/bookings/checkout", headers=h, json=checkout_body(ctx, _next_weekday())
        )
    )
    await pay(client, h, res["razorpay"]["order_id"])
    code = res["booking_code"]

    preview = ok(await client.get(f"/api/v1/bookings/{code}/cancel-preview", headers=h))
    assert preview["can_cancel"] and preview["refund_amount"] == res["total"]  # >24h: full refund
    result = ok(
        await client.post(
            f"/api/v1/bookings/{code}/cancel", headers=h, json={"reason": "plans changed"}
        )
    )
    assert result["status"] == "cancelled_by_guest"
    assert result["refund_amount"] == res["total"]

    booking = await session.scalar(select(Booking).where(Booking.code == code))
    assert booking is not None
    await session.refresh(booking)
    assert booking.amount_refunded == res["total"]
    active = await session.scalar(
        select(func.count()).where(
            BookingRoom.booking_id == booking.id, BookingRoom.is_active.is_(True)
        )
    )
    assert active == 0  # room released
    refund = await session.scalar(select(Refund).where(Refund.booking_id == booking.id))
    assert refund is not None and refund.status.value == "processed"

    # cancelling twice is refused
    res2 = await client.post(f"/api/v1/bookings/{code}/cancel", headers=h, json={})
    assert res2.status_code == 409


async def test_late_payment_after_hold_expiry(client: AsyncClient, session: AsyncSession) -> None:
    ctx = await make_hotel(session, floors=1, rooms_per_floor=1)
    first, second = await make_user(session), await make_user(session)
    await session.commit()
    check_in = _next_weekday()
    h1 = await auth_headers(client, first.email)
    r1 = ok(
        await client.post(
            "/api/v1/bookings/checkout", headers=h1, json=checkout_body(ctx, check_in)
        )
    )

    # first guest's hold expires...
    past = datetime.now(UTC) - timedelta(minutes=5)
    await session.execute(update(Booking).values(hold_expires_at=past))
    await session.execute(update(RoomHold).values(expires_at=past))
    await session.commit()
    assert await booking_service.expire_holds(session) == 1

    # ...a second guest books and pays for the only room
    h2 = await auth_headers(client, second.email)
    r2 = ok(
        await client.post(
            "/api/v1/bookings/checkout", headers=h2, json=checkout_body(ctx, check_in)
        )
    )
    assert (await pay(client, h2, r2["razorpay"]["order_id"]))["status"] == "confirmed"

    # the first guest's late payment can't confirm: booking fails and is refunded in full
    late = await pay(client, h1, r1["razorpay"]["order_id"])
    assert late["status"] == "failed"
    b1 = await session.scalar(select(Booking).where(Booking.code == r1["booking_code"]))
    assert b1 is not None
    await session.refresh(b1)
    assert b1.status == BookingStatus.FAILED
    assert b1.amount_refunded == r1["total"]


async def test_pay_at_hotel_confirms_instantly(client: AsyncClient, session: AsyncSession) -> None:
    ctx = await make_hotel(session, pay_at_hotel_enabled=True)
    guest = await make_user(session)
    await session.commit()
    h = await auth_headers(client, guest.email)
    res = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=h,
            json=checkout_body(ctx, _next_weekday(), payment_option="pay_at_hotel"),
        )
    )
    assert res["status"] == "confirmed"
    assert res["amount_payable_now"] == 0
    assert res["razorpay"] is None


async def test_occupancy_and_option_validation(client: AsyncClient, session: AsyncSession) -> None:
    ctx = await make_hotel(session)
    await session.commit()
    body = checkout_body(ctx, _next_weekday())
    body["rooms"][0]["adults"] = 5
    res = await client.post("/api/v1/pricing/quote", json=body)
    assert res.status_code == 400 and res.json()["error"]["code"] == "OCCUPANCY_EXCEEDED"
    body = checkout_body(ctx, _next_weekday(), payment_option="pay_at_hotel")
    res = await client.post("/api/v1/pricing/quote", json=body)
    assert res.json()["error"]["code"] == "PAYMENT_OPTION_UNAVAILABLE"


async def test_search_and_availability(client: AsyncClient, session: AsyncSession) -> None:
    near = await make_hotel(session, lat=28.6320, lng=77.2170, name="Near Hotel")
    await make_hotel(session, lat=28.70, lng=77.30, name="Far Hotel")
    await make_hotel(session, lat=19.07, lng=72.87, city="Mumbai", name="Other City")
    await session.commit()
    check_in = _next_weekday()
    res = ok(
        await client.get(
            "/api/v1/hotels/search",
            params={
                "lat": 28.6315,
                "lng": 77.2167,
                "radius_km": 20,
                "user_lat": 28.6315,
                "user_lng": 77.2167,
                "check_in": check_in.isoformat(),
                "check_out": (check_in + timedelta(days=1)).isoformat(),
                "sort": "distance",
            },
        )
    )
    names = [i["name"] for i in res["items"]]
    assert names == ["Near Hotel", "Far Hotel"]
    assert res["items"][0]["distance_from_user_km"] < 1
    assert res["items"][0]["from_price"] == 270000  # cheapest plan: 10% off non-refundable

    avail = ok(
        await client.get(
            f"/api/v1/hotels/{near['hotel'].id}/availability",
            params={
                "check_in": check_in.isoformat(),
                "check_out": (check_in + timedelta(days=1)).isoformat(),
                "rooms": '[{"adults":2,"children":[]}]',
            },
        )
    )
    rt = avail["room_types"][0]
    assert rt["available"] == 18
    prices = {b["code"]: b["plans"][0]["total"] for b in rt["bands"]}
    assert prices["upper"] > prices["middle"] > prices["lower"]


async def test_coupon_concurrency_limits_and_hold_release_aur002(
    app: FastAPI, client: AsyncClient, session: AsyncSession
) -> None:
    hotel_a = await make_hotel(session, name="Coupon Race A")
    hotel_b = await make_hotel(session, name="Coupon Race B")
    guest1 = await make_user(session)
    guest2 = await make_user(session)
    global_once = Coupon(
        code="ONCEONLY",
        discount_type=DiscountType.FLAT,
        value=50_000,
        min_amount=100_000,
        usage_limit=1,
        per_user_limit=1,
        is_active=True,
    )
    multi_user_limit = Coupon(
        code="PERUSER1",
        discount_type=DiscountType.FLAT,
        value=50_000,
        min_amount=100_000,
        usage_limit=10,
        per_user_limit=1,
        is_active=True,
    )
    session.add_all([global_once, multi_user_limit])
    await session.commit()

    check_in = _next_weekday(15)

    # 1. Parallel checkouts across DIFFERENT hotels for a usage_limit=1 coupon -> only 1 succeeds
    async def race_global(email: str, ctx: dict[str, Any]) -> int:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            h = await auth_headers(c, email)
            r = await c.post(
                "/api/v1/bookings/checkout",
                headers=h,
                json=checkout_body(ctx, check_in, coupon_code="ONCEONLY"),
            )
            return r.status_code

    statuses = await asyncio.gather(
        race_global(guest1.email, hotel_a),
        race_global(guest2.email, hotel_b),
    )
    assert sorted(statuses) == [200, 400], statuses
    await session.refresh(global_once)
    assert global_once.used_count == 1

    # 2. Same user racing per_user_limit=1 across DIFFERENT hotels -> only 1 succeeds
    async def race_per_user(ctx: dict[str, Any]) -> int:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            h = await auth_headers(c, guest1.email)
            r = await c.post(
                "/api/v1/bookings/checkout",
                headers=h,
                json=checkout_body(ctx, check_in, coupon_code="PERUSER1"),
            )
            return r.status_code

    user_statuses = await asyncio.gather(race_per_user(hotel_a), race_per_user(hotel_b))
    assert sorted(user_statuses) == [200, 400], user_statuses

    # 3. Cancelling / expiring unpaid PENDING_PAYMENT hold releases ONCEONLY back to quota
    winner_code = await session.scalar(
        select(Booking.code).where(Booking.coupon_id == global_once.id)
    )
    assert winner_code is not None
    winner = await session.scalar(select(Booking).where(Booking.code == winner_code))
    assert winner is not None
    winner_email = guest1.email if winner.guest_user_id == guest1.id else guest2.email
    wh = await auth_headers(client, winner_email)
    ok(
        await client.post(
            f"/api/v1/bookings/{winner_code}/cancel",
            headers=wh,
            json={"reason": "drop"},
        )
    )

    await session.refresh(global_once)
    assert global_once.used_count == 0
    remaining_redemptions = await session.scalar(
        select(func.count()).where(CouponRedemption.coupon_id == global_once.id)
    )
    assert remaining_redemptions == 0

    # Now guest2 can cleanly redeem ONCEONLY after the unpaid hold was cancelled
    h2 = await auth_headers(client, guest2.email)
    reclaimed = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=h2,
            json=checkout_body(hotel_b, check_in, coupon_code="ONCEONLY"),
        )
    )
    assert (
        reclaimed["total"]
        < ok(
            await client.post(
                "/api/v1/pricing/quote",
                json=checkout_body(hotel_b, check_in),
            )
        )["total"]
    )

    # Confirming reclaimed booking does NOT double-increment used_count
    confirmed = await pay(client, h2, reclaimed["razorpay"]["order_id"])
    assert confirmed["status"] == "confirmed"
    await session.refresh(global_once)
    assert global_once.used_count == 1
