"""Auth dependencies: who is calling, and are they allowed."""

import ipaddress
import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AppError, ForbiddenError
from app.core.security import decode_token
from app.models import Hotel, User
from app.models.enums import Role, UserStatus

_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def _user_from_token(session: AsyncSession, token: str | None) -> User | None:
    if not token:
        return None
    payload = decode_token(token, "access")
    if payload is None:
        return None
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        return None
    user = await session.get(User, user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        return None
    return user


async def optional_user(
    session: SessionDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User | None:
    return await _user_from_token(session, creds.credentials if creds else None)


async def current_user(
    session: SessionDep,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    user = await _user_from_token(session, creds.credentials if creds else None)
    if user is None:
        raise AppError("UNAUTHORIZED", "Please sign in to continue.", 401)
    return user


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]


def require_role(*roles: Role) -> Callable[[User], Awaitable[User]]:
    async def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ForbiddenError("You don't have access to this area.")
        return user

    return checker


GuestUser = Annotated[User, Depends(require_role(Role.GUEST))]
HotelUser = Annotated[User, Depends(require_role(Role.HOTEL))]
AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]


async def current_hotel(user: HotelUser, session: SessionDep) -> Hotel:
    """The hotel owned by the signed-in hotel user (any status: onboarding needs drafts)."""
    hotel = await session.scalar(select(Hotel).where(Hotel.owner_user_id == user.id))
    if hotel is None:
        raise ForbiddenError("No hotel is linked to this account.")
    return hotel


CurrentHotel = Annotated[Hotel, Depends(current_hotel)]


def _is_trusted_proxy(host: str) -> bool:
    trusted = get_settings().trusted_proxy_networks
    if not trusted:
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(addr in net for net in trusted)


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if peer == "unknown" or not _is_trusted_proxy(peer):
        return peer
    forwarded = request.headers.get("x-forwarded-for")
    if not forwarded:
        return peer
    # Walk right-to-left past trusted proxies; attacker-prepended left hops are ignored.
    for raw_hop in reversed(forwarded.split(",")):
        hop = raw_hop.strip()
        if not hop:
            continue
        try:
            ipaddress.ip_address(hop)
        except ValueError:
            return peer
        if not _is_trusted_proxy(hop):
            return hop
    return peer
