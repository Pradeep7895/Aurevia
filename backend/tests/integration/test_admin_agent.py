"""Integration tests for exclusive Super Admin AI assistant tools and authorization."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import runtime
from app.agent.admin_tools import ADMIN_TOOLS
from app.agent.context import AgentContext
from app.agent.graph import build_graph
from app.core.config import get_settings
from app.core.security import create_access_token
from app.models import (
    AuditLog,
    Booking,
    BookingRoom,
    HotelCancelRequest,
    LedgerEntry,
    Payment,
    Refund,
    Review,
    ReviewReport,
)
from app.models.enums import (
    BookingStatus,
    HotelStatus,
    PaymentPurpose,
    PaymentStatus,
    RefundStatus,
    RequestStatus,
    Role,
    TravellerType,
)
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers
from tests.integration.test_agent import ScriptedModel, call, collect

pytestmark = pytest.mark.integration

SUPER_EMAIL = "super.admin.chat@test.example"
SUPER_SUB = "google-sub-super-admin-chat-1"


async def _seed_platform_data(session: AsyncSession) -> dict[str, Any]:
    super_admin = await make_user(
        session,
        Role.ADMIN,
        email=SUPER_EMAIL,
        full_name="Pradeep Super Admin",
        google_sub=SUPER_SUB,
        auth_provider="google",
        is_super_admin=True,
    )
    rogue_admin = await make_user(
        session,
        Role.ADMIN,
        email="rogue.admin@test.example",
        full_name="Legacy Admin",
        is_super_admin=False,
    )
    guest = await make_user(
        session,
        Role.GUEST,
        email="vip.guest@test.example",
        full_name="Rohan Kapoor",
        phone="9876501122",
    )

    approved_ctx = await make_hotel(
        session, name="Aurevia Grand Udaipur", floors=2, rooms_per_floor=2
    )
    pending_ctx = await make_hotel(
        session, name="Aurevia Hills Shimla", floors=2, rooms_per_floor=2
    )
    pending_ctx["hotel"].status = HotelStatus.PENDING

    today = (datetime.now(UTC) + timedelta(hours=5, minutes=30)).date()
    booking = Booking(
        code="HMS-ADM-001",
        guest_user_id=guest.id,
        hotel_id=approved_ctx["hotel"].id,
        check_in=today,
        check_out=today + timedelta(days=2),
        nights=2,
        adults=2,
        rooms_count=1,
        status=BookingStatus.CONFIRMED,
        subtotal=100000,
        tax=12000,
        total=112000,
        amount_payable_now=112000,
        amount_paid=112000,
        guest_details={
            "name": "Rohan Kapoor",
            "email": "vip.guest@test.example",
            "phone": "9876501122",
        },
        confirmed_at=datetime.now(UTC) - timedelta(hours=2),
    )
    session.add(booking)
    await session.flush()

    session.add(
        BookingRoom(
            booking_id=booking.id,
            room_type_id=approved_ctx["room_type"].id,
            room_id=approved_ctx["rooms"][0].id,
            rate_plan_id=approved_ctx["plans"]["ep"].id,
            floor_band="lower",
            adults=2,
            subtotal=100000,
            stay_range=Range(booking.check_in, booking.check_out),
            nightly_prices=[{"date": today.isoformat(), "price": 50000}],
            is_active=True,
        )
    )

    session.add(
        HotelCancelRequest(
            booking_id=booking.id,
            hotel_id=approved_ctx["hotel"].id,
            reason="Room undergoing emergency plumbing repair",
            status=RequestStatus.PENDING,
        )
    )

    review = Review(
        booking_id=booking.id,
        hotel_id=approved_ctx["hotel"].id,
        user_id=guest.id,
        overall=4,
        cleanliness=4,
        location=5,
        staff=4,
        comfort=4,
        value=4,
        title="Lake view suite",
        body="Lovely hospitality overall.",
        traveller_type=TravellerType.COUPLE,
    )
    session.add(review)
    await session.flush()

    session.add(
        ReviewReport(
            review_id=review.id,
            user_id=approved_ctx["owner"].id,
            reason="Contains competitor promo text",
            status=RequestStatus.PENDING,
        )
    )

    captured_payment = Payment(
        booking_id=booking.id,
        purpose=PaymentPurpose.BOOKING,
        razorpay_order_id="order_adm_cap_1",
        razorpay_payment_id="pay_adm_cap_1",
        amount=112000,
        method="upi",
        status=PaymentStatus.CAPTURED,
    )
    failed_payment = Payment(
        booking_id=booking.id,
        purpose=PaymentPurpose.BOOKING,
        razorpay_order_id="order_adm_fail_1",
        amount=112000,
        method="card",
        status=PaymentStatus.FAILED,
        error="Card issuer declined transaction",
    )
    session.add_all([captured_payment, failed_payment])
    await session.flush()

    session.add(
        Refund(
            payment_id=captured_payment.id,
            booking_id=booking.id,
            razorpay_refund_id="rfnd_adm_1",
            amount=20000,
            reason="Goodwill adjustment",
            status=RefundStatus.PROCESSED,
            initiated_by=super_admin.id,
        )
    )
    session.add(
        LedgerEntry(
            booking_id=booking.id,
            hotel_id=approved_ctx["hotel"].id,
            kind="booking",
            gross=112000,
            commission=12000,
            tax=12000,
            net_to_hotel=88000,
        )
    )
    session.add(
        AuditLog(
            actor_user_id=rogue_admin.id,
            action="auth.super_admin_denied",
            entity="user",
            entity_id=str(rogue_admin.id),
            outcome="denied",
            request_id="req-audit-test-1",
            ip="203.0.113.10",
        )
    )
    await session.flush()

    return {
        "super_admin": super_admin,
        "rogue_admin": rogue_admin,
        "guest": guest,
        "approved_hotel": approved_ctx["hotel"],
        "pending_hotel": pending_ctx["hotel"],
        "hotel_owner": approved_ctx["owner"],
        "booking": booking,
    }


async def test_admin_tools_end_to_end_and_sensitive_field_exclusion(
    app: FastAPI, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "aurevia_super_admin_email", SUPER_EMAIL)
    monkeypatch.setattr(settings, "aurevia_super_admin_google_sub", SUPER_SUB)
    saver = InMemorySaver()

    async def _mem_checkpointer() -> InMemorySaver:
        return saver

    monkeypatch.setattr(runtime, "get_checkpointer", _mem_checkpointer)
    monkeypatch.setattr(runtime, "_graphs", {})

    data = await _seed_platform_data(session)
    await session.commit()

    super_admin = data["super_admin"]
    model = ScriptedModel(
        script=[
            call("get_platform_overview", {"days": 30}, 1),
            AIMessage(content="Platform KPIs loaded."),
            call("get_admin_action_queues", {}, 2),
            AIMessage(content="Action queues summarized."),
            call("list_platform_hotels", {"status": "pending"}, 3),
            AIMessage(content="Pending hotels listed."),
            call("list_platform_bookings", {"query": "HMS-ADM-001"}, 4),
            AIMessage(content="Booking found."),
            call("list_platform_users", {"query": "vip.guest"}, 5),
            AIMessage(content="User found."),
            call("get_platform_payments_summary", {"status": "failed"}, 6),
            AIMessage(content="Failed payments inspected."),
            call("search_security_audit_logs", {"outcome": "denied"}, 7),
            AIMessage(content="Security denials reviewed."),
            call("get_platform_payouts_summary", {"days": 30}, 8),
            AIMessage(content="Payout breakdown ready."),
        ]
    )
    graph = build_graph(model, ADMIN_TOOLS, InMemorySaver())
    ctx = AgentContext(
        sessionmaker=app.state.sessionmaker,
        thread_id="t-adm-1",
        user_id=super_admin.id,
        user_name=super_admin.full_name,
        user_role=Role.ADMIN,
        email_verified=True,
    )

    ev1 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Overview")))
    c1 = next(d for e, d in ev1 if e == "ui" and d["card"] == "admin_overview")["data"]
    assert c1["totals"]["bookings"] >= 1
    assert c1["totals"]["pending_hotels"] >= 1

    ev2 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Queues")))
    c2 = next(d for e, d in ev2 if e == "ui" and d["card"] == "admin_queues")["data"]
    assert any(h["name"] == "Aurevia Hills Shimla" for h in c2["pending_hotels"])
    assert any(r["booking_code"] == "HMS-ADM-001" for r in c2["cancel_requests"])
    assert any(rep["hotel"] == "Aurevia Grand Udaipur" for rep in c2["reported_reviews"])

    ev3 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Pending hotels")))
    c3 = next(d for e, d in ev3 if e == "ui" and d["card"] == "admin_hotels")["data"]
    assert [h["name"] for h in c3["items"]] == ["Aurevia Hills Shimla"]

    ev4 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Bookings")))
    c4 = next(d for e, d in ev4 if e == "ui" and d["card"] == "admin_bookings")["data"]
    assert c4["items"][0]["code"] == "HMS-ADM-001"
    assert c4["items"][0]["guest_name"] == "Rohan Kapoor"

    ev5 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Users")))
    c5 = next(d for e, d in ev5 if e == "ui" and d["card"] == "admin_users")["data"]
    assert len(c5["items"]) == 1
    user_item = c5["items"][0]
    assert user_item["email"] == "vip.guest@test.example"
    assert "password_hash" not in user_item
    assert "google_sub" not in user_item
    assert user_item["google_linked"] is False

    ev6 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Payments")))
    c6 = next(d for e, d in ev6 if e == "ui" and d["card"] == "admin_payments")["data"]
    assert len(c6["payments"]) == 1
    assert c6["payments"][0]["status"] == "failed"
    assert c6["payments"][0]["error"] == "Card issuer declined transaction"
    assert any(r["booking_code"] == "HMS-ADM-001" for r in c6["refunds"])

    ev7 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Audit logs")))
    c7 = next(d for e, d in ev7 if e == "ui" and d["card"] == "admin_audit_logs")["data"]
    assert any(a["action"] == "auth.super_admin_denied" for a in c7["items"])

    ev8 = await collect(runtime.stream_run(graph, ctx, runtime.new_message_input("Payouts")))
    c8 = next(d for e, d in ev8 if e == "ui" and d["card"] == "admin_payouts")["data"]
    assert c8["total_gross"] >= 112000
    assert c8["total_commission"] >= 12000
    assert any(item["hotel"] == "Aurevia Grand Udaipur" for item in c8["items"])


async def test_admin_chat_endpoints_enforce_exclusive_super_admin_and_audit_denial(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "aurevia_super_admin_email", SUPER_EMAIL)
    monkeypatch.setattr(settings, "aurevia_super_admin_google_sub", SUPER_SUB)
    saver = InMemorySaver()

    async def _mem_checkpointer() -> InMemorySaver:
        return saver

    monkeypatch.setattr(runtime, "get_checkpointer", _mem_checkpointer)
    monkeypatch.setattr(runtime, "_graphs", {})

    data = await _seed_platform_data(session)
    await session.commit()

    super_token = create_access_token(
        data["super_admin"].id,
        Role.ADMIN.value,
        auth_at=datetime.now(UTC),
        amr="google",
    )
    super_headers = {"Authorization": f"Bearer {super_token}"}
    rogue_token = create_access_token(
        data["rogue_admin"].id,
        Role.ADMIN.value,
        auth_at=datetime.now(UTC),
        amr="local",
    )
    rogue_headers = {"Authorization": f"Bearer {rogue_token}"}
    guest_headers = await auth_headers(client, "vip.guest@test.example")
    hotel_headers = await auth_headers(client, data["hotel_owner"].email)

    # Configured Super Admin can create and read their own thread
    adm_thread_res = await client.post("/api/v1/chat/threads", headers=super_headers)
    assert adm_thread_res.status_code == 201
    adm_thread_id = adm_thread_res.json()["id"]

    own_get = await client.get(f"/api/v1/chat/threads/{adm_thread_id}", headers=super_headers)
    assert own_get.status_code == 200

    # Guest & Hotel Manager cannot access the Super Admin thread
    assert (
        await client.get(f"/api/v1/chat/threads/{adm_thread_id}", headers=guest_headers)
    ).status_code == 404
    assert (
        await client.get(f"/api/v1/chat/threads/{adm_thread_id}", headers=hotel_headers)
    ).status_code == 404

    # Super Admin cannot claim anonymous guest threads either
    anon_res = await client.post("/api/v1/chat/threads")
    assert anon_res.status_code == 201
    anon_id = anon_res.json()["id"]
    assert (
        await client.get(f"/api/v1/chat/threads/{anon_id}", headers=super_headers)
    ).status_code == 404

    # Rogue / unprivileged Role.ADMIN is blocked with 403 and emits audit record
    rogue_list = await client.get("/api/v1/chat/threads", headers=rogue_headers)
    assert rogue_list.status_code == 403

    rogue_res = await client.post("/api/v1/chat/threads", headers=rogue_headers)
    assert rogue_res.status_code == 403

    rogue_msg_res = await client.post(
        f"/api/v1/chat/threads/{adm_thread_id}/messages",
        json={"content": "Show me all users"},
        headers=rogue_headers,
    )
    assert rogue_msg_res.status_code == 403

    denied_logs = (
        await session.scalars(
            select(AuditLog).where(
                AuditLog.action == "auth.super_admin_chat_denied",
                AuditLog.actor_user_id == data["rogue_admin"].id,
            )
        )
    ).all()
    assert len(denied_logs) >= 3
    assert all(log.outcome == "denied" for log in denied_logs)
