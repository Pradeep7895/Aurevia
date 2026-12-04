from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, Coupon, CouponRedemption
from app.models.enums import BookingStatus, DiscountType, Role
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers, ok
from tests.integration.test_booking_flow import _next_weekday, checkout_body, pay

pytestmark = pytest.mark.integration


async def test_guest_asks_hotel_answers_and_answer_goes_public(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session)
    guest, other_owner = await make_user(session), await make_user(session, Role.HOTEL)
    await session.commit()
    gh = await auth_headers(client, guest.email)
    hh = await auth_headers(client, ctx["owner"].email)
    hid = ctx["hotel"].id

    assert (
        await client.post(f"/api/v1/hotels/{hid}/questions", json={"question": "x" * 20})
    ).status_code == 401
    ok(
        await client.post(
            f"/api/v1/hotels/{hid}/questions",
            headers=gh,
            json={"question": "Is there free parking for guests?"},
        ),
        201,
    )
    assert ok(await client.get(f"/api/v1/hotels/{hid}/questions")) == []  # unanswered stays private

    inbox = ok(await client.get("/api/v1/hotel/questions", headers=hh))
    assert [q["question"] for q in inbox] == ["Is there free parking for guests?"]
    qid = inbox[0]["id"]
    oh = await auth_headers(client, other_owner.email)
    stranger = await client.put(
        f"/api/v1/hotel/questions/{qid}/answer", headers=oh, json={"answer": "No"}
    )
    assert stranger.status_code in (403, 404)

    ok(
        await client.put(
            f"/api/v1/hotel/questions/{qid}/answer",
            headers=hh,
            json={"answer": "Yes, free covered parking."},
        )
    )
    public = ok(await client.get(f"/api/v1/hotels/{hid}/questions"))
    assert [(q["question"], q["answer"]) for q in public] == [
        ("Is there free parking for guests?", "Yes, free covered parking.")
    ]
    notes = ok(await client.get("/api/v1/notifications", headers=gh))
    assert notes["items"][0]["type"] == "question_answered"

    ok(await client.post(f"/api/v1/hotel/questions/{qid}/hide", headers=hh))
    assert ok(await client.get(f"/api/v1/hotels/{hid}/questions")) == []


async def test_hotel_deal_discounts_quote_and_stacks_under_coupon(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    session.add(
        Coupon(code="EXTRA10", discount_type=DiscountType.PERCENT, value=10, per_user_limit=5)
    )
    await session.commit()
    gh = await auth_headers(client, guest.email)
    hh = await auth_headers(client, ctx["owner"].email)
    check_in = _next_weekday(40)
    body = checkout_body(ctx, check_in)
    before = ok(await client.post("/api/v1/pricing/quote", json=body))

    bad = await client.post(
        "/api/v1/hotel/deals",
        headers=hh,
        json={"name": "Odd", "discount_pct": 10, "min_days_ahead": 9, "max_days_ahead": 3},
    )
    assert bad.status_code == 422
    deal = ok(
        await client.post(
            "/api/v1/hotel/deals",
            headers=hh,
            json={"name": "Early bird", "discount_pct": 20, "min_days_ahead": 30},
        ),
        201,
    )
    assert deal["description"] == "20% off when you book 30+ days ahead"
    hotel = ok(await client.get(f"/api/v1/hotels/{ctx['hotel'].slug}"))
    assert [d["name"] for d in hotel["deals"]] == ["Early bird"]

    quote = ok(await client.post("/api/v1/pricing/quote", json=body))
    sub = before["subtotal"]
    assert quote["deal"] == {"name": "Early bird", "discount_pct": 20, "amount": sub * 20 // 100}
    assert quote["total"] < before["total"]
    # too soon for the early-bird deal
    soon = ok(await client.post("/api/v1/pricing/quote", json=checkout_body(ctx, _next_weekday(5))))
    assert soon["deal"] is None

    # a coupon applies to what's left after the deal, and only its own share is recorded
    with_coupon = {**body, "coupon_code": "EXTRA10"}
    res = ok(await client.post("/api/v1/bookings/checkout", headers=gh, json=with_coupon))
    deal_amount = sub * 20 // 100
    coupon_amount = (sub - deal_amount) * 10 // 100
    booking = await session.scalar(select(Booking).where(Booking.code == res["booking_code"]))
    assert booking is not None and booking.discount == deal_amount + coupon_amount
    redemption = await session.scalar(
        select(CouponRedemption).where(CouponRedemption.booking_id == booking.id)
    )
    assert redemption is not None and redemption.amount == coupon_amount

    ok(await client.delete(f"/api/v1/hotel/deals/{deal['id']}", headers=hh))
    assert ok(await client.post("/api/v1/pricing/quote", json=body))["deal"] is None


async def test_repeat_no_shows_are_flagged_and_must_pay_online(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx = await make_hotel(session, pay_at_hotel_enabled=True)
    guest = await make_user(session)
    await session.commit()
    gh = await auth_headers(client, guest.email)
    hh = await auth_headers(client, ctx["owner"].email)
    pay_later = checkout_body(ctx, _next_weekday(), payment_option="pay_at_hotel")
    code = ok(await client.post("/api/v1/bookings/checkout", headers=gh, json=pay_later))[
        "booking_code"
    ]

    listing = ok(await client.get("/api/v1/hotel/bookings", headers=hh))
    assert listing["items"][0]["guest_risk"]["level"] == "low"
    mine = ok(await client.get(f"/api/v1/bookings/{code}", headers=gh))
    assert "guest_risk" not in mine  # guests never see their own flag

    # two past stays the guest never turned up for
    for days in (30, 20):
        past = date.today() - timedelta(days=days)
        session.add(
            Booking(
                code=f"HMS-NS{days}",
                guest_user_id=guest.id,
                hotel_id=ctx["hotel"].id,
                check_in=past,
                check_out=past + timedelta(days=1),
                nights=1,
                adults=2,
                status=BookingStatus.NO_SHOW,
            )
        )
    await session.commit()

    detail = ok(await client.get(f"/api/v1/hotel/bookings/{code}", headers=hh))
    assert detail["guest_risk"]["level"] == "high"
    assert detail["guest_risk"]["reasons"] == ["2 no-shows"]

    refused = await client.post("/api/v1/pricing/quote", headers=gh, json=pay_later)
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "PAY_ONLINE_REQUIRED"
    online = checkout_body(ctx, _next_weekday(), idempotency_key="online-after-no-shows")
    res = ok(await client.post("/api/v1/bookings/checkout", headers=gh, json=online))
    assert (await pay(client, gh, res["razorpay"]["order_id"]))["status"] == "confirmed"
