"""Exclusive Super Admin provisioning, verification, and controlled recovery."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Notification, RefreshToken, User
from app.models.enums import Role, UserStatus
from app.services.audit import audit
from app.services.email import render, send_email

logger = logging.getLogger(__name__)

_REVOCATION_BACKDATE = timedelta(seconds=21)


@dataclass(slots=True)
class ProvisionResult:
    user: User
    created: bool
    promoted: bool
    demoted_admins: int
    sub_pinned: bool


def is_authorized_super_admin(user: User) -> bool:
    """Validate whether `user` is the exclusive authorized Super Admin.

    When `AUREVIA_SUPER_ADMIN_EMAIL` / `AUREVIA_SUPER_ADMIN_GOOGLE_SUB` is configured,
    only the provisioned `is_super_admin=True` row matching that identity passes.
    When unconfigured (isolated unit/integration test defaults), any active `Role.ADMIN`
    passes unless another user explicitly holds `is_super_admin=True`.
    """
    if user.role != Role.ADMIN or user.status != UserStatus.ACTIVE:
        return False
    settings = get_settings()
    if not settings.super_admin_configured:
        return True
    if not bool(getattr(user, "is_super_admin", False)):
        return False
    cfg_email = settings.normalized_super_admin_email
    if cfg_email and user.email.lower() != cfg_email:
        return False
    cfg_sub = settings.normalized_super_admin_sub
    return not (cfg_sub and user.google_sub != cfg_sub)


def can_bind_super_admin_google_sub(user: User, google_email: str, google_sub: str) -> bool:
    """Return True only when a CLI-provisioned Super Admin is completing initial Google binding."""
    settings = get_settings()
    if (
        not bool(getattr(user, "is_super_admin", False))
        or user.role != Role.ADMIN
        or user.status != UserStatus.ACTIVE
        or user.google_sub is not None
        or user.password_hash is not None
    ):
        return False
    cfg_email = settings.normalized_super_admin_email
    if not cfg_email or user.email.lower() != cfg_email or google_email.lower() != cfg_email:
        return False
    cfg_sub = settings.normalized_super_admin_sub
    return not (cfg_sub and google_sub != cfg_sub)


async def _revoke_tokens(session: AsyncSession, user_id: object) -> None:
    cutoff = datetime.now(UTC) - _REVOCATION_BACKDATE
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            (RefreshToken.revoked_at.is_(None)) | (RefreshToken.revoked_at > cutoff),
        )
        .values(revoked_at=cutoff)
    )


def _validate_email_format(raw: str) -> str:
    email = raw.strip().lower()
    if not email or "@" not in email or any(c.isspace() for c in email):
        raise AppError("INVALID_SUPER_ADMIN_EMAIL", "Provide a valid email address.", 400)
    return email


async def provision_super_admin(
    session: AsyncSession,
    *,
    email: str | None = None,
    google_sub: str | None = None,
    full_name: str = "AUREVIA Super Admin",
    demote_other_admins: bool = False,
    actor_ip: str = "cli",
) -> ProvisionResult:
    """Trusted backend-only provisioning of the single exclusive Super Admin account."""
    settings = get_settings()
    target_email = _validate_email_format(email or settings.normalized_super_admin_email)
    raw_sub = google_sub if google_sub is not None else settings.normalized_super_admin_sub
    target_sub: str | None = raw_sub.strip() or None

    existing_admins = (
        await session.scalars(
            select(User)
            .where((User.is_super_admin.is_(True)) | (User.role == Role.ADMIN))
            .with_for_update()
        )
    ).all()

    demoted_count = 0
    for admin_row in existing_admins:
        if admin_row.email.lower() == target_email:
            continue
        if not demote_other_admins:
            raise AppError(
                "SUPER_ADMIN_ALREADY_EXISTS",
                f"Another admin account exists ({admin_row.email}). Re-run with "
                "--demote-other-admins to revoke it and enforce exclusivity.",
                409,
            )
        prev_role = admin_row.role.value
        prev_super = admin_row.is_super_admin
        admin_row.role = Role.GUEST
        admin_row.is_super_admin = False
        await _revoke_tokens(session, admin_row.id)
        audit(
            session,
            None,
            "super_admin.other_admins_demoted",
            "user",
            admin_row.id,
            before={"role": prev_role, "is_super_admin": prev_super},
            after={"role": Role.GUEST.value, "is_super_admin": False},
            ip=actor_ip,
        )
        demoted_count += 1

    await session.flush()

    target = await session.scalar(
        select(User).where(User.email == target_email).with_for_update()
    )
    if target is None:
        if target_sub:
            sub_owner = await session.scalar(select(User).where(User.google_sub == target_sub))
            if sub_owner is not None:
                raise AppError(
                    "GOOGLE_ACCOUNT_CONFLICT",
                    "Configured Google sub already belongs to another user.",
                    409,
                )
        user = User(
            email=target_email,
            full_name=full_name.strip()[:120] or "AUREVIA Super Admin",
            role=Role.ADMIN,
            is_super_admin=True,
            status=UserStatus.ACTIVE,
            email_verified=True,
            auth_provider="google",
            google_sub=target_sub,
            password_hash=None,
        )
        session.add(user)
        await session.flush()
        audit(
            session,
            user.id,
            "super_admin.provisioned",
            "user",
            user.id,
            before=None,
            after={
                "email": user.email,
                "role": user.role.value,
                "is_super_admin": True,
                "sub_pinned": bool(target_sub),
            },
            ip=actor_ip,
        )
        return ProvisionResult(
            user=user,
            created=True,
            promoted=True,
            demoted_admins=demoted_count,
            sub_pinned=bool(target_sub),
        )

    if target.status != UserStatus.ACTIVE:
        raise AppError(
            "ACCOUNT_SUSPENDED",
            "Target Super Admin account is suspended; activate explicitly before provisioning.",
            403,
        )
    if target_sub:
        if target.google_sub is not None and target.google_sub != target_sub:
            raise AppError(
                "GOOGLE_ACCOUNT_CONFLICT",
                "Target user is already bound to a different Google sub. Use `recover` to rotate.",
                409,
            )
        sub_owner = await session.scalar(
            select(User).where(User.google_sub == target_sub, User.id != target.id)
        )
        if sub_owner is not None:
            raise AppError(
                "GOOGLE_ACCOUNT_CONFLICT",
                "Configured Google sub already belongs to another user.",
                409,
            )

    before = {
        "role": target.role.value,
        "is_super_admin": target.is_super_admin,
        "sub_pinned": bool(target.google_sub),
    }
    promoted = target.role != Role.ADMIN or not target.is_super_admin
    target.role = Role.ADMIN
    target.is_super_admin = True
    target.email_verified = True
    if target_sub:
        target.google_sub = target_sub
        target.auth_provider = "both" if target.password_hash else "google"
    elif not target.password_hash:
        target.auth_provider = "google"

    if promoted:
        await _revoke_tokens(session, target.id)

    audit(
        session,
        target.id,
        "super_admin.provisioned",
        "user",
        target.id,
        before=before,
        after={
            "email": target.email,
            "role": target.role.value,
            "is_super_admin": True,
            "sub_pinned": bool(target.google_sub),
        },
        ip=actor_ip,
    )
    return ProvisionResult(
        user=target,
        created=False,
        promoted=promoted,
        demoted_admins=demoted_count,
        sub_pinned=bool(target.google_sub),
    )


async def recover_super_admin(
    session: AsyncSession,
    *,
    new_email: str,
    new_google_sub: str | None = None,
    full_name: str = "AUREVIA Super Admin",
    reason: str = "Operator recovery",
    confirm: bool = False,
    actor_ip: str = "cli",
) -> ProvisionResult:
    """Controlled backend-only Super Admin recovery / Google identity rotation."""
    if not confirm:
        raise AppError(
            "CONFIRMATION_REQUIRED",
            "Super Admin recovery requires explicit confirmation (--confirm).",
            400,
        )
    target_email = _validate_email_format(new_email)
    target_sub = new_google_sub.strip() or None if new_google_sub is not None else None

    previous_admins = (
        await session.scalars(
            select(User)
            .where((User.is_super_admin.is_(True)) | (User.role == Role.ADMIN))
            .with_for_update()
        )
    ).all()

    previous_id = None
    for prev in previous_admins:
        await _revoke_tokens(session, prev.id)
        if prev.email.lower() == target_email:
            previous_id = prev.id
            # Clear prior google_sub so a compromised/lost Google account cannot sign back in
            prev.google_sub = target_sub
            prev.auth_provider = "both" if prev.password_hash else "google"
        else:
            prev.role = Role.GUEST
            prev.is_super_admin = False
            audit(
                session,
                None,
                "super_admin.recovered_previous_revoked",
                "user",
                prev.id,
                before={"email": prev.email, "role": Role.ADMIN.value, "is_super_admin": True},
                after={"role": Role.GUEST.value, "is_super_admin": False, "reason": reason},
                ip=actor_ip,
            )

    await session.flush()
    res = await provision_super_admin(
        session,
        email=target_email,
        google_sub=target_sub or "",
        full_name=full_name,
        demote_other_admins=True,
        actor_ip=actor_ip,
    )
    audit(
        session,
        res.user.id,
        "super_admin.recovered",
        "user",
        res.user.id,
        before={"same_user": previous_id == res.user.id},
        after={"email": res.user.email, "sub_pinned": res.sub_pinned, "reason": reason},
        ip=actor_ip,
    )
    return res


async def notify_suspicious_super_admin_attempt(
    sessionmaker: async_sessionmaker[AsyncSession] | None,
    *,
    reason: str,
    ip: str,
    attempted_email: str | None = None,
) -> None:
    """Alert the Super Admin user (in-app + email) when a suspicious admin login is blocked."""
    if sessionmaker is None:
        return
    try:
        async with sessionmaker() as alert_session:
            super_admin = await alert_session.scalar(
                select(User).where(
                    User.is_super_admin.is_(True), User.status == UserStatus.ACTIVE
                )
            )
            if super_admin is None:
                return
            detail = f"Reason: {reason}. Source IP: {ip}."
            if attempted_email:
                detail += f" Attempted email: {attempted_email}."
            alert_session.add(
                Notification(
                    user_id=super_admin.id,
                    type="security_alert",
                    title="Blocked suspicious Super Admin authentication attempt",
                    body=detail,
                    data={"reason": reason, "ip": ip},
                )
            )
            await alert_session.commit()
            target_email = super_admin.email
        await send_email(
            target_email,
            "AUREVIA Security Alert: Blocked Super Admin Login Attempt",
            render(
                "Blocked Super Admin Authentication Attempt",
                [
                    "A sign-in or privilege attempt targeting your Super Admin account "
                    "was blocked.",
                    detail,
                    "If this was not you, review your Google Account security and active sessions.",
                ],
            ),
        )
    except Exception as exc:  # noqa: BLE001 — alerting must not obscure the 403 security rejection
        logger.warning("Failed to dispatch security alert email: %s", type(exc).__name__)
