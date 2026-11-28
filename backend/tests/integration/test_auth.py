from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_purpose_token, hash_token
from app.models import Hotel, RefreshToken, User
from app.models.enums import HotelStatus, Role
from tests.factories import PASSWORD, make_user

pytestmark = pytest.mark.integration


async def _login(client: AsyncClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    data: dict[str, Any] = res.json()
    return data


async def test_guest_register_verify_login_refresh_logout(
    client: AsyncClient, session: AsyncSession
) -> None:
    res = await client.post(
        "/api/v1/auth/register/guest",
        json={"full_name": "Riya", "email": "Riya@Example.com", "password": "Passw0rd!"},
    )
    assert res.status_code == 201, res.text

    # unverified users can't sign in yet
    res = await client.post(
        "/api/v1/auth/login", json={"email": "riya@example.com", "password": "Passw0rd!"}
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"

    user = await session.scalar(select(User).where(User.email == "riya@example.com"))
    assert user is not None and user.role == Role.GUEST
    token = create_purpose_token(user.id, "verify_email", 10)
    assert (
        await client.post("/api/v1/auth/verify-email", json={"token": token})
    ).status_code == 200

    body = await _login(client, "riya@example.com", "Passw0rd!")
    assert body["user"]["role"] == "guest"
    assert "hms_refresh" in client.cookies
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me = await client.get("/api/v1/me", headers=headers)
    assert me.status_code == 200 and me.json()["email"] == "riya@example.com"

    async def refresh_with(value: str) -> int:
        client.cookies.clear()
        res = await client.post("/api/v1/auth/refresh", headers={"Cookie": f"hms_refresh={value}"})
        return res.status_code

    old_cookie = client.cookies["hms_refresh"]
    res = await client.post("/api/v1/auth/refresh")
    assert res.status_code == 200, res.text
    rotated = client.cookies["hms_refresh"]
    assert rotated != old_cookie

    # right after rotation the old token still works once (lost-response grace window)...
    assert await refresh_with(old_cookie) == 200
    # ...but re-use after the grace window is treated as theft and revokes every session
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(old_cookie))
        .values(revoked_at=datetime.now(UTC) - timedelta(minutes=5))
    )
    await session.commit()
    assert await refresh_with(old_cookie) == 401
    assert await refresh_with(rotated) == 401  # every session of the user was revoked

    res = await client.post("/api/v1/auth/logout")
    assert res.status_code == 200


async def test_hotel_registration_creates_draft_hotel(
    client: AsyncClient, session: AsyncSession
) -> None:
    res = await client.post(
        "/api/v1/auth/register/hotel",
        json={
            "full_name": "Owner",
            "email": "owner@sunrise.in",
            "phone": "9876543210",
            "password": "Passw0rd!",
            "hotel_name": "Hotel Sunrise",
            "city": "Jaipur",
            "gstin": "08abcde1234f1z5",
        },
    )
    assert res.status_code == 201, res.text
    hotel = await session.scalar(select(Hotel).where(Hotel.name == "Hotel Sunrise"))
    assert hotel is not None
    assert hotel.status == HotelStatus.DRAFT
    assert hotel.gstin == "08ABCDE1234F1Z5"
    assert hotel.slug == "hotel-sunrise-jaipur"


async def test_duplicate_email_and_weak_password(
    client: AsyncClient, session: AsyncSession
) -> None:
    await make_user(session, email="taken@example.com")
    await session.commit()
    res = await client.post(
        "/api/v1/auth/register/guest",
        json={"full_name": "X Y", "email": "taken@example.com", "password": "Passw0rd!"},
    )
    assert res.status_code == 409
    res = await client.post(
        "/api/v1/auth/register/guest",
        json={"full_name": "X Y", "email": "new@example.com", "password": "short"},
    )
    assert res.status_code == 422


async def test_role_checks(client: AsyncClient, session: AsyncSession) -> None:
    await make_user(session, Role.GUEST, email="g@example.com")
    await session.commit()
    body = await _login(client, "g@example.com")
    assert body["user"]["hotel"] is None
    # no token -> 401
    assert (await client.get("/api/v1/me")).status_code == 401
    # garbage token -> 401
    res = await client.get("/api/v1/me", headers={"Authorization": "Bearer nope"})
    assert res.status_code == 401


async def test_login_rate_limit(client: AsyncClient, session: AsyncSession) -> None:
    await make_user(session, email="rl@example.com")
    await session.commit()
    codes = []
    for _ in range(6):
        res = await client.post(
            "/api/v1/auth/login", json={"email": "rl@example.com", "password": "wrong-pass1"}
        )
        codes.append(res.status_code)
    assert codes[:5] == [401] * 5
    assert codes[5] == 429


