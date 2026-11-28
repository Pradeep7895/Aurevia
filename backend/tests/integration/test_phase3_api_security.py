"""Phase 3 Backend API contract & Security test suite (RBAC, IDOR, SQLi, webhooks, headers)."""

import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import Role, UserStatus
from app.services import payments as payments_service
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers, ok
from tests.integration.test_booking_flow import _next_weekday, checkout_body

pytestmark = pytest.mark.integration


async def test_openapi_schema_and_security_headers(client: AsyncClient) -> None:
    docs = await client.get("/api/openapi.json")
    assert docs.status_code == 200
    spec = docs.json()
    assert spec["info"]["title"] == "AUREVIA API"
    assert "/api/v1/bookings/checkout" in spec["paths"]
    assert "/api/v1/admin/stats" in spec["paths"]

    health = await client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'none'" in health.headers["content-security-policy"]
    assert "x-request-id" in health.headers

    cors = await client.options(
        "/api/v1/hotels/featured",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert cors.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert cors.headers.get("access-control-allow-credentials") == "true"

    bad_cors = await client.options(
        "/api/v1/hotels/featured",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad_cors.headers


async def test_idor_across_guests_and_hotels(
    client: AsyncClient, session: AsyncSession
) -> None:
    ctx_a = await make_hotel(session)
    ctx_b = await make_hotel(session)
    guest_a = await make_user(session)
    guest_b = await make_user(session)
    await session.commit()

    ha = await auth_headers(client, guest_a.email)
    hb = await auth_headers(client, guest_b.email)
    ma = await auth_headers(client, ctx_a["owner"].email)
    mb = await auth_headers(client, ctx_b["owner"].email)

    res = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=ha,
            json=checkout_body(ctx_a, _next_weekday(12)),
        )
    )
    code = res["booking_code"]
    order_id = res["razorpay"]["order_id"]

    # Guest B cannot inspect, cancel, download docs, or pay for Guest A's booking
    assert (await client.get(f"/api/v1/bookings/{code}", headers=hb)).status_code == 404
    assert (
        await client.post(
            f"/api/v1/bookings/{code}/cancel", headers=hb, json={"reason": "hijack"}
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/payments/mock/complete", headers=hb, json={"order_id": order_id}
        )
    ).status_code == 403

    # Hotel B manager cannot inspect or cancel Hotel A's booking
    assert (await client.get(f"/api/v1/bookings/{code}", headers=mb)).status_code == 404
    assert (
        await client.get(f"/api/v1/hotel/bookings/{code}", headers=mb)
    ).status_code == 404
    # Hotel A manager can inspect its own booking
    assert (await client.get(f"/api/v1/hotel/bookings/{code}", headers=ma)).status_code == 200

    # Guest B cannot read or post into Guest A's chat thread
    thread = ok(await client.post("/api/v1/chat/threads", headers=ha), 201)
    assert (await client.get(f"/api/v1/chat/threads/{thread['id']}", headers=hb)).status_code == 404


async def test_suspended_user_and_privilege_escalation(
    client: AsyncClient, session: AsyncSession
) -> None:
    guest = await make_user(session)
    admin = await make_user(session, Role.ADMIN)
    await session.commit()

    gh = await auth_headers(client, guest.email)
    ah = await auth_headers(client, admin.email)

    # Guest cannot elevate role via PATCH /me or access admin endpoints
    await client.patch("/api/v1/me", headers=gh, json={"role": "admin", "status": "active"})
    me = ok(await client.get("/api/v1/me", headers=gh))
    assert me["role"] == "guest"
    assert "password_hash" not in me

    assert (await client.get("/api/v1/admin/users", headers=gh)).status_code == 403
    assert (await client.get("/api/v1/hotel/profile", headers=gh)).status_code == 403

    # Suspending user immediately invalidates existing access JWT
    guest.status = UserStatus.SUSPENDED
    await session.commit()
    assert (await client.get("/api/v1/me", headers=gh)).status_code == 401

    # Admin settings rejects bool masquerading as int and rejects invalid types
    bad_bool = await client.put("/api/v1/admin/settings", headers=ah, json={"hold_minutes": True})
    assert bad_bool.status_code == 400
    assert bad_bool.json()["error"]["code"] == "INVALID_SETTING"

    # Admin users response never exposes password_hash
    users = ok(await client.get("/api/v1/admin/users", headers=ah))
    assert users["total"] >= 2
    for row in users["items"]:
        assert "password_hash" not in row


