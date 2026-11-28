"""End-to-end integration tests for Sign in with Google across roles & linking rules."""

from __future__ import annotations

from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_token
from app.models import AuditLog, User
from app.models.enums import Role, UserStatus
from app.services import google_oauth
from app.services.google_oauth import GoogleIdentity
from tests.factories import PASSWORD, make_hotel, make_user
from tests.integration.helpers import auth_headers, ok

pytestmark = pytest.mark.integration


def _configure_google(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(s, "google_client_secret", "test-client-secret")
    monkeypatch.setattr(s, "google_redirect_uri", "http://localhost:5173/auth/google/callback")


async def _do_google_authorize(
    client: AsyncClient,
    *,
    intent: str = "login",
    next_path: str | None = None,
    headers: dict[str, str] | None = None,
) -> str:
    res = ok(
        await client.post(
            "/api/v1/auth/google/authorize",
            headers=headers or {},
            json={"intent": intent, "next": next_path},
        )
    )
    qs = parse_qs(urlparse(res["authorization_url"]).query)
    return qs["state"][0]


async def test_google_new_guest_existing_user_and_logout(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_google(monkeypatch)
    status = ok(await client.get("/api/v1/auth/google/status"))
    assert status["enabled"] is True

    # 1. Brand-new Google user -> creates Guest account only, sets JWT + HttpOnly refresh cookie
    captured_verifiers: list[str] = []

    async def _fake_exchange(code: str, verifier: str) -> dict[str, str]:
        _ = code
        captured_verifiers.append(verifier)
        return {"id_token": "fake-id-token"}

    async def _fake_verify(id_token: str, expected_nonce: str) -> GoogleIdentity:
        _ = (id_token, expected_nonce)
        return GoogleIdentity(
            sub="google-sub-guest-1",
            email="ananya.google@gmail.com",
            name="Ananya Rao",
            picture="https://lh3.googleusercontent.com/a/ananya",
        )

    monkeypatch.setattr(google_oauth, "_exchange_code", _fake_exchange)
    monkeypatch.setattr(google_oauth, "verify_google_id_token", _fake_verify)

    state = await _do_google_authorize(client, next_path="/explore")
    assert "hms_oauth_state" in client.cookies

    auth = ok(
        await client.post(
            "/api/v1/auth/google/callback",
            json={"code": "google-code-1", "state": state},
        )
    )
    assert len(captured_verifiers) == 1
    assert auth["user"]["role"] == "guest"
    assert auth["user"]["email"] == "ananya.google@gmail.com"
    assert auth["user"]["email_verified"] is True
    assert auth["user"]["auth_provider"] == "google"
    assert auth["user"]["has_password"] is False
    assert auth["user"]["google_linked"] is True
    assert auth["next_path"] == "/explore"
    assert "hms_refresh" in client.cookies

    gh = {"Authorization": f"Bearer {auth['access_token']}"}
    assert (await client.get("/api/v1/bookings/me", headers=gh)).status_code == 200
    assert (await client.get("/api/v1/hotel/onboarding", headers=gh)).status_code == 403
    assert (await client.get("/api/v1/admin/stats", headers=gh)).status_code == 403

    # Replay of same single-use state fails
    replay = await client.post(
        "/api/v1/auth/google/callback",
        json={"code": "google-code-1", "state": state},
    )
    assert replay.status_code == 400

    # 2. Existing Google user logs in again -> reuses account, no duplicate created
    state2 = await _do_google_authorize(client)
    auth2 = ok(
        await client.post(
            "/api/v1/auth/google/callback",
            json={"code": "google-code-2", "state": state2},
        )
    )
    assert auth2["user"]["id"] == auth["user"]["id"]
    count = await session.scalar(
        select(func.count()).where(User.email == "ananya.google@gmail.com")
    )
    assert count == 1

    # 3. Logout revokes refresh session cleanly
    assert (await client.post("/api/v1/auth/logout")).status_code == 200
    assert (await client.post("/api/v1/auth/refresh")).status_code == 401


async def test_google_existing_local_user_requires_proof_and_preserves_roles(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_google(monkeypatch)
    ctx = await make_hotel(session, name="Royal Orchid Heritage")
    manager = ctx["owner"]
    admin = await make_user(session, Role.ADMIN, email="super@aurevia.in")
    guest_local = await make_user(session, Role.GUEST, email="local.guest@example.com")
    await session.commit()

    async def _exchange(code: str, verifier: str) -> dict[str, str]:
        _ = (code, verifier)
        return {"id_token": "fake-tok"}

    monkeypatch.setattr(google_oauth, "_exchange_code", _exchange)

    # 1. Existing email/password user CANNOT auto-link just because Google email matches
    monkeypatch.setattr(
        google_oauth,
        "verify_google_id_token",
        AsyncMock(
            return_value=GoogleIdentity(
                sub="google-sub-local-guest",
                email="local.guest@example.com",
                name="Local Guest",
                picture=None,
            )
        ),
    )
    state = await _do_google_authorize(client, next_path="/bookings")
    link_prompt = await client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c1", "state": state},
    )
    assert link_prompt.status_code == 409
    err = link_prompt.json()["error"]
    assert err["code"] == "ACCOUNT_LINK_REQUIRED"
    link_token = err["details"]["link_token"]

    # Wrong AUREVIA password refuses linking
    bad_pw = await client.post(
        "/api/v1/auth/google/link",
        json={"link_token": link_token, "password": "WrongPassword1"},
    )
    assert bad_pw.status_code == 401

    # Correct AUREVIA password completes linking & preserves password login too
    linked = ok(
        await client.post(
            "/api/v1/auth/google/link",
            json={"link_token": link_token, "password": PASSWORD},
        )
    )
    assert linked["linked"] is True
    assert linked["user"]["id"] == str(guest_local.id)
    assert linked["user"]["auth_provider"] == "both"
    assert linked["user"]["has_password"] is True
    assert linked["user"]["google_linked"] is True
    assert linked["next_path"] == "/bookings"

    # Existing password login still works seamlessly after linking
    pw_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "local.guest@example.com", "password": PASSWORD},
    )
    assert pw_res.status_code == 200

    # 2. Hotel Manager linked via authenticated Profile flow preserves hotel role & hotel link
    mh = await auth_headers(client, manager.email)
    monkeypatch.setattr(
        google_oauth,
        "verify_google_id_token",
        AsyncMock(
            return_value=GoogleIdentity(
                sub="google-sub-manager",
                email=manager.email,
                name="Hotel Owner",
                picture=None,
            )
        ),
    )
    link_state = await _do_google_authorize(
        client, intent="link", next_path="/profile", headers=mh
    )
    manager_linked = ok(
        await client.post(
            "/api/v1/auth/google/callback",
            json={"code": "c-mgr", "state": link_state},
        )
    )
    assert manager_linked["user"]["role"] == "hotel"
    assert manager_linked["user"]["hotel"]["id"] == str(ctx["hotel"].id)

    # Manager subsequently signs in via Google and retains hotel dashboard/API access
    mgr_login_state = await _do_google_authorize(client)
    mgr_login = ok(
        await client.post(
            "/api/v1/auth/google/callback",
            json={"code": "c-mgr-2", "state": mgr_login_state},
        )
    )
    assert mgr_login["user"]["role"] == "hotel"
    assert mgr_login["user"]["hotel"]["id"] == str(ctx["hotel"].id)
    assert (
        await client.get(
            "/api/v1/hotel/onboarding",
            headers={"Authorization": f"Bearer {mgr_login['access_token']}"},
        )
    ).status_code == 200

    # 3. Super Admin pre-linked retains ADMIN privileges (normal new Google account does not)
    admin.google_sub = "google-sub-admin"
    admin.auth_provider = "both"
    await session.commit()
    monkeypatch.setattr(
        google_oauth,
        "verify_google_id_token",
        AsyncMock(
            return_value=GoogleIdentity(
                sub="google-sub-admin",
                email=admin.email,
                name="Super Admin",
                picture=None,
            )
        ),
    )
    adm_state = await _do_google_authorize(client)
    adm_login = ok(
        await client.post(
            "/api/v1/auth/google/callback",
            json={"code": "c-adm", "state": adm_state},
        )
    )
    assert adm_login["user"]["role"] == "admin"
    assert (
        await client.get(
            "/api/v1/admin/stats",
            headers={"Authorization": f"Bearer {adm_login['access_token']}"},
        )
    ).status_code == 200

    # Audit log recorded linking events cleanly
    events = (await session.scalars(select(AuditLog.action))).all()
    assert "user.google_linked" in events


