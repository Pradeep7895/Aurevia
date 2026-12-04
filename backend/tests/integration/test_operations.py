from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.hotel_ops import today_ist
from app.core.security import create_access_token
from app.models import Booking
from app.models.enums import Role
from app.services.documents import checkin_token
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers, ok
from tests.integration.test_booking_flow import checkout_body, pay

pytestmark = pytest.mark.integration


async def _confirmed_booking(client: AsyncClient, session: AsyncSession) -> dict[str, Any]:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    admin = await make_user(session, Role.ADMIN)
    await session.commit()
    gh = await auth_headers(client, guest.email)
    check_in = date.today() + timedelta(days=3)
    res = ok(
        await client.post(
            "/api/v1/bookings/checkout", headers=gh, json=checkout_body(ctx, check_in)
        )
    )
    await pay(client, gh, res["razorpay"]["order_id"])
    # time-travel: make the stay start today so the front desk can check the guest in
    nights = 2
    await session.execute(
        update(Booking)
        .where(Booking.code == res["booking_code"])
        .values(check_in=today_ist(), check_out=today_ist() + timedelta(days=nights))
    )
    await session.commit()
    return {
        "ctx": ctx,
        "code": res["booking_code"],
        "total": res["total"],
        "gh": gh,
        "hh": await auth_headers(client, ctx["owner"].email),
        "ah": await auth_headers(client, admin.email),
    }


async def test_front_desk_stay_and_review(client: AsyncClient, session: AsyncSession) -> None:
    s = await _confirmed_booking(client, session)
    code, hh, gh = s["code"], s["hh"], s["gh"]

    today = ok(await client.get("/api/v1/hotel/dashboard/today", headers=hh))
    assert [a["code"] for a in today["arrivals"]] == [code]

    # QR token from the voucher resolves to the booking
    found = ok(
        await client.post(
            "/api/v1/hotel/verify-token", headers=hh, json={"token": checkin_token(code)}
        )
    )
    assert found["code"] == code

    # review before the stay is refused
    review = {
        "booking_code": code,
        "overall": 5,
        "cleanliness": 5,
        "location": 4,
        "staff": 5,
        "comfort": 5,
        "value": 4,
        "title": "Lovely stay",
        "body": "Clean rooms, friendly staff and great breakfast.",
    }
    assert (await client.post("/api/v1/reviews", headers=gh, json=review)).status_code == 409

    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{code}/check-in",
            headers=hh,
            json={"id_type": "aadhaar", "id_last4": "1234"},
        )
    )
    grid = ok(await client.get("/api/v1/hotel/room-grid", headers=hh))
    assert any(seg["code"] == code for r in grid["rooms"] for seg in r["segments"])

    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{code}/charges",
            headers=hh,
            json={"description": "Minibar", "amount": 45000},
        )
    )
    # checkout is blocked until the extra charge is paid
    res = await client.post(f"/api/v1/hotel/bookings/{code}/check-out", headers=hh, json={})
    assert res.status_code == 409 and res.json()["error"]["details"]["balance"] == 45000
    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{code}/check-out",
            headers=hh,
            json={"collect_amount": 45000, "payment_method": "upi"},
        )
    )

    created = ok(await client.post("/api/v1/reviews", headers=gh, json=review), 201)
    assert (await client.post("/api/v1/reviews", headers=gh, json=review)).status_code == 409
    ok(
        await client.put(
            f"/api/v1/hotel/reviews/{created['id']}/reply",
            headers=hh,
            json={"body": "Thank you, come back soon!"},
        )
    )
    listing = ok(await client.get(f"/api/v1/hotels/{s['ctx']['hotel'].id}/reviews"))
    assert listing["items"][0]["reply"]["body"].startswith("Thank you")
    hotel_reviews = ok(await client.get("/api/v1/hotel/reviews", headers=hh))
    assert hotel_reviews["rating_count"] == 1 and hotel_reviews["rating_avg"] == 5

    earnings = ok(await client.get("/api/v1/hotel/reports/earnings", headers=hh))
    assert earnings["totals"]["gross"] == s["total"] + 45000


