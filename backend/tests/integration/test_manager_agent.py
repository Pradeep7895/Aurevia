"""Integration tests for Hotel Manager AI assistant tools and tenant isolation."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import runtime
from app.agent.context import AgentContext
from app.agent.graph import build_graph
from app.agent.manager_tools import MANAGER_TOOLS
from app.models import Booking, BookingRoom, Review, User
from app.models.enums import BookingStatus, HousekeepingStatus, Role, RoomStatus, TravellerType
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers
from tests.integration.test_agent import ScriptedModel, call, collect

pytestmark = pytest.mark.integration


async def _seed_manager_hotel(
    session: AsyncSession,
    *,
    name: str,
    guest: User,
) -> dict[str, Any]:
    ctx_h = await make_hotel(session, name=name, floors=2, rooms_per_floor=3)
    hotel = ctx_h["hotel"]
    rt = ctx_h["room_type"]
    plan = ctx_h["plans"]["ep"]
    rooms = ctx_h["rooms"]
    today = (datetime.now(UTC) + timedelta(hours=5, minutes=30)).date()

    # Room 0: active & clean, occupied by checked-in guest
    rooms[0].housekeeping_status = HousekeepingStatus.CLEAN
    # Room 1: active & dirty (not clean yet)
    rooms[1].housekeeping_status = HousekeepingStatus.DIRTY
    # Room 2: under maintenance & out_of_order
    rooms[2].status = RoomStatus.MAINTENANCE
    rooms[2].housekeeping_status = HousekeepingStatus.OUT_OF_ORDER

    b_in_house = Booking(
        code=f"HMS-IN-{str(hotel.id)[:6].upper()}",
        guest_user_id=guest.id,
        hotel_id=hotel.id,
        check_in=today - timedelta(days=1),
        check_out=today + timedelta(days=2),
        nights=3,
        adults=2,
        rooms_count=1,
        status=BookingStatus.CHECKED_IN,
        subtotal=900000,
        tax=108000,
        total=1008000,
        amount_payable_now=1008000,
        amount_paid=500000,
        guest_details={
            "name": "Kabir Verma",
            "email": "kabir@example.com",
            "phone": "9876500001",
        },
        special_requests="Late checkout if available",
        confirmed_at=datetime.now(UTC) - timedelta(hours=4),
        checked_in_at=datetime.now(UTC) - timedelta(hours=2),
    )
    b_unassigned = Booking(
        code=f"HMS-ARR-{str(hotel.id)[:6].upper()}",
        guest_user_id=guest.id,
        hotel_id=hotel.id,
        check_in=today,
        check_out=today + timedelta(days=1),
        nights=1,
        adults=1,
        rooms_count=1,
        status=BookingStatus.CONFIRMED,
        subtotal=300000,
        tax=36000,
        total=336000,
        amount_payable_now=336000,
        amount_paid=336000,
        guest_details={
            "name": "Meera Nair",
            "email": "meera@example.com",
            "phone": "9876500002",
        },
        confirmed_at=datetime.now(UTC) - timedelta(hours=1),
    )
    session.add_all([b_in_house, b_unassigned])
    await session.flush()

    session.add_all(
        [
            BookingRoom(
                booking_id=b_in_house.id,
                room_type_id=rt.id,
                room_id=rooms[0].id,
                rate_plan_id=plan.id,
                floor_band="lower",
                adults=2,
                subtotal=900000,
                stay_range=Range(b_in_house.check_in, b_in_house.check_out),
                nightly_prices=[{"date": today.isoformat(), "price": 300000}],
                is_active=True,
            ),
            BookingRoom(
                booking_id=b_unassigned.id,
                room_type_id=rt.id,
                room_id=None,
                rate_plan_id=plan.id,
                floor_band="lower",
                adults=1,
                subtotal=300000,
                stay_range=Range(b_unassigned.check_in, b_unassigned.check_out),
                nightly_prices=[{"date": today.isoformat(), "price": 300000}],
                is_active=True,
            ),
        ]
    )
    session.add(
        Review(
            booking_id=b_in_house.id,
            hotel_id=hotel.id,
            user_id=guest.id,
            overall=5,
            cleanliness=5,
            location=5,
            staff=5,
            comfort=5,
            value=5,
            title="Spotless stay",
            body="Warm staff and quick check-in.",
            traveller_type=TravellerType.SOLO,
        )
    )
    hotel.rating_avg = 5.0
    hotel.rating_count = 1
    await session.flush()
    return {
        **ctx_h,
        "b_in_house": b_in_house,
        "b_unassigned": b_unassigned,
        "dirty_room": rooms[1],
        "maint_room": rooms[2],
        "occ_room": rooms[0],
    }


async def test_manager_tools_today_bookings_rooms_and_tenant_isolation(
    app: FastAPI, session: AsyncSession
) -> None:
    guest = await make_user(session)
    a = await _seed_manager_hotel(session, name="Hotel Alpha", guest=guest)
    b = await _seed_manager_hotel(session, name="Hotel Beta", guest=guest)
    await session.commit()

    manager_a = a["owner"]
    other_code = b["b_in_house"].code

    model = ScriptedModel(
        script=[
            call("get_today_operations", {}, 1),
            AIMessage(content="Today summary ready."),
            call("list_hotel_bookings", {"scope": "in_house"}, 2),
            AIMessage(content="Kabir is checked in."),
            call("get_hotel_booking_guest_detail", {"code_or_guest": a["b_in_house"].code}, 3),
            AIMessage(content="Guest details loaded."),
            call("list_hotel_rooms", {"operational_status": "maintenance"}, 4),
            AIMessage(content="One room under maintenance."),
            call("list_hotel_rooms", {"housekeeping_status": "dirty"}, 5),
            AIMessage(content="One dirty room."),
            call("get_hotel_earnings_summary", {"days": 7}, 6),
            AIMessage(content="Earnings ready."),
            call("get_hotel_recent_reviews", {"limit": 5}, 7),
            AIMessage(content="Reviews ready."),
            # Cross-hotel lookup must be blocked cleanly!
            call("get_hotel_booking_guest_detail", {"code_or_guest": other_code}, 8),
            AIMessage(content="Booking not found in your hotel."),
        ]
    )
    graph = build_graph(model, MANAGER_TOOLS, InMemorySaver())
    mgr_ctx = AgentContext(
        sessionmaker=app.state.sessionmaker,
        thread_id="t-mgr-1",
        user_id=manager_a.id,
        user_name=manager_a.full_name,
        user_role=Role.HOTEL,
        hotel_id=a["hotel"].id,
        hotel_name=a["hotel"].name,
        email_verified=True,
    )

    # 1. Today operations
    ev1 = await collect(runtime.stream_run(graph, mgr_ctx, runtime.new_message_input("Today")))
    c1 = next(d for e, d in ev1 if e == "ui" and d["card"] == "manager_today")["data"]
    assert c1["hotel_name"] == "Hotel Alpha"
    assert c1["stats"]["in_house"] == 1
    assert c1["stats"]["arrivals"] == 1
    assert c1["stats"]["dirty_rooms"] == 1
    assert c1["stats"]["maintenance_rooms"] == 1
    assert c1["stats"]["unassigned_arrivals"] == 1

    # 2. Checked-in bookings
    ev2 = await collect(runtime.stream_run(graph, mgr_ctx, runtime.new_message_input("Checked in")))
    c2 = next(d for e, d in ev2 if e == "ui" and d["card"] == "manager_bookings")["data"]
    assert len(c2["items"]) == 1
    assert c2["items"][0]["code"] == a["b_in_house"].code
    assert c2["items"][0]["assigned_rooms"] == [a["occ_room"].room_number]

    # 3. Guest detail
    ev3 = await collect(runtime.stream_run(graph, mgr_ctx, runtime.new_message_input("Guest")))
    c3 = next(d for e, d in ev3 if e == "ui" and d["card"] == "manager_booking_detail")["data"]
    assert c3["guest_name"] == "Kabir Verma"
    assert c3["guest_phone"] == "9876500001"
    assert c3["balance_due"] == 508000

    # 4. Maintenance rooms
    ev4 = await collect(
        runtime.stream_run(graph, mgr_ctx, runtime.new_message_input("Maintenance rooms"))
    )
    c4 = next(d for e, d in ev4 if e == "ui" and d["card"] == "manager_rooms")["data"]
    assert [r["room_number"] for r in c4["rooms"]] == [a["maint_room"].room_number]

    # 5. Dirty rooms
    ev5 = await collect(runtime.stream_run(graph, mgr_ctx, runtime.new_message_input("Dirty")))
    c5 = next(d for e, d in ev5 if e == "ui" and d["card"] == "manager_rooms")["data"]
    assert [r["room_number"] for r in c5["rooms"]] == [a["dirty_room"].room_number]

    # 6. Earnings
    ev6 = await collect(runtime.stream_run(graph, mgr_ctx, runtime.new_message_input("Earnings")))
    c6 = next(d for e, d in ev6 if e == "ui" and d["card"] == "manager_earnings")["data"]
    assert "totals" in c6

    # 7. Reviews
    ev7 = await collect(runtime.stream_run(graph, mgr_ctx, runtime.new_message_input("Reviews")))
    c7 = next(d for e, d in ev7 if e == "ui" and d["card"] == "manager_reviews")["data"]
    assert c7["items"][0]["title"] == "Spotless stay"

    # 8. Cross-hotel isolation: Manager A cannot fetch Hotel B booking
    ev8 = await collect(
        runtime.stream_run(graph, mgr_ctx, runtime.new_message_input(f"Check {other_code}"))
    )
    assert not [d for e, d in ev8 if e == "ui"]
    assert ("done", {}) in ev8
    state = await graph.aget_state({"configurable": {"thread_id": "t-mgr-1"}})
    tool_msgs = [
        str(m.content)
        for m in state.values["messages"]
        if getattr(m, "name", None) == "get_hotel_booking_guest_detail"
    ]
    assert any("No booking found" in txt for txt in tool_msgs)


async def test_manager_cannot_claim_anonymous_guest_chat_thread(
    client: AsyncClient, session: AsyncSession
) -> None:
    anon_res = await client.post("/api/v1/chat/threads")
    assert anon_res.status_code == 201
    anon_thread_id = anon_res.json()["id"]

    ctx_h = await make_hotel(session, name="Isolation Hotel")
    await session.commit()
    mgr_headers = await auth_headers(client, ctx_h["owner"].email)

    claim_attempt = await client.get(f"/api/v1/chat/threads/{anon_thread_id}", headers=mgr_headers)
    assert claim_attempt.status_code == 404

    own_thread = await client.post("/api/v1/chat/threads", headers=mgr_headers)
    assert own_thread.status_code == 201
    assert date.today() >= date(2025, 1, 1)