async def test_razorpay_webhook_security_and_idempotency(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    await session.commit()
    gh = await auth_headers(client, guest.email)

    checkout = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=gh,
            json=checkout_body(ctx, _next_weekday(18)),
        )
    )
    order_id = checkout["razorpay"]["order_id"]

    # Configure a test webhook secret
    monkeypatch.setattr(payments_service.get_settings(), "razorpay_webhook_secret", "whsec_phase3")

    payload = json.dumps(
        {
            "event": "payment.captured",
            "created_at": 1700000000,
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_wh_123",
                        "order_id": order_id,
                        "amount": checkout["razorpay"]["amount"],
                        "currency": "INR",
                        "status": "captured",
                        "method": "upi",
                    }
                }
            },
        }
    ).encode()
    bad_res = await client.post(
        "/api/v1/webhooks/razorpay",
        content=payload,
        headers={"X-Razorpay-Signature": "deadbeef"},
    )
    assert bad_res.status_code == 400
    assert bad_res.json()["error"]["code"] == "INVALID_SIGNATURE"

    # Valid signature with malformed JSON returns 400 INVALID_PAYLOAD, not 500
    bad_json = b"{not-json"
    bad_json_sig = hmac.new(b"whsec_phase3", bad_json, hashlib.sha256).hexdigest()
    bad_payload = await client.post(
        "/api/v1/webhooks/razorpay",
        content=bad_json,
        headers={"X-Razorpay-Signature": bad_json_sig},
    )
    assert bad_payload.status_code == 400
    assert bad_payload.json()["error"]["code"] == "INVALID_PAYLOAD"

    # Valid signature confirms booking & duplicate event is idempotent
    good_sig = hmac.new(b"whsec_phase3", payload, hashlib.sha256).hexdigest()
    first = ok(
        await client.post(
            "/api/v1/webhooks/razorpay",
            content=payload,
            headers={"X-Razorpay-Signature": good_sig, "X-Razorpay-Event-Id": "evt_1"},
        )
    )
    assert first["status"] == "ok"

    dup = ok(
        await client.post(
            "/api/v1/webhooks/razorpay",
            content=payload,
            headers={"X-Razorpay-Signature": good_sig, "X-Razorpay-Event-Id": "evt_1"},
        )
    )
    assert dup["status"] == "duplicate"

    detail = ok(await client.get(f"/api/v1/bookings/{checkout['booking_code']}", headers=gh))
    assert detail["status"] == "confirmed"


async def test_sql_injection_and_malformed_query_probes(client: AsyncClient) -> None:
    sqli = "' OR 1=1; DROP TABLE hotels; --"
    res = await client.get("/api/v1/hotels/search", params={"q": sqli})
    assert res.status_code == 200
    assert res.json()["items"] == []

    # Invalid filter enums return clean 400/422 without stack traces
    bad_sort = await client.get("/api/v1/hotels/search", params={"sort": "invalid;SELECT 1"})
    assert bad_sort.status_code == 422

    bad_stars = await client.get("/api/v1/hotels/search", params={"stars": "five"})
    assert bad_stars.status_code == 400
    assert bad_stars.json()["error"]["code"] == "INVALID_FILTER"

    bad_uuid = await client.get("/api/v1/hotels/00000000-0000-0000-0000-000000000000/reviews")
    assert bad_uuid.status_code == 200
    assert bad_uuid.json()["total"] == 0
    _ = timedelta(days=1)


