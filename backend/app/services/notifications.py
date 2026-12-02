"""In-app notifications (+ email via the worker for booking events, see workers/jobs.py)."""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Hotel, Notification, User
from app.models.enums import Role, UserStatus


def notify(
    session: AsyncSession,
    user_id: uuid.UUID,
    type_: str,
    title: str,
    body: str = "",
    data: dict[str, Any] | None = None,
) -> None:
    session.add(Notification(user_id=user_id, type=type_, title=title, body=body, data=data or {}))


async def notify_admins(
    session: AsyncSession,
    type_: str,
    title: str,
    body: str = "",
    data: dict[str, Any] | None = None,
) -> None:
    stmt = select(User.id).where(User.role == Role.ADMIN, User.status == UserStatus.ACTIVE)
    if get_settings().super_admin_configured:
        stmt = stmt.where(User.is_super_admin.is_(True))
    admin_ids = (await session.scalars(stmt)).all()
    for admin_id in admin_ids:
        notify(session, admin_id, type_, title, body, data)


async def notify_hotel(
    session: AsyncSession,
    hotel_id: uuid.UUID,
    type_: str,
    title: str,
    body: str = "",
    data: dict[str, Any] | None = None,
) -> None:
    owner_id = await session.scalar(select(Hotel.owner_user_id).where(Hotel.id == hotel_id))
    if owner_id:
        notify(session, owner_id, type_, title, body, data)