async def test_password_reset_is_single_use(client: AsyncClient, session: AsyncSession) -> None:
    from app.services.auth import _pwd_fingerprint

    user = await make_user(session, email="reset@example.com")
    await session.commit()
    token = create_purpose_token(user.id, f"reset:{_pwd_fingerprint(user)}", 10)
    res = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "NewPassw0rd"}
    )
    assert res.status_code == 200, res.text
    res = await client.post(
        "/api/v1/auth/reset-password", json={"token": token, "password": "Another1pass"}
    )
    assert res.status_code == 400
    await _login(client, "reset@example.com", "NewPassw0rd")


async def test_login_blocks_xff_spoofing_and_distributed_attempts_aur003(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await make_user(session, email="victim_aur003@example.com")
    await session.commit()

    # 1. Rotating X-Forwarded-For from an untrusted peer cannot bypass the 5-attempt cap
    codes = []
    for i in range(6):
        res = await client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": f"198.51.100.{i + 1}"},
            json={"email": "victim_aur003@example.com", "password": "wrong-password1"},
        )
        codes.append(res.status_code)
    assert codes[:5] == [401] * 5
    assert codes[5] == 429

    # 2. Behind a trusted proxy with distinct real client IPs, account cap (10) still blocks
    await make_user(session, email="dist_aur003@example.com")
    await session.commit()
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "trusted_proxies", "127.0.0.1/32")
    dist_codes = []
    for i in range(11):
        res = await client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": f"203.0.113.{i + 10}"},
            json={"email": "dist_aur003@example.com", "password": "wrong-password1"},
        )
        dist_codes.append(res.status_code)
    assert dist_codes[:10] == [401] * 10
    assert dist_codes[10] == 429


async def test_refresh_single_grace_password_change_suspension_and_ip_throttles_aur006_aur008(
    client: AsyncClient, session: AsyncSession
) -> None:
    guest = await make_user(session, email="sess_aur006@example.com")
    admin = await make_user(session, Role.ADMIN, email="admin_aur006@example.com")
    await session.commit()

    # 1. Single-use grace replay: 1st grace replay -> 200, 2nd replay inside window -> 401
    login_a = await _login(client, guest.email)
    cookie_a1 = client.cookies["hms_refresh"]
    rotated_res = await client.post("/api/v1/auth/refresh")
    assert rotated_res.status_code == 200
    rotated_cookie = client.cookies["hms_refresh"]

    client.cookies.clear()
    first_grace = await client.post(
        "/api/v1/auth/refresh", headers={"Cookie": f"hms_refresh={cookie_a1}"}
    )
    assert first_grace.status_code == 200
    second_grace = await client.post(
        "/api/v1/auth/refresh", headers={"Cookie": f"hms_refresh={cookie_a1}"}
    )
    assert second_grace.status_code == 401
    assert (
        await client.post(
            "/api/v1/auth/refresh", headers={"Cookie": f"hms_refresh={rotated_cookie}"}
        )
    ).status_code == 401

    # 2. change-password revokes active refresh tokens immediately
    login_b = await _login(client, guest.email)
    old_cookie_b = client.cookies["hms_refresh"]
    pw_res = await client.post(
        "/api/v1/me/change-password",
        headers={"Authorization": f"Bearer {login_b['access_token']}"},
        json={"current_password": PASSWORD, "new_password": "NewPassword99!"},
    )
    assert pw_res.status_code == 200
    assert (
        await client.post(
            "/api/v1/auth/refresh", headers={"Cookie": f"hms_refresh={old_cookie_b}"}
        )
    ).status_code == 401

    # 3. Admin suspension revokes refresh tokens so re-enabling doesn't revive old tokens
    _ = await _login(client, guest.email, "NewPassword99!")
    pre_suspend_cookie = client.cookies["hms_refresh"]
    admin_login = await _login(client, admin.email)
    ah = {"Authorization": f"Bearer {admin_login['access_token']}"}
    suspend_res = await client.patch(
        f"/api/v1/admin/users/{guest.id}", headers=ah, json={"status": "suspended"}
    )
    assert suspend_res.status_code == 200
    reactivate_res = await client.patch(
        f"/api/v1/admin/users/{guest.id}", headers=ah, json={"status": "active"}
    )
    assert reactivate_res.status_code == 200
    assert (
        await client.post(
            "/api/v1/auth/refresh", headers={"Cookie": f"hms_refresh={pre_suspend_cookie}"}
        )
    ).status_code == 401
    _ = login_a

    # 4. AUR-008: Per-IP throttling on forgot-password and resend-verification across emails
    for i in range(10):
        r = await client.post(
            "/api/v1/auth/forgot-password", json={"email": f"spray{i}@example.com"}
        )
        assert r.status_code == 200
    blocked_forgot = await client.post(
        "/api/v1/auth/forgot-password", json={"email": "spray10@example.com"}
    )
    assert blocked_forgot.status_code == 429

    for i in range(10):
        r = await client.post(
            "/api/v1/auth/resend-verification", json={"email": f"v_spray{i}@example.com"}
        )
        assert r.status_code == 200
    blocked_verify = await client.post(
        "/api/v1/auth/resend-verification", json={"email": "v_spray10@example.com"}
    )
    assert blocked_verify.status_code == 429