async def test_payment_verify_and_webhook_integrity_aur001(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    await session.commit()
    gh = await auth_headers(client, guest.email)

    checkout = ok(
        await client.post(
            "/api/v1/bookings/checkout",
            headers=gh,
            json=checkout_body(ctx, _next_weekday(20)),
        )
    )
    order_id = checkout["razorpay"]["order_id"]
    expected_amount = checkout["razorpay"]["amount"]
    code = checkout["booking_code"]
    payment_id = "pay_integrity_001"
    sig = payments_service.sign(order_id, payment_id)

    verify_body = {
        "razorpay_order_id": order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": sig,
    }

    # 1. Underpaid / mismatched currency / wrong order_id must fail with 409 PAYMENT_MISMATCH
    tampered_cases: list[dict[str, object]] = [
        {
            "id": payment_id,
            "order_id": order_id,
            "amount": expected_amount - 1,
            "currency": "INR",
            "status": "captured",
        },
        {
            "id": payment_id,
            "order_id": order_id,
            "amount": expected_amount,
            "currency": "USD",
            "status": "captured",
        },
        {
            "id": payment_id,
            "order_id": "order_other",
            "amount": expected_amount,
            "currency": "INR",
            "status": "captured",
        },
    ]
    for tampered in tampered_cases:

        async def _bad_fetch(
            _pid: str,
            _payment: object = None,
            _t: dict[str, object] = tampered,
        ) -> dict[str, object]:
            return dict(_t)

        monkeypatch.setattr(payments_service, "fetch_payment", _bad_fetch)
        res = await client.post("/api/v1/payments/verify", headers=gh, json=verify_body)
        assert res.status_code == 409
        assert res.json()["error"]["code"] == "PAYMENT_MISMATCH"

    # 2. Webhook underpayment must also be rejected without confirming the booking
    monkeypatch.setattr(payments_service.get_settings(), "razorpay_webhook_secret", "whsec_aur001")
    bad_wh = json.dumps(
        {
            "event": "payment.captured",
            "created_at": 1700000100,
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_wh_short",
                        "order_id": order_id,
                        "amount": expected_amount - 100,
                        "currency": "INR",
                        "status": "captured",
                        "method": "upi",
                    }
                }
            },
        }
    ).encode()
    bad_wh_sig = hmac.new(b"whsec_aur001", bad_wh, hashlib.sha256).hexdigest()
    wh_res = await client.post(
        "/api/v1/webhooks/razorpay",
        content=bad_wh,
        headers={"X-Razorpay-Signature": bad_wh_sig, "X-Razorpay-Event-Id": "evt_short_1"},
    )
    assert wh_res.status_code == 409
    assert wh_res.json()["error"]["code"] == "PAYMENT_MISMATCH"
    pending_detail = ok(await client.get(f"/api/v1/bookings/{code}", headers=gh))
    assert pending_detail["status"] == "pending_payment"

    # 3. "authorized" triggers explicit capture; stays 409 unless captured, then confirms
    async def _auth_fetch(_pid: str, _payment: object = None) -> dict[str, object]:
        return {
            "id": payment_id,
            "order_id": order_id,
            "amount": expected_amount,
            "currency": "INR",
            "status": "authorized",
            "method": "card",
        }

    capture_calls = 0

    async def _uncaptured(_payment: object, _pid: str) -> dict[str, object]:
        nonlocal capture_calls
        capture_calls += 1
        return {
            "id": payment_id,
            "order_id": order_id,
            "amount": expected_amount,
            "currency": "INR",
            "status": "authorized",
            "method": "card",
        }

    monkeypatch.setattr(payments_service, "fetch_payment", _auth_fetch)
    monkeypatch.setattr(payments_service, "capture_payment", _uncaptured)
    still_auth = await client.post("/api/v1/payments/verify", headers=gh, json=verify_body)
    assert still_auth.status_code == 409
    assert still_auth.json()["error"]["code"] == "PAYMENT_NOT_CAPTURED"
    assert capture_calls == 1
    still_pending = ok(await client.get(f"/api/v1/bookings/{code}", headers=gh))
    assert still_pending["status"] == "pending_payment"

    async def _captured_ok(_payment: object, _pid: str) -> dict[str, object]:
        nonlocal capture_calls
        capture_calls += 1
        return {
            "id": payment_id,
            "order_id": order_id,
            "amount": expected_amount,
            "currency": "INR",
            "status": "captured",
            "method": "card",
        }

    monkeypatch.setattr(payments_service, "capture_payment", _captured_ok)
    confirmed = ok(await client.post("/api/v1/payments/verify", headers=gh, json=verify_body))
    assert capture_calls == 2
    assert confirmed["status"] == "confirmed"
    assert ok(await client.get(f"/api/v1/bookings/{code}", headers=gh))["status"] == "confirmed"


async def test_chat_thread_creation_rate_limit_aur008(client: AsyncClient) -> None:
    statuses = [(await client.post("/api/v1/chat/threads")).status_code for _ in range(21)]
    assert statuses[:20] == [201] * 20
    assert statuses[20] == 429