async def test_google_suspended_user_and_csrf_or_unauth_failures(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configure_google(monkeypatch)
    suspended = await make_user(
        session,
        email="blocked@example.com",
        status=UserStatus.SUSPENDED,
        google_sub="google-sub-suspended",
        auth_provider="google",
    )
    await session.commit()

    # Unauthenticated intent="link" rejected
    assert (
        await client.post("/api/v1/auth/google/authorize", json={"intent": "link"})
    ).status_code == 401

    async def _exchange(code: str, verifier: str) -> dict[str, str]:
        _ = (code, verifier)
        return {"id_token": "tok"}

    monkeypatch.setattr(google_oauth, "_exchange_code", _exchange)
    monkeypatch.setattr(
        google_oauth,
        "verify_google_id_token",
        AsyncMock(
            return_value=GoogleIdentity(
                sub=suspended.google_sub or "",
                email=suspended.email,
                name="Blocked",
                picture=None,
            )
        ),
    )

    state = await _do_google_authorize(client)
    res = await client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c-susp", "state": state},
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

    # Tampered state without matching CSRF cookie fails
    state2 = await _do_google_authorize(client)
    client.cookies.set("hms_oauth_state", hash_token("wrong-state"))
    csrf_fail = await client.post(
        "/api/v1/auth/google/callback",
        json={"code": "c-csrf", "state": state2},
    )
    assert csrf_fail.status_code == 400
    assert csrf_fail.json()["error"]["code"] == "INVALID_OAUTH_STATE"