async def test_rates_calendar_changes_quote(client: AsyncClient, session: AsyncSession) -> None:
    ctx = await make_hotel(session)
    await session.commit()
    hh = await auth_headers(client, ctx["owner"].email)
    day = date.today() + timedelta(days=20)
    ok(
        await client.put(
            "/api/v1/hotel/rates",
            headers=hh,
            json={
                "room_type_ids": [str(ctx["room_type"].id)],
                "start": day.isoformat(),
                "end": day.isoformat(),
                "price": 500000,
            },
        )
    )
    cal = ok(await client.get(f"/api/v1/hotel/rates?start={day.isoformat()}&days=1", headers=hh))
    assert cal["room_types"][0]["days"][0]["price"] == 500000
    quote = ok(await client.post("/api/v1/pricing/quote", json=checkout_body(ctx, day, nights=1)))
    assert quote["room_subtotal"] == 500000  # lower band, no weekend multiplier in factory
    ok(
        await client.put(
            "/api/v1/hotel/rates",
            headers=hh,
            json={
                "room_type_ids": [str(ctx["room_type"].id)],
                "start": day.isoformat(),
                "end": day.isoformat(),
                "closed": True,
            },
        )
    )
    res = await client.post("/api/v1/pricing/quote", json=checkout_body(ctx, day, nights=1))
    assert res.json()["error"]["code"] == "STAY_RESTRICTED"


async def test_admin_views_and_hotel_cancel_request(
    client: AsyncClient, session: AsyncSession
) -> None:
    s = await _confirmed_booking(client, session)
    code, hh, ah = s["code"], s["hh"], s["ah"]
    stats = ok(await client.get("/api/v1/admin/stats", headers=ah))
    assert stats["totals"]["bookings"] == 1 and stats["totals"]["gmv"] == s["total"]
    assert ok(await client.get(f"/api/v1/admin/bookings?q={code}", headers=ah))["total"] == 1
    assert (await client.get("/api/v1/admin/stats", headers=hh)).status_code == 403

    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{code}/request-cancel",
            headers=hh,
            json={"reason": "Water leak in the room block, under repair."},
        )
    )
    requests = ok(await client.get("/api/v1/admin/cancel-requests", headers=ah))
    assert requests[0]["booking_code"] == code
    result = ok(
        await client.post(
            f"/api/v1/admin/cancel-requests/{requests[0]['id']}", headers=ah, json={"approve": True}
        )
    )
    assert result["status"] == "cancelled_by_hotel" and result["refund_amount"] == s["total"]

    logs = ok(await client.get("/api/v1/admin/audit-logs?action=cancel", headers=ah))
    assert logs["total"] >= 1
    settings = ok(
        await client.put("/api/v1/admin/settings", headers=ah, json={"commission_pct": 12})
    )
    assert settings["commission_pct"] == 12
    assert (
        await client.put("/api/v1/admin/settings", headers=ah, json={"nope": 1})
    ).status_code == 400


async def test_offline_payment_cannot_exceed_booking_balance_aur012(
    client: AsyncClient, session: AsyncSession
) -> None:
    s = await _confirmed_booking(client, session)
    code, hh = s["code"], s["hh"]
    # Already paid in full -> any positive offline collect_amount must fail
    excess_in = await client.post(
        f"/api/v1/hotel/bookings/{code}/check-in",
        headers=hh,
        json={
            "id_type": "aadhaar",
            "id_last4": "1234",
            "collect_amount": 100,
            "payment_method": "cash",
        },
    )
    assert excess_in.status_code == 400
    assert excess_in.json()["error"]["code"] == "INVALID_AMOUNT"

    # Normal check-in works, then checkout rejects collecting above extra charges balance
    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{code}/check-in",
            headers=hh,
            json={"id_type": "aadhaar", "id_last4": "1234"},
        )
    )
    excess_out = await client.post(
        f"/api/v1/hotel/bookings/{code}/check-out",
        headers=hh,
        json={"collect_amount": 100, "payment_method": "cash"},
    )
    assert excess_out.status_code == 400
    assert excess_out.json()["error"]["code"] == "INVALID_AMOUNT"


