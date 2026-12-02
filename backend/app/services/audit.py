"""Tamper-evident audit logging with secret redaction and isolated failure persistence."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logging import request_id_var
from app.models import AuditLog

logger = logging.getLogger(__name__)

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "current_password",
        "new_password",
        "password_hash",
        "access_token",
        "refresh_token",
        "id_token",
        "token",
        "secret",
        "client_secret",
        "jwt_secret",
        "code",
        "code_verifier",
        "link_token",
        "authorization",
    }
)


def sanitize_audit_data(value: Any) -> Any:
    """Recursively strip sensitive secret/token/password fields before storing audit payloads."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if key_str.lower() in _SENSITIVE_KEYS:
                cleaned[key_str] = "[REDACTED]"
            else:
                cleaned[key_str] = sanitize_audit_data(v)
        return cleaned
    if isinstance(value, list):
        return [sanitize_audit_data(item) for item in value]
    return value


def _current_request_id(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit[:64]
    rid = request_id_var.get()
    if rid and rid != "-":
        return rid[:64]
    return None


def audit(
    session: AsyncSession,
    actor_id: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: Any = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip: str | None = None,
    *,
    outcome: str = "success",
    request_id: str | None = None,
) -> None:
    """Record a sensitive action. Added to the caller's transaction."""
    session.add(
        AuditLog(
            actor_user_id=actor_id,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            before=sanitize_audit_data(before) if before is not None else None,
            after=sanitize_audit_data(after) if after is not None else None,
            outcome=outcome[:20],
            request_id=_current_request_id(request_id),
            ip=ip,
        )
    )


async def audit_isolated(
    sessionmaker: async_sessionmaker[AsyncSession] | None,
    actor_id: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: Any = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip: str | None = None,
    *,
    outcome: str = "denied",
    request_id: str | None = None,
) -> None:
    """Persist security/auth failures independently so HTTP error rollbacks cannot erase them."""
    if sessionmaker is None:
        return
    try:
        async with sessionmaker() as isolated:
            audit(
                isolated,
                actor_id,
                action,
                entity,
                entity_id=entity_id,
                before=before,
                after=after,
                ip=ip,
                outcome=outcome,
                request_id=request_id,
            )
            await isolated.commit()
    except Exception as exc:  # noqa: BLE001 — audit fallback must not mask original auth error
        logger.warning("Failed to persist isolated audit log %s: %s", action, type(exc).__name__)
