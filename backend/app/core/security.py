"""Password hashing (Argon2), JWT access tokens and opaque refresh/one-time tokens."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _signing_key(token_type: str) -> str:
    settings = get_settings()
    return settings.jwt_secret if token_type == "access" else settings.purpose_token_key


def create_access_token(
    user_id: uuid.UUID,
    role: str,
    *,
    auth_at: datetime | None = None,
    amr: str = "local",
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "auth_at": int((auth_at or now).timestamp()),
        "amr": amr,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, _signing_key("access"), algorithm=ALGORITHM)


def decode_token(token: str, expected_type: str) -> dict[str, Any] | None:
    try:
        payload: dict[str, Any] = jwt.decode(
            token, _signing_key(expected_type), algorithms=[ALGORITHM]
        )
    except jwt.PyJWTError:
        return None
    if payload.get("type") != expected_type:
        return None
    return payload


def create_purpose_token(user_id: uuid.UUID, purpose: str, minutes: int) -> str:
    """Signed, expiring token for email verification / password reset links."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "type": purpose,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, _signing_key(purpose), algorithm=ALGORITHM)


def new_refresh_token() -> tuple[str, str]:
    """Returns (raw token for the cookie, sha256 hash for the DB)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
