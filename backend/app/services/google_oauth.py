"""Google OAuth 2.0 / OpenID Connect (Authorization Code Flow with PKCE)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt as pyjwt
from jwt.algorithms import RSAAlgorithm
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import hash_token, verify_password
from app.models import RefreshToken, User
from app.models.enums import Role, UserStatus
from app.services.audit import audit

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
GOOGLE_SCOPES = "openid email profile"

OAUTH_TTL_SECONDS = 600
LINK_TTL_SECONDS = 300
_JWKS_CACHE_TTL = 3600

_jwks_cache: tuple[float, dict[str, Any]] | None = None


@dataclass(slots=True)
class GoogleIdentity:
    sub: str
    email: str
    name: str
    picture: str | None


def sanitize_next_path(value: str | None) -> str | None:
    if not value or not value.startswith("/") or value.startswith("//") or value.startswith("/\\"):
        return None
    return value


def _require_configured() -> None:
    if not get_settings().google_enabled:
        raise AppError("GOOGLE_AUTH_UNAVAILABLE", "Google sign-in is not configured yet.", 503)


def _pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


async def _fetch_jwks(force_refresh: bool = False) -> dict[str, Any]:
    global _jwks_cache
    now = time.monotonic()
    if not force_refresh and _jwks_cache and (now - _jwks_cache[0]) < _JWKS_CACHE_TTL:
        return _jwks_cache[1]
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(GOOGLE_JWKS_URL)
            res.raise_for_status()
            data: dict[str, Any] = res.json()
    except httpx.HTTPError as exc:
        logger.warning("Failed to fetch Google JWKS: %s", type(exc).__name__)
        raise AppError(
            "GOOGLE_AUTH_UNAVAILABLE",
            "Unable to reach Google authentication servers. Try again shortly.",
            503,
        ) from exc
    _jwks_cache = (now, data)
    return data


async def _jwk_for_kid(kid: str) -> Any:
    for refresh in (False, True):
        jwks = await _fetch_jwks(force_refresh=refresh)
        for key in jwks.get("keys", []):
            if isinstance(key, dict) and key.get("kid") == kid:
                return RSAAlgorithm.from_jwk(json.dumps(key))
    raise AppError("INVALID_ID_TOKEN", "Google identity token key could not be verified.", 401)


async def verify_google_id_token(id_token: str, expected_nonce: str) -> GoogleIdentity:
    """Validate signature (JWKS), issuer, audience, expiry, nonce, and verified email claim."""
    settings = get_settings()
    try:
        header = pyjwt.get_unverified_header(id_token)
    except pyjwt.PyJWTError as exc:
        raise AppError("INVALID_ID_TOKEN", "Invalid Google identity token.", 401) from exc

    kid = header.get("kid")
    alg = header.get("alg")
    if not isinstance(kid, str) or alg != "RS256":
        raise AppError("INVALID_ID_TOKEN", "Unsupported Google identity token header.", 401)

    signing_key = await _jwk_for_kid(kid)
    try:
        claims: dict[str, Any] = pyjwt.decode(
            id_token,
            signing_key,
            algorithms=["RS256"],
            audience=settings.google_client_id,
            issuer=list(GOOGLE_ISSUERS),
            options={"require": ["exp", "iat", "sub", "iss", "aud", "nonce"]},
        )
    except pyjwt.ExpiredSignatureError as exc:
        raise AppError(
            "INVALID_ID_TOKEN", "Google session expired. Please sign in again.", 401
        ) from exc
    except pyjwt.PyJWTError as exc:
        raise AppError("INVALID_ID_TOKEN", "Google identity verification failed.", 401) from exc

    nonce = str(claims.get("nonce") or "")
    if not hmac.compare_digest(nonce, expected_nonce):
        raise AppError("INVALID_ID_TOKEN", "Google nonce mismatch. Please try again.", 401)

    sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    if not sub or not email:
        raise AppError("INVALID_ID_TOKEN", "Google account did not provide an email address.", 401)
    if claims.get("email_verified") is not True:
        raise AppError(
            "EMAIL_NOT_VERIFIED", "Verify your email with Google before signing in.", 403
        )

    name = str(claims.get("name") or "").strip()
    picture = claims.get("picture")
    return GoogleIdentity(
        sub=sub,
        email=email,
        name=name[:120] if name else email.split("@", 1)[0][:120],
        picture=str(picture)[:500] if isinstance(picture, str) and picture else None,
    )


async def start_authorization(
    redis: Redis,
    *,
    intent: str = "login",
    link_user_id: uuid.UUID | None = None,
    next_path: str | None = None,
) -> tuple[str, str]:
    """Create PKCE verifier, OAuth state & nonce, store in Redis, and return (auth_url, state)."""
    _require_configured()
    settings = get_settings()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)

    payload = {
        "code_verifier": verifier,
        "nonce": nonce,
        "intent": intent,
        "link_user_id": str(link_user_id) if link_user_id else None,
        "next": sanitize_next_path(next_path),
    }
    await redis.set(f"oauth:google:{state}", json.dumps(payload), ex=OAUTH_TTL_SECONDS)

    query = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.resolved_google_redirect_uri,
            "response_type": "code",
            "scope": GOOGLE_SCOPES,
            "state": state,
            "nonce": nonce,
            "code_challenge": _pkce_challenge(verifier),
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return f"{GOOGLE_AUTH_URL}?{query}", state


async def _exchange_code(code: str, verifier: str) -> dict[str, Any]:
    settings = get_settings()
    form = {
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "code": code,
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": settings.resolved_google_redirect_uri,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(GOOGLE_TOKEN_URL, data=form)
    except httpx.HTTPError as exc:
        logger.warning("Google token exchange network failure: %s", type(exc).__name__)
        raise AppError(
            "GOOGLE_AUTH_UNAVAILABLE",
            "Could not complete Google authentication. Please try again.",
            503,
        ) from exc

    if res.status_code >= 500:
        raise AppError(
            "GOOGLE_AUTH_UNAVAILABLE",
            "Google authentication service is temporarily unavailable.",
            503,
        )
    if res.status_code != 200:
        raise AppError("INVALID_OAUTH_CODE", "Google sign-in expired or was rejected.", 400)
    data: dict[str, Any] = res.json()
    return data


async def consume_callback(
    redis: Redis, *, code: str, state: str, cookie_state_hash: str | None
) -> tuple[GoogleIdentity, dict[str, Any]]:
    """Validate single-use CSRF state + cookie binding, exchange PKCE code, verify ID token."""
    _require_configured()
    if not cookie_state_hash or not hmac.compare_digest(cookie_state_hash, hash_token(state)):
        raise AppError("INVALID_OAUTH_STATE", "Invalid or expired Google sign-in session.", 400)

    raw = await redis.getdel(f"oauth:google:{state}")
    if not raw:
        raise AppError("INVALID_OAUTH_STATE", "Invalid or expired Google sign-in session.", 400)

    saved: dict[str, Any] = json.loads(raw)
    token_data = await _exchange_code(code, str(saved["code_verifier"]))
    id_token = token_data.get("id_token")
    if not isinstance(id_token, str) or not id_token:
        raise AppError("INVALID_ID_TOKEN", "Google did not return a valid identity token.", 401)
    identity = await verify_google_id_token(id_token, str(saved["nonce"]))
    return identity, saved


async def _user_for_refresh(session: AsyncSession, raw_refresh: str | None) -> User | None:
    if not raw_refresh:
        return None
    now = datetime.now(UTC)
    record = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh))
    )
    if record is None or record.revoked_at is not None or record.expires_at < now:
        return None
    return await session.get(User, record.user_id)


async def resolve_google_user(
    session: AsyncSession,
    redis: Redis,
    identity: GoogleIdentity,
    saved_state: dict[str, Any],
    *,
    bearer_user: User | None,
    raw_refresh: str | None,
    ip: str,
) -> tuple[User, bool]:
    """Handle Scenarios A-D: explicit link, existing Google user, pending link, or new Guest.

    Returns (user, newly_linked).
    """
    intent = saved_state.get("intent", "login")
    if intent == "link":
        raw_target_id = saved_state.get("link_user_id")
        if not raw_target_id:
            raise AppError("INVALID_OAUTH_STATE", "Invalid Google linking session.", 400)
        target_id = uuid.UUID(str(raw_target_id))
        caller = bearer_user or await _user_for_refresh(session, raw_refresh)
        if caller is None or caller.id != target_id:
            raise AppError("UNAUTHORIZED", "Please sign in again to link your Google account.", 401)
        if caller.status != UserStatus.ACTIVE:
            raise AppError("ACCOUNT_SUSPENDED", "This account has been suspended.", 403)
        if caller.email.lower() != identity.email:
            raise AppError(
                "EMAIL_MISMATCH",
                "Select the Google account matching your AUREVIA email address.",
                400,
            )
        conflict = await session.scalar(
            select(User.id).where(User.google_sub == identity.sub, User.id != caller.id)
        )
        if conflict is not None:
            raise AppError(
                "GOOGLE_ACCOUNT_CONFLICT",
                "This Google account is already linked to another user.",
                409,
            )
        caller.google_sub = identity.sub
        caller.email_verified = True
        caller.auth_provider = "both" if caller.password_hash else "google"
        if not caller.avatar_url and identity.picture:
            caller.avatar_url = identity.picture
        caller.last_login_at = datetime.now(UTC)
        audit(session, caller.id, "user.google_linked", "user", caller.id, ip=ip)
        return caller, True

    # Scenario B: Existing Google user matched strictly by immutable Google `sub`
    existing_google = await session.scalar(select(User).where(User.google_sub == identity.sub))
    if existing_google is not None:
        if existing_google.status != UserStatus.ACTIVE:
            raise AppError("ACCOUNT_SUSPENDED", "This account has been suspended.", 403)
        existing_google.email_verified = True
        if not existing_google.avatar_url and identity.picture:
            existing_google.avatar_url = identity.picture
        existing_google.last_login_at = datetime.now(UTC)
        audit(session, existing_google.id, "user.login_google", "user", existing_google.id, ip=ip)
        return existing_google, False

    # Scenario C: Existing local user with same email -> do NOT auto-link without proof
    existing_email = await session.scalar(select(User).where(User.email == identity.email))
    if existing_email is not None:
        if existing_email.status != UserStatus.ACTIVE:
            raise AppError("ACCOUNT_SUSPENDED", "This account has been suspended.", 403)
        if existing_email.google_sub is not None and existing_email.google_sub != identity.sub:
            raise AppError(
                "GOOGLE_ACCOUNT_CONFLICT",
                "This account is already linked to a different Google account.",
                409,
            )
        link_token = secrets.token_urlsafe(32)
        await redis.set(
            f"oauth:google:link:{link_token}",
            json.dumps(
                {
                    "user_id": str(existing_email.id),
                    "sub": identity.sub,
                    "email": identity.email,
                    "picture": identity.picture,
                    "next": saved_state.get("next"),
                }
            ),
            ex=LINK_TTL_SECONDS,
        )
        raise AppError(
            "ACCOUNT_LINK_REQUIRED",
            "An account with this email already exists. Confirm your AUREVIA password to link.",
            409,
            details={
                "link_token": link_token,
                "email": identity.email,
                "next": saved_state.get("next"),
            },
        )

    # Scenario A: New Google user -> strictly Role.GUEST, never Hotel/Admin
    new_user = User(
        email=identity.email,
        full_name=identity.name,
        role=Role.GUEST,
        status=UserStatus.ACTIVE,
        email_verified=True,
        auth_provider="google",
        google_sub=identity.sub,
        password_hash=None,
        avatar_url=identity.picture,
        last_login_at=datetime.now(UTC),
    )
    session.add(new_user)
    await session.flush()
    audit(session, new_user.id, "user.register_google", "user", new_user.id, ip=ip)
    return new_user, False


async def complete_pending_link(
    session: AsyncSession, redis: Redis, *, link_token: str, password: str, ip: str
) -> tuple[User, str | None]:
    """Verify AUREVIA password proof before linking Google identity to existing account."""
    raw = await redis.get(f"oauth:google:link:{link_token}")
    if not raw:
        raise AppError(
            "INVALID_TOKEN",
            "This linking session has expired. Sign in with Google again.",
            400,
        )
    data: dict[str, Any] = json.loads(raw)
    user = await session.get(User, uuid.UUID(str(data["user_id"])))
    if user is None:
        await redis.delete(f"oauth:google:link:{link_token}")
        raise AppError("INVALID_TOKEN", "This linking session is invalid.", 400)
    if user.status != UserStatus.ACTIVE:
        await redis.delete(f"oauth:google:link:{link_token}")
        raise AppError("ACCOUNT_SUSPENDED", "This account has been suspended.", 403)
    if not verify_password(password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Incorrect AUREVIA password.", 401)

    sub = str(data["sub"])
    conflict = await session.scalar(
        select(User.id).where(User.google_sub == sub, User.id != user.id)
    )
    if conflict is not None:
        await redis.delete(f"oauth:google:link:{link_token}")
        raise AppError(
            "GOOGLE_ACCOUNT_CONFLICT",
            "This Google account is already linked to a different user.",
            409,
        )

    await redis.delete(f"oauth:google:link:{link_token}")
    user.google_sub = sub
    user.email_verified = True
    user.auth_provider = "both" if user.password_hash else "google"
    if not user.avatar_url and data.get("picture"):
        user.avatar_url = str(data["picture"])[:500]
    user.last_login_at = datetime.now(UTC)
    audit(session, user.id, "user.google_linked", "user", user.id, ip=ip)
    return user, sanitize_next_path(data.get("next"))
