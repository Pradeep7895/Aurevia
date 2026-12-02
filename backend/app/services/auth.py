"""Registration, login, token rotation, email verification and password reset."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    create_purpose_token,
    decode_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.models import Hotel, RefreshToken, User
from app.models.enums import HotelStatus, Role, UserStatus
from app.schemas.auth import HotelSummary, MeOut, RegisterGuest, RegisterHotel
from app.services.codes import slugify
from app.services.email import render, send_email
from app.services.super_admin import is_authorized_super_admin

VERIFY_MINUTES = 48 * 60
RESET_MINUTES = 30
REUSE_GRACE_SECONDS = 20


def _hard_revoked_at(now: datetime) -> datetime:
    """Back-dated so the rotation grace window never applies (theft, logout, password reset)."""
    return now - timedelta(seconds=REUSE_GRACE_SECONDS + 1)


def _pwd_fingerprint(user: User) -> str:
    """Changes whenever the password changes -> reset links become single-use."""
    return hashlib.sha256((user.password_hash or "none").encode()).hexdigest()[:12]


async def _email_taken(session: AsyncSession, email: str) -> bool:
    return (await session.scalar(select(User.id).where(User.email == email))) is not None


async def register_guest(session: AsyncSession, data: RegisterGuest) -> User:
    email = data.email.lower()
    if await _email_taken(session, email):
        raise AppError("EMAIL_TAKEN", "An account with this email already exists.", 409)
    user = User(
        email=email,
        full_name=data.full_name.strip(),
        phone=data.phone,
        role=Role.GUEST,
        password_hash=hash_password(data.password),
    )
    session.add(user)
    await session.flush()
    return user


async def unique_slug(session: AsyncSession, base: str) -> str:
    slug = slugify(base)
    candidate, n = slug, 1
    while await session.scalar(select(Hotel.id).where(Hotel.slug == candidate)):
        n += 1
        candidate = f"{slug}-{n}"
    return candidate


async def register_hotel(session: AsyncSession, data: RegisterHotel) -> tuple[User, Hotel]:
    email = data.email.lower()
    if await _email_taken(session, email):
        raise AppError("EMAIL_TAKEN", "An account with this email already exists.", 409)
    user = User(
        email=email,
        full_name=data.full_name.strip(),
        phone=data.phone,
        role=Role.HOTEL,
        password_hash=hash_password(data.password),
    )
    session.add(user)
    await session.flush()
    hotel = Hotel(
        owner_user_id=user.id,
        name=data.hotel_name.strip(),
        slug=await unique_slug(session, f"{data.hotel_name}-{data.city}"),
        city=data.city.strip(),
        address_line=data.address_line,
        gstin=data.gstin,
        registration_number=data.registration_number,
        contact_phone=data.phone,
        contact_email=email,
        status=HotelStatus.DRAFT,
    )
    session.add(hotel)
    await session.flush()
    return user, hotel


async def send_verification_email(user: User) -> None:
    token = create_purpose_token(user.id, "verify_email", VERIFY_MINUTES)
    url = f"{get_settings().app_base_url}/verify-email?token={token}"
    await send_email(
        user.email,
        "Verify your email",
        render(
            "Confirm your email address",
            [f"Hi {user.full_name}, welcome to AUREVIA!", "Please confirm your email to sign in."],
            ("Verify email", url),
        ),
    )


async def verify_email(session: AsyncSession, token: str) -> User:
    payload = decode_token(token, "verify_email")
    if payload is None:
        raise AppError("INVALID_TOKEN", "This verification link is invalid or has expired.")
    user = await session.get(User, uuid.UUID(payload["sub"]))
    if user is None:
        raise AppError("INVALID_TOKEN", "This verification link is invalid or has expired.")
    user.email_verified = True
    return user


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.email == email.lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Incorrect email or password.", 401)
    if user.status != UserStatus.ACTIVE:
        raise AppError("ACCOUNT_SUSPENDED", "This account has been suspended.", 403)
    settings = get_settings()
    if (user.role == Role.ADMIN or user.is_super_admin) and settings.super_admin_configured:
        if not is_authorized_super_admin(user):
            raise AppError(
                "SUPER_ADMIN_EXCLUSIVE",
                "This administrative account is disabled under exclusive Super Admin policy.",
                403,
            )
        if settings.google_enabled:
            raise AppError(
                "GOOGLE_AUTH_REQUIRED",
                "Super Admin must sign in with Google.",
                403,
            )
    if not user.email_verified:
        raise AppError(
            "EMAIL_NOT_VERIFIED",
            "Please verify your email first. We can send a new link.",
            403,
        )
    user.last_login_at = datetime.now(UTC)
    return user


async def issue_tokens(
    session: AsyncSession,
    user: User,
    user_agent: str | None = None,
    *,
    auth_at: datetime | None = None,
    amr: str = "local",
) -> tuple[str, str]:
    """Returns (access_token, raw_refresh_token)."""
    raw, token_hash = new_refresh_token()
    effective_auth_at = auth_at or datetime.now(UTC)
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days),
            auth_at=effective_auth_at,
            user_agent=(user_agent or "")[:300],
        )
    )
    return create_access_token(
        user.id, user.role.value, auth_at=effective_auth_at, amr=amr
    ), raw


async def revoke_all_refresh_tokens(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Hard-revoke every active or in-grace refresh token for a user."""
    now = datetime.now(UTC)
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            (RefreshToken.revoked_at.is_(None))
            | (RefreshToken.revoked_at > _hard_revoked_at(now)),
        )
        .values(revoked_at=_hard_revoked_at(now))
    )


