import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.notifications import notify
from tests.factories import make_hotel, make_user
from tests.integration.helpers import auth_headers, ok

pytestmark = pytest.mark.integration


async def test_wishlist_and_notifications(client: AsyncClient, session: AsyncSession) -> None:
    ctx = await make_hotel(session)
    guest = await make_user(session)
    notify(session, guest.id, "test", "Hello", "World", {"code": "HMS-ABCDEF"})
    await session.commit()
    h = await auth_headers(client, guest.email)

    hid = ctx["hotel"].id
    ok(await client.post(f"/api/v1/wishlist/{hid}", headers=h), 201)
    ok(await client.post(f"/api/v1/wishlist/{hid}", headers=h), 201)  # idempotent
    items = ok(await client.get("/api/v1/wishlist", headers=h))
    assert [i["hotel_id"] for i in items] == [str(hid)]
    ok(await client.delete(f"/api/v1/wishlist/{hid}", headers=h))
    assert ok(await client.get("/api/v1/wishlist", headers=h)) == []

    notes = ok(await client.get("/api/v1/notifications", headers=h))
    assert notes["unread"] == 1 and notes["items"][0]["title"] == "Hello"
    ok(await client.post("/api/v1/notifications/read-all", headers=h))
    assert ok(await client.get("/api/v1/notifications", headers=h))["unread"] == 0

    # hotel accounts can't use the guest wishlist
    hh = await auth_headers(client, ctx["owner"].email)
    assert (await client.get("/api/v1/wishlist", headers=hh)).status_code == 403
