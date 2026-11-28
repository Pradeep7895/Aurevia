import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.models.enums import Role
from tests.factories import make_policies, make_user
from tests.integration.helpers import PDF, PNG, auth_headers, ok

pytestmark = pytest.mark.integration


async def test_full_onboarding_and_approval(client: AsyncClient, session: AsyncSession) -> None:
    policies = await make_policies(session)
    await make_user(session, Role.ADMIN, email="admin@example.com")
    await session.commit()

    ok(
        await client.post(
            "/api/v1/auth/register/hotel",
            json={
                "full_name": "Owner",
                "email": "owner@example.com",
                "phone": "9876543210",
                "password": "Passw0rd!",
                "hotel_name": "Hotel Sunrise",
                "city": "Jaipur",
            },
        ),
        201,
    )
    owner = await session.scalar(select(User).where(User.email == "owner@example.com"))
    assert owner is not None
    owner.email_verified = True
    await session.commit()
    h = await auth_headers(client, "owner@example.com", "Passw0rd!")

    status = ok(await client.get("/api/v1/hotel/onboarding", headers=h))
    assert status["status"] == "draft" and not status["can_submit"]

    # submitting early is refused and lists what's missing
    res = await client.post("/api/v1/hotel/submit-for-approval", headers=h)
    assert res.status_code == 400
    assert "photos" in res.json()["error"]["details"]["missing"]

    ok(
        await client.put(
            "/api/v1/hotel/profile",
            headers=h,
            json={
                "name": "Hotel Sunrise",
                "description": "A friendly 3-star hotel near Hawa Mahal with rooftop dining.",
                "star_category": 3,
                "property_type": "hotel",
                "address_line": "12 MI Road",
                "city": "Jaipur",
                "state": "Rajasthan",
                "couple_friendly": True,
            },
        )
    )
    loc = ok(
        await client.put("/api/v1/hotel/location", headers=h, json={"lat": 26.92, "lng": 75.82})
    )
    assert round(loc["lat"], 2) == 26.92

    photo_urls = []
    for i in range(3):
        photo = ok(
            await client.post(
                "/api/v1/hotel/photos",
                headers=h,
                files={"file": (f"p{i}.png", PNG, "image/png")},
                data={"caption": f"Photo {i}"},
            ),
            201,
        )
        photo_urls.append(photo["url"])
    # public photos are readable without credentials
    async with httpx.AsyncClient() as anon:
        assert (await anon.get(photo_urls[0])).status_code == 200

    # a text file pretending to be a PNG is refused
    res = await client.post(
        "/api/v1/hotel/photos", headers=h, files={"file": ("x.png", b"hello", "image/png")}
    )
    assert res.status_code == 415

    ok(
        await client.put(
            "/api/v1/hotel/floor-bands",
            headers=h,
            json={
                "bands": [
                    {"code": "lower", "label": "Lower", "min_floor": 1, "max_floor": 3},
                    {
                        "code": "upper",
                        "label": "Upper",
                        "min_floor": 4,
                        "max_floor": 9,
                        "multiplier_pct": 115,
                    },
                ]
            },
        )
    )
    rt = ok(
        await client.post(
            "/api/v1/hotel/room-types",
            headers=h,
            json={
                "name": "Deluxe",
                "category": "deluxe",
                "bed_type": "king",
                "max_adults": 2,
                "max_children": 1,
                "max_occupancy": 3,
                "extra_beds_allowed": 1,
                "base_price": 350000,
            },
        ),
        201,
    )
    ok(
        await client.post(
            f"/api/v1/hotel/room-types/{rt['id']}/rate-plans",
            headers=h,
            json={
                "name": "Room only",
                "meal_plan": "EP",
                "cancellation_policy_id": str(policies["flexible"].id),
            },
        ),
        201,
    )
    rooms = ok(
        await client.post(
            "/api/v1/hotel/rooms/bulk",
            headers=h,
            json={
                "room_type_id": rt["id"],
                "floor_from": 1,
                "floor_to": 5,
                "number_from": 1,
                "number_to": 4,
            },
        ),
        201,
    )
    assert len(rooms) == 20 and rooms[0]["room_number"] == "101"
    ok(
        await client.post(
            "/api/v1/hotel/documents",
            headers=h,
            files={"file": ("gst.pdf", PDF, "application/pdf")},
            data={"doc_type": "gst"},
        ),
        201,
    )

    status = ok(await client.get("/api/v1/hotel/onboarding", headers=h))
    assert status["can_submit"], status
    status = ok(await client.post("/api/v1/hotel/submit-for-approval", headers=h))
    assert status["status"] == "pending"

    # guests can't use admin endpoints; admins see the pending hotel and approve it
    admin_h = await auth_headers(client, "admin@example.com")
    assert (await client.get("/api/v1/admin/hotels", headers=h)).status_code == 403
    pending = ok(await client.get("/api/v1/admin/hotels?status=pending", headers=admin_h))
    assert pending["total"] == 1
    hotel_id = pending["items"][0]["id"]
    detail = ok(await client.get(f"/api/v1/admin/hotels/{hotel_id}", headers=admin_h))
    assert detail["documents"][0]["url"].startswith("http")
    ok(await client.post(f"/api/v1/admin/hotels/{hotel_id}/approve", headers=admin_h))
    me = ok(await client.get("/api/v1/me", headers=h))
    assert me["hotel"]["status"] == "approved"


async def test_hotel_cannot_touch_other_hotels_rooms(
    client: AsyncClient, session: AsyncSession
) -> None:
    from tests.factories import make_hotel

    a = await make_hotel(session)
    b = await make_hotel(session)
    await session.commit()
    h = await auth_headers(client, a["owner"].email)
    other_room = b["rooms"][0].id
    res = await client.patch(
        f"/api/v1/hotel/rooms/{other_room}", headers=h, json={"status": "blocked"}
    )
    assert res.status_code == 404