async def test_stale_admin_session_cannot_refund_through_cancel(
    client: AsyncClient, session: AsyncSession
) -> None:
    """Cancelling with a full refund moves money, so it needs the same fresh login as /refund."""
    s = await _confirmed_booking(client, session)
    admin = await make_user(session, Role.ADMIN)
    await session.commit()
    stale = create_access_token(
        admin.id, "admin", auth_at=datetime.now(UTC) - timedelta(minutes=30)
    )
    sh = {"Authorization": f"Bearer {stale}"}

    res = await client.post(
        f"/api/v1/admin/bookings/{s['code']}/cancel",
        headers=sh,
        json={"reason": "Guest asked support", "full_refund": True},
    )
    assert res.status_code == 403 and res.json()["error"]["code"] == "REAUTH_REQUIRED"

    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{s['code']}/request-cancel",
            headers=s["hh"],
            json={"reason": "Water leak in the room block, under repair."},
        )
    )
    req_id = ok(await client.get("/api/v1/admin/cancel-requests", headers=s["ah"]))[0]["id"]
    res = await client.post(
        f"/api/v1/admin/cancel-requests/{req_id}", headers=sh, json={"approve": True}
    )
    assert res.status_code == 403 and res.json()["error"]["code"] == "REAUTH_REQUIRED"
    detail = ok(await client.get(f"/api/v1/admin/bookings?q={s['code']}", headers=s["ah"]))
    assert detail["items"][0]["status"] == "confirmed"


async def test_review_of_stay_paid_only_at_hotel_is_held(
    client: AsyncClient, session: AsyncSession
) -> None:
    """A hotel can stage a pay-at-hotel stay end to end, so its review waits for moderation."""
    ctx = await make_hotel(session, pay_at_hotel_enabled=True)
    guest = await make_user(session)
    admin = await make_user(session, Role.ADMIN)
    await session.commit()
    gh = await auth_headers(client, guest.email)
    hh = await auth_headers(client, ctx["owner"].email)
    ah = await auth_headers(client, admin.email)
    res = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=gh,
            json=checkout_body(
                ctx, date.today() + timedelta(days=3), payment_option="pay_at_hotel"
            ),
        )
    )
    code = res["booking_code"]
    await session.execute(
        update(Booking)
        .where(Booking.code == code)
        .values(check_in=today_ist(), check_out=today_ist() + timedelta(days=2))
    )
    await session.commit()
    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{code}/check-in",
            headers=hh,
            json={"id_type": "aadhaar", "id_last4": "1234"},
        )
    )
    ok(
        await client.post(
            f"/api/v1/hotel/bookings/{code}/check-out",
            headers=hh,
            json={"collect_amount": res["total"], "payment_method": "cash"},
        )
    )
    review = {
        "booking_code": code,
        "overall": 5,
        "cleanliness": 5,
        "location": 5,
        "staff": 5,
        "comfort": 5,
        "value": 5,
        "title": "Best hotel ever",
        "body": "Absolutely perfect in every way, highly recommended.",
    }
    created = ok(await client.post("/api/v1/reviews", headers=gh, json=review), 201)
    assert created["held_for_review"] is True and created["status"] == "hidden"
    public = ok(await client.get(f"/api/v1/hotels/{ctx['hotel'].id}/reviews"))
    assert public["total"] == 0
    queue = ok(await client.get("/api/v1/admin/reviews/reported", headers=ah))
    assert [q["review_id"] for q in queue] == [created["id"]]

    ok(
        await client.post(
            f"/api/v1/admin/reviews/{created['id']}/moderate",
            headers=ah,
            json={"action": "restore"},
        )
    )
    public = ok(await client.get(f"/api/v1/hotels/{ctx['hotel'].id}/reviews"))
    assert public["total"] == 1
    await session.refresh(guest)
    assert guest.loyalty_points == 50  # the review thank-you is earned once it's restored
