"""Security integration suite for exclusive Super Admin Google OAuth & RBAC (Tests 1-14)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import create_access_token
from app.models import AuditLog, User
from app.models.enums import Role, UserStatus
from app.services import google_oauth
from app.services.google_oauth import GoogleIdentity
from app.services.super_admin import provision_super_admin, recover_super_admin
from tests.factories import PASSWORD, make_hotel, make_user
from tests.integration.helpers import auth_headers, ok

pytestmark = pytest.mark.integration

SUPER_EMAIL = "owner.superadmin@test.example"
SUPER_SUB = "google-sub-exclusive-super-1"


def _configure_google_and_super_admin(
    monkeypatch: pytest.MonkeyPatch, *, email: str = SUPER_EMAIL, sub: str = ""
) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "test-client-id.apps.googleusercontent.com")
    monkeypatch.setattr(s, "google_client_secret", "test-client-secret")
    monkeypatch.setattr(s, "google_redirect_uri", "http://localhost:5173/auth/google/callback")
    monkeypatch.setattr(s, "aurevia_super_admin_email", email)
    monkeypatch.setattr(s, "aurevia_super_admin_google_sub", sub)


async def _google_login(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    identity: GoogleIdentity,
    *,
    code: str = "oauth-code",
) -> tuple[int, dict[str, object]]:
    async def _exchange(c: str, v: str) -> dict[str, str]:
        _ = (c, v)
        return {"id_token": "mock-id-token"}

    monkeypatch.setattr(google_oauth, "_exchange_code", _exchange)
    monkeypatch.setattr(google_oauth, "verify_google_id_token", AsyncMock(return_value=identity))

    authz = ok(
        await client.post("/api/v1/auth/google/authorize", json={"intent": "login", "next": "/"})
    )
    state = parse_qs(urlparse(authz["authorization_url"]).query)["state"][0]
    res = await client.post("/api/v1/auth/google/callback", json={"code": code, "state": state})
    return res.status_code, res.json()


async def test_exclusive_super_admin_provisioning_login_and_non_admin_isolation(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers security checks 1, 2, 3, 4, 5, 6, 13, 14."""
    _configure_google_and_super_admin(monkeypatch)

    # Seeded/legacy local admin + existing guest + existing hotel manager + suspended user
    legacy_admin = await make_user(session, Role.ADMIN, email="legacy-admin@test.example")
    guest = await make_user(
        session, Role.GUEST, email="existing-guest@test.example", google_sub="sub-existing-guest"
    )
    ctx = await make_hotel(session, name="Aurevia Heritage")
    manager = ctx["owner"]
    manager.google_sub = "sub-existing-manager"
    manager.auth_provider = "both"
    suspended = await make_user(
        session,
        Role.GUEST,
        email="suspended@test.example",
        status=UserStatus.SUSPENDED,
        google_sub="sub-suspended",
        auth_provider="google",
    )
    await session.commit()

    # Trusted backend provisioning demotes legacy admin and creates single Super Admin
    prov = await provision_super_admin(session, demote_other_admins=True)
    await session.commit()
    assert prov.created is True
    assert prov.demoted_admins == 1
    assert prov.user.role == Role.ADMIN
    assert prov.user.is_super_admin is True

    # Legacy admin is demoted and loses admin access even if reusing password login
    await session.refresh(legacy_admin)
    assert legacy_admin.role == Role.GUEST
    assert legacy_admin.is_super_admin is False
    legacy_headers = await auth_headers(client, legacy_admin.email)
    assert (await client.get("/api/v1/admin/stats", headers=legacy_headers)).status_code == 403

    # (1) Personal Google account logs in, binds immutable `sub`, gets Super Admin access
    sc, body = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(sub=SUPER_SUB, email=SUPER_EMAIL, name="Pradeep", picture=None),
        code="code-sa-1",
    )
    assert sc == 200, body
    assert body["user"]["role"] == "admin"  # type: ignore[index]
    sa_headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert (await client.get("/api/v1/admin/stats", headers=sa_headers)).status_code == 200

    # Lock sub in config too; same personal account logs in via pinned sub
    _configure_google_and_super_admin(monkeypatch, sub=SUPER_SUB)
    sc_again, body_again = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(sub=SUPER_SUB, email=SUPER_EMAIL, name="Pradeep", picture=None),
        code="code-sa-2",
    )
    assert sc_again == 200
    assert body_again["user"]["id"] == body["user"]["id"]  # type: ignore[index]

    # (2) Another Google account even spoofing Super Admin email with different `sub` is blocked
    sc_spoof, err_spoof = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(sub="sub-attacker-999", email=SUPER_EMAIL, name="Attacker", picture=None),
        code="code-spoof",
    )
    assert sc_spoof == 409
    assert err_spoof["error"]["code"] == "GOOGLE_ACCOUNT_CONFLICT"  # type: ignore[index]

    # (3) Brand-new Google account receives Guest only, never Super Admin or Hotel
    sc_new, body_new = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(
            sub="sub-brand-new-guest", email="newbie@gmail.com", name="New Guest", picture=None
        ),
        code="code-new",
    )
    assert sc_new == 200
    assert body_new["user"]["role"] == "guest"  # type: ignore[index]
    new_headers = {"Authorization": f"Bearer {body_new['access_token']}"}
    assert (await client.get("/api/v1/admin/stats", headers=new_headers)).status_code == 403

    # (4) Existing Hotel Manager Google login preserves HOTEL role and hotel scope
    sc_mgr, body_mgr = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(
            sub="sub-existing-manager", email=manager.email, name="Manager", picture=None
        ),
        code="code-mgr",
    )
    assert sc_mgr == 200
    assert body_mgr["user"]["role"] == "hotel"  # type: ignore[index]
    mgr_headers = {"Authorization": f"Bearer {body_mgr['access_token']}"}
    assert (await client.get("/api/v1/hotel/profile", headers=mgr_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/stats", headers=mgr_headers)).status_code == 403

    # (5) Existing Guest Google login preserves GUEST role
    sc_gst, body_gst = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(sub="sub-existing-guest", email=guest.email, name="Guest", picture=None),
        code="code-gst",
    )
    assert sc_gst == 200
    assert body_gst["user"]["role"] == "guest"  # type: ignore[index]

    # (6) Suspended Google account is denied
    sc_susp, err_susp = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(sub="sub-suspended", email=suspended.email, name="Blocked", picture=None),
        code="code-susp",
    )
    assert sc_susp == 403
    assert err_susp["error"]["code"] == "ACCOUNT_SUSPENDED"  # type: ignore[index]

    # (14) Existing email/password auth continues for guests/managers; blocked for Super Admin
    pw_guest = await client.post(
        "/api/v1/auth/login", json={"email": guest.email, "password": PASSWORD}
    )
    assert pw_guest.status_code == 200

    sa_pw = await client.post(
        "/api/v1/auth/login", json={"email": SUPER_EMAIL, "password": PASSWORD}
    )
    assert sa_pw.status_code == 401