async def rotate_refresh(
    session: AsyncSession, raw: str | None, user_agent: str | None = None
) -> tuple[User, str, str]:
    if not raw:
        raise AppError("UNAUTHORIZED", "Session expired. Please sign in again.", 401)
    record = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)).with_for_update()
    )
    now = datetime.now(UTC)
    if record is None or record.expires_at < now:
        raise AppError("UNAUTHORIZED", "Session expired. Please sign in again.", 401)
    in_grace = record.revoked_at is not None and now - record.revoked_at < timedelta(
        seconds=REUSE_GRACE_SECONDS
    )
    if record.revoked_at is not None and not in_grace:
        # Re-use of a rotated token: assume theft, revoke every session of this user.
        await revoke_all_refresh_tokens(session, record.user_id)
        await session.commit()
        raise AppError("UNAUTHORIZED", "Session expired. Please sign in again.", 401)
    user = await session.get(User, record.user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        raise AppError("UNAUTHORIZED", "Session expired. Please sign in again.", 401)
    if user.role == Role.ADMIN and not is_authorized_super_admin(user):
        await revoke_all_refresh_tokens(session, user.id)
        await session.commit()
        raise AppError("UNAUTHORIZED", "Session expired. Please sign in again.", 401)
    # Within the grace window, allow at most one replay before hard-revoking the token.
    record.revoked_at = _hard_revoked_at(now) if in_grace else now
    access, new_raw = await issue_tokens(
        session,
        user,
        user_agent,
        auth_at=record.auth_at or record.created_at,
        amr="refresh",
    )
    return user, access, new_raw


async def revoke_refresh(session: AsyncSession, raw: str | None) -> None:
    if not raw:
        return
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw))
        .values(revoked_at=_hard_revoked_at(datetime.now(UTC)))
    )


async def send_password_reset(session: AsyncSession, email: str) -> None:
    user = await session.scalar(select(User).where(User.email == email.lower()))
    if user is None or user.status != UserStatus.ACTIVE:
        return  # don't reveal whether the email exists
    token = create_purpose_token(user.id, f"reset:{_pwd_fingerprint(user)}", RESET_MINUTES)
    url = f"{get_settings().app_base_url}/reset-password?token={token}"
    await send_email(
        user.email,
        "Reset your password",
        render(
            "Reset your password",
            [
                f"Hi {user.full_name}, we received a request to reset your password.",
                "This link is valid for 30 minutes. If you didn't ask for this, ignore this email.",
            ],
            ("Choose a new password", url),
        ),
    )


async def reset_password(session: AsyncSession, token: str, new_password: str) -> User:
    try:
        unverified = pyjwt.decode(token, options={"verify_signature": False})
    except pyjwt.PyJWTError:
        unverified = {}
    purpose = str(unverified.get("type", ""))
    payload = decode_token(token, purpose) if purpose.startswith("reset:") else None
    if payload is None:
        raise AppError("INVALID_TOKEN", "This reset link is invalid or has expired.")
    user = await session.get(User, uuid.UUID(payload["sub"]))
    if user is None or purpose != f"reset:{_pwd_fingerprint(user)}":
        raise AppError("INVALID_TOKEN", "This reset link is invalid or has already been used.")
    user.password_hash = hash_password(new_password)
    user.email_verified = True  # they proved access to the inbox
    await revoke_all_refresh_tokens(session, user.id)
    return user


async def load_me(session: AsyncSession, user: User) -> dict[str, object]:
    me = MeOut.model_validate(user)
    if user.role == Role.HOTEL:
        hotel = await session.scalar(select(Hotel).where(Hotel.owner_user_id == user.id))
        if hotel:
            me.hotel = HotelSummary.model_validate(hotel)
    return me.model_dump()
