"""Unit tests for Super Admin authorization guards, step-up reauth, and audit redaction."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.deps import _user_from_token, require_recent_super_admin, require_role
from app.core.errors import AppError, ForbiddenError
from app.core.security import ALGORITHM, create_access_token
from app.models.enums import Role, UserStatus
from app.services.audit import sanitize_audit_data
from app.services.super_admin import can_bind_super_admin_google_sub, is_authorized_super_admin


def test_settings_validates_super_admin_email_format() -> None:
    with pytest.raises(ValidationError):
        Settings(aurevia_super_admin_email="not-an-email")
    s = Settings(
        aurevia_super_admin_email="Owner.Admin@Example.com",
        aurevia_super_admin_google_sub="  sub-123  ",
    )
    assert s.normalized_super_admin_email == "owner.admin@example.com"
    assert s.normalized_super_admin_sub == "sub-123"
    assert s.super_admin_configured is True


def test_audit_sanitization_redacts_secrets_and_tokens() -> None:
    payload = {
        "email": "user@example.com",
        "password": "MyPassword123",
        "nested": {
            "access_token": "jwt-value",
            "refresh_token": "raw-refresh",
            "id_token": "google-id-tok",
            "safe_note": "ok",
        },
        "items": [{"client_secret": "shh", "count": 2}],
    }
    cleaned = sanitize_audit_data(payload)
    assert cleaned["email"] == "user@example.com"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["access_token"] == "[REDACTED]"
    assert cleaned["nested"]["refresh_token"] == "[REDACTED]"
    assert cleaned["nested"]["id_token"] == "[REDACTED]"
    assert cleaned["nested"]["safe_note"] == "ok"
    assert cleaned["items"][0]["client_secret"] == "[REDACTED]"
    assert cleaned["items"][0]["count"] == 2


async def test_jwt_role_claim_manipulation_rejected() -> None:
    uid = uuid.uuid4()
    forged_role_token = create_access_token(uid, "admin")
    guest_user = SimpleNamespace(
        id=uid,
        role=Role.GUEST,
        status=UserStatus.ACTIVE,
        is_super_admin=False,
    )
    session = MagicMock()
    session.get = AsyncMock(return_value=guest_user)

    # DB role is GUEST, token claims role="admin" -> rejected outright
    assert await _user_from_token(session, forged_role_token) is None

    # Tampered signature or invalid algorithm is rejected
    tampered = jwt.encode(
        {
            "sub": str(uid),
            "role": "admin",
            "type": "access",
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        "wrong-secret-key-at-least-32-chars-long",
        algorithm=ALGORITHM,
    )
    assert await _user_from_token(session, tampered) is None


async def test_super_admin_exclusivity_and_binding_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "aurevia_super_admin_email", "exclusive@test.example")
    monkeypatch.setattr(s, "aurevia_super_admin_google_sub", "sub-pinned-1")

    valid_sa = SimpleNamespace(
        id=uuid.uuid4(),
        email="exclusive@test.example",
        role=Role.ADMIN,
        is_super_admin=True,
        status=UserStatus.ACTIVE,
        google_sub="sub-pinned-1",
    )
    rogue_admin = SimpleNamespace(
        id=uuid.uuid4(),
        email="rogue@test.example",
        role=Role.ADMIN,
        is_super_admin=False,
        status=UserStatus.ACTIVE,
        google_sub="sub-rogue",
    )
    wrong_sub_sa = SimpleNamespace(
        id=uuid.uuid4(),
        email="exclusive@test.example",
        role=Role.ADMIN,
        is_super_admin=True,
        status=UserStatus.ACTIVE,
        google_sub="sub-attacker",
    )

    assert is_authorized_super_admin(valid_sa) is True  # type: ignore[arg-type]
    assert is_authorized_super_admin(rogue_admin) is False  # type: ignore[arg-type]
    assert is_authorized_super_admin(wrong_sub_sa) is False  # type: ignore[arg-type]

    checker = require_role(Role.ADMIN)
    checked_user: object = await checker(valid_sa)  # type: ignore[arg-type]
    assert checked_user is valid_sa
    with pytest.raises(ForbiddenError):
        await checker(rogue_admin)  # type: ignore[arg-type]

    # Unprovisioned account cannot bind as Super Admin via email match alone
    unprovisioned = SimpleNamespace(
        is_super_admin=False,
        role=Role.GUEST,
        status=UserStatus.ACTIVE,
        email="exclusive@test.example",
        google_sub=None,
        password_hash=None,
    )
    assert (
        can_bind_super_admin_google_sub(
            unprovisioned,  # type: ignore[arg-type]
            "exclusive@test.example",
            "sub-pinned-1",
        )
        is False
    )


async def test_require_recent_super_admin_enforces_fresh_google_auth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "aurevia_super_admin_email", "exclusive@test.example")
    monkeypatch.setattr(s, "google_client_id", "cid")
    monkeypatch.setattr(s, "google_client_secret", "csec")
    monkeypatch.setattr(s, "super_admin_reauth_minutes", 15)

    uid = uuid.uuid4()
    admin = SimpleNamespace(
        id=uid,
        email="exclusive@test.example",
        role=Role.ADMIN,
        is_super_admin=True,
        status=UserStatus.ACTIVE,
        google_sub="sub-1",
    )
    req = SimpleNamespace(
        url=SimpleNamespace(path="/api/v1/admin/settings"),
        headers={},
        client=SimpleNamespace(host="127.0.0.1"),
        app=SimpleNamespace(state=SimpleNamespace(sessionmaker=None)),
    )

    # Fresh Google token succeeds
    fresh_tok = create_access_token(uid, "admin", auth_at=datetime.now(UTC), amr="google")
    res: object = await require_recent_super_admin(
        req,  # type: ignore[arg-type]
        admin,  # type: ignore[arg-type]
        SimpleNamespace(credentials=fresh_tok),  # type: ignore[arg-type]
    )
    assert res is admin

    # Stale auth_at (> 15 min) fails step-up check
    stale_tok = create_access_token(
        uid,
        "admin",
        auth_at=datetime.now(UTC) - timedelta(minutes=20),
        amr="google",
    )
    with pytest.raises(AppError) as stale_exc:
        await require_recent_super_admin(
            req,  # type: ignore[arg-type]
            admin,  # type: ignore[arg-type]
            SimpleNamespace(credentials=stale_tok),  # type: ignore[arg-type]
        )
    assert stale_exc.value.code == "REAUTH_REQUIRED"

    # Local amr fails when Google auth is enabled for Super Admin
    local_tok = create_access_token(uid, "admin", auth_at=datetime.now(UTC), amr="local")
    with pytest.raises(AppError) as local_exc:
        await require_recent_super_admin(
            req,  # type: ignore[arg-type]
            admin,  # type: ignore[arg-type]
            SimpleNamespace(credentials=local_tok),  # type: ignore[arg-type]
        )
    assert local_exc.value.code == "REAUTH_REQUIRED"