async def test_no_auto_promote_without_provisioning_and_db_uniqueness(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers security checks 2, 7, 8, 9, 10, 12 and DB unique constraint."""
    _configure_google_and_super_admin(monkeypatch)

    # Even if email matches AUREVIA_SUPER_ADMIN_EMAIL, unprovisioned login gets GUEST only
    sc, body = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(sub="sub-unprovisioned", email=SUPER_EMAIL, name="Unprov", picture=None),
        code="code-unprov",
    )
    assert sc == 200
    assert body["user"]["role"] == "guest"  # type: ignore[index]

    unprov_headers = {"Authorization": f"Bearer {body['access_token']}"}
    # (7) Frontend role manipulation on PATCH /me cannot elevate role
    await client.patch(
        "/api/v1/me",
        headers=unprov_headers,
        json={"role": "admin", "is_super_admin": True},
    )
    me = ok(await client.get("/api/v1/me", headers=unprov_headers))
    assert me["role"] == "guest"

    # (8) Direct API access cannot bypass RBAC or create additional admins
    assert (await client.get("/api/v1/admin/users", headers=unprov_headers)).status_code == 403
    assert (
        await client.post(
            "/api/v1/admin/users",
            headers=unprov_headers,
            json={"full_name": "Evil", "email": "evil@test.example", "password": "Password123!"},
        )
    ).status_code == 403

    # (9) Forged/manipulated JWT claims (claiming role="admin" for a Guest user) are rejected
    guest_id = body["user"]["id"]  # type: ignore[index]
    tampered_claims_tok = create_access_token(guest_id, "admin")
    assert (
        await client.get(
            "/api/v1/admin/stats",
            headers={"Authorization": f"Bearer {tampered_claims_tok}"},
        )
    ).status_code == 401

    # (10) Guest/Manager cannot modify platform settings or admin config
    assert (
        await client.put(
            "/api/v1/admin/settings",
            headers=unprov_headers,
            json={"hold_minutes": 25},
        )
    ).status_code == 403

    # Trusted provisioning promotes the existing record cleanly without creating a duplicate
    prov = await provision_super_admin(session, google_sub="sub-unprovisioned")
    await session.commit()
    assert prov.created is False
    assert prov.promoted is True
    assert (
        await session.scalar(select(func.count()).where(User.email == SUPER_EMAIL))
    ) == 1

    # DB partial unique index prevents any second row with is_super_admin=True
    extra = User(
        email="second-super@test.example",
        full_name="Second",
        role=Role.ADMIN,
        is_super_admin=True,
    )
    session.add(extra)
    with pytest.raises(IntegrityError):
        await session.flush()
    await session.rollback()

    # (12) Controlled recovery requires confirm=True and revokes previous Super Admin
    with pytest.raises(AppError):
        await recover_super_admin(
            session, new_email="recovery@test.example", reason="lost phone", confirm=False
        )
    rec = await recover_super_admin(
        session,
        new_email="recovery@test.example",
        new_google_sub="sub-recovery-1",
        reason="Lost primary hardware key",
        confirm=True,
    )
    await session.commit()
    assert rec.user.email == "recovery@test.example"
    assert rec.user.is_super_admin is True
    old_user = await session.scalar(select(User).where(User.email == SUPER_EMAIL))
    assert old_user is not None
    assert old_user.is_super_admin is False
    assert old_user.role == Role.GUEST


async def test_audit_log_immutability_exclusive_endpoint_and_step_up_reauth(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers security checks 10, 11 and step-up reauth / append-only audit logs."""
    _configure_google_and_super_admin(monkeypatch, sub=SUPER_SUB)
    prov = await provision_super_admin(session)
    await session.commit()

    sc, body = await _google_login(
        client,
        monkeypatch,
        GoogleIdentity(sub=SUPER_SUB, email=SUPER_EMAIL, name="Pradeep", picture=None),
        code="code-audit-1",
    )
    assert sc == 200
    sa_headers = {"Authorization": f"Bearer {body['access_token']}"}

    # Even the Super Admin cannot create a second admin account via POST /admin/users
    create_res = await client.post(
        "/api/v1/admin/users",
        headers=sa_headers,
        json={
            "full_name": "Extra Admin",
            "email": "extra@test.example",
            "password": "Password123!",
        },
    )
    assert create_res.status_code == 403
    assert create_res.json()["error"]["code"] == "SUPER_ADMIN_EXCLUSIVE"

    # Sensitive settings mutation succeeds with fresh Google session & writes audit entry
    upd = await client.put(
        "/api/v1/admin/settings",
        headers={**sa_headers, "X-Request-ID": "trace-super-admin-1"},
        json={"hold_minutes": 12},
    )
    assert upd.status_code == 200

    # Stale Google access token (>15m auth_at) is blocked from sensitive mutations
    stale_tok = create_access_token(
        prov.user.id,
        "admin",
        auth_at=datetime.now(UTC) - timedelta(minutes=30),
        amr="google",
    )
    stale_res = await client.put(
        "/api/v1/admin/settings",
        headers={"Authorization": f"Bearer {stale_tok}"},
        json={"hold_minutes": 15},
    )
    assert stale_res.status_code == 403
    assert stale_res.json()["error"]["code"] == "REAUTH_REQUIRED"

    # Audit log API returns outcome + request_id and captured all sensitive actions
    logs = ok(await client.get("/api/v1/admin/audit-logs", headers=sa_headers))
    actions = {item["action"]: item for item in logs["items"]}
    assert "super_admin.provisioned" in actions
    assert "auth.super_admin_login_success" in actions
    assert "user.create_admin_denied" in actions
    assert actions["user.create_admin_denied"]["outcome"] == "denied"
    assert "settings.update" in actions
    assert actions["settings.update"]["request_id"] == "trace-super-admin-1"
    assert "security.reauth_required" in actions

    # Append-only DB trigger blocks UPDATE and DELETE on audit_logs
    with pytest.raises(DBAPIError):
        await session.execute(update(AuditLog).values(action="tampered"))
    await session.rollback()

    with pytest.raises(DBAPIError):
        await session.execute(delete(AuditLog))
    await session.rollback()

    # Sanity: trigger is installed on PostgreSQL table
    trg_count = await session.scalar(
        text(
            "SELECT count(*) FROM pg_trigger "
            "WHERE tgname = 'trg_audit_logs_immutable' AND NOT tgisinternal"
        )
    )
    assert trg_count == 1
