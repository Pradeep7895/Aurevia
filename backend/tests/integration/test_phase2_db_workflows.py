"""Additional Phase 2 integration tests for DB workflows, coupons, holds, and documents."""

from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Coupon, CouponRedemption, RoomHold
from app.models.enums import BookingStatus, DiscountType
from app.services import booking as booking_service
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers, ok
from tests.integration.test_booking_flow import _next_weekday, checkout_body, pay

pytestmark = pytest.mark.integration


async def test_coupon_checkout_redemption_and_limits(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session)
    coupon = Coupon(
        code="AUREVIA20",
        description="20% off up to Rs 1000",
        discount_type=DiscountType.PERCENT,
        value=20,
        max_discount=100_000,
        min_amount=300_000,
        valid_from=date.today() - timedelta(days=1),
        valid_to=date.today() + timedelta(days=10),
        usage_limit=2,
        per_user_limit=1,
        hotel_id=ctx["hotel"].id,
        is_active=True,
    )
    session.add(coupon)
    g1 = await make_user(session)
    g2 = await make_user(session)
    g3 = await make_user(session)
    await session.commit()

    check_in = _next_weekday()
    h1 = await auth_headers(client, g1.email)
    body1 = checkout_body(ctx, check_in, coupon_code="AUREVIA20")
    quote = ok(await client.post("/api/v1/pricing/quote", json=body1))
    assert quote["discount"] == 100_000  # 20% of 600,000 capped at 100,000

    res1 = ok(await client.post("/api/v1/bookings/checkout", headers=h1, json=body1))
    await pay(client, h1, res1["razorpay"]["order_id"])

    await session.refresh(coupon)
    assert coupon.used_count == 1
    redemptions = await session.scalar(
        select(func.count()).where(CouponRedemption.coupon_id == coupon.id)
    )
    assert redemptions == 1

    # Same user cannot reuse per_user_limit=1 coupon
    repeat = await client.post(
        "/api/v1/bookings/checkout",
        headers=h1,
        json=checkout_body(ctx, check_in + timedelta(days=5), coupon_code="AUREVIA20"),
    )
    assert repeat.status_code == 400
    assert repeat.json()["error"]["code"] == "INVALID_COUPON"

    # Second user succeeds and exhausts global usage_limit=2
    h2 = await auth_headers(client, g2.email)
    res2 = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=h2,
            json=checkout_body(ctx, check_in + timedelta(days=5), coupon_code="AUREVIA20"),
        )
    )
    await pay(client, h2, res2["razorpay"]["order_id"])

    await session.refresh(coupon)
    assert coupon.used_count == 2

    # Third user is blocked because global usage_limit is reached
    h3 = await auth_headers(client, g3.email)
    exhausted = await client.post(
        "/api/v1/bookings/checkout",
        headers=h3,
        json=checkout_body(ctx, check_in + timedelta(days=10), coupon_code="AUREVIA20"),
    )
    assert exhausted.status_code == 400
    assert exhausted.json()["error"]["code"] == "INVALID_COUPON"


async def test_expire_holds_releases_room_for_next_guest(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session, rooms_per_floor=1, floors=1)
    g1 = await make_user(session)
    g2 = await make_user(session)
    await session.commit()

    check_in = _next_weekday(14)
    h1 = await auth_headers(client, g1.email)
    h2 = await auth_headers(client, g2.email)

    body1 = checkout_body(ctx, check_in)
    first = ok(await client.post("/api/v1/bookings/checkout", headers=h1, json=body1))
    blocked = await client.post(
        "/api/v1/bookings/checkout", headers=h2, json=checkout_body(ctx, check_in)
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "ROOM_UNAVAILABLE"

    # Backdate hold expiry past the 1-minute grace window and run expiry sweep
    await session.execute(
        update(Booking)
        .where(Booking.code == first["booking_code"])
        .values(hold_expires_at=datetime.now(UTC) - timedelta(minutes=5))
    )
    await session.commit()

    expired_count = await booking_service.expire_holds(session)
    assert expired_count == 1

    b1 = await session.scalar(select(Booking).where(Booking.code == first["booking_code"]))
    assert b1 is not None and b1.status == BookingStatus.EXPIRED
    hold = await session.scalar(select(RoomHold).where(RoomHold.booking_id == b1.id))
    assert hold is not None and hold.released is True

    # Second guest can now check out and confirm the released room
    body2 = checkout_body(ctx, check_in)
    second = ok(await client.post("/api/v1/bookings/checkout", headers=h2, json=body2))
    confirmed = await pay(client, h2, second["razorpay"]["order_id"])
    assert confirmed["status"] == "confirmed"


async def test_booking_documents_and_tab_counts(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    await session.commit()
    gh = await auth_headers(client, guest.email)
    check_in = _next_weekday(20)

    body = checkout_body(ctx, check_in)
    res = ok(await client.post("/api/v1/bookings/checkout", headers=gh, json=body))
    code = res["booking_code"]

    # Unconfirmed bookings block document downloads
    assert (await client.get(f"/api/v1/bookings/{code}/voucher.pdf", headers=gh)).status_code == 409
    assert (await client.get(f"/api/v1/bookings/{code}/invoice.pdf", headers=gh)).status_code == 409
    ics_unconf = await client.get(f"/api/v1/bookings/{code}/calendar.ics", headers=gh)
    assert ics_unconf.status_code == 409

    await pay(client, gh, res["razorpay"]["order_id"])

    voucher = await client.get(f"/api/v1/bookings/{code}/voucher.pdf", headers=gh)
    assert voucher.status_code == 200
    assert voucher.headers["content-type"] == "application/pdf"
    assert voucher.content.startswith(b"%PDF-")

    invoice = await client.get(f"/api/v1/bookings/{code}/invoice.pdf", headers=gh)
    assert invoice.status_code == 200
    assert invoice.content.startswith(b"%PDF-")

    ics = await client.get(f"/api/v1/bookings/{code}/calendar.ics", headers=gh)
    assert ics.status_code == 200
    assert "text/calendar" in ics.headers["content-type"]
    assert "PRODID:-//AUREVIA//Booking//EN" in ics.text
    assert f"UID:{code}@hms" in ics.text

    # Cancel and confirm my_bookings tab counts stay accurate
    ok(await client.post(f"/api/v1/bookings/{code}/cancel", headers=gh, json={"reason": "Test"}))
    me_list = ok(await client.get("/api/v1/bookings/me?tab=cancelled", headers=gh))
    assert me_list["total"] == 1
    assert me_list["counts"]["cancelled"] == 1
    assert me_list["counts"]["upcoming"] == 0


async def test_postgres_extensions_and_schema_constraints(session: AsyncSession) -> None:
    exts = set(
        (await session.scalars(text("SELECT extname FROM pg_extension"))).all()
    )
    for required in ("postgis", "vector", "btree_gist", "pgcrypto"):
        assert required in exts

    constraint = await session.scalar(
        text(
            "SELECT conname FROM pg_constraint WHERE conname = 'no_overlapping_room_bookings'"
        )
    )
    assert constraint == "no_overlapping_room_bookings"
