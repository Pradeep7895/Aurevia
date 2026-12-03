"""Async SQLAlchemy engine, session dependency, and cloud Postgres DSN normalization."""

import ssl
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def asyncpg_url_and_args(database_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize Neon/Supabase/Render Postgres URLs for SQLAlchemy + asyncpg.

    Converts `postgres://` / `postgresql://` -> `postgresql+asyncpg://`, strips query
    parameters not supported by asyncpg (`channel_binding`, `sslmode`), and maps
    `sslmode` to `connect_args['ssl']`.
    """
    if database_url.startswith("postgres://"):
        database_url = "postgresql+asyncpg://" + database_url[len("postgres://") :]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+asyncpg://" + database_url[len("postgresql://") :]

    parts = urlsplit(database_url)
    params = dict(parse_qsl(parts.query, keep_blank_values=True))
    connect_args: dict[str, Any] = {}

    sslmode = params.pop("sslmode", "").lower()
    params.pop("channel_binding", None)
    if sslmode == "disable":
        connect_args["ssl"] = False
    elif sslmode in ("require", "verify-ca"):
        connect_args["ssl"] = "require"
    elif sslmode == "verify-full":
        connect_args["ssl"] = ssl.create_default_context()

    cleaned = urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment)
    )
    return cleaned, connect_args


def psycopg_dsn(database_url: str) -> str:
    """Normalize a Postgres URL for psycopg / AsyncPostgresSaver."""
    if database_url.startswith("postgresql+asyncpg://"):
        return "postgresql://" + database_url[len("postgresql+asyncpg://") :]
    if database_url.startswith("postgres://"):
        return "postgresql://" + database_url[len("postgres://") :]
    return database_url


def create_engine(database_url: str) -> AsyncEngine:
    url, connect_args = asyncpg_url_and_args(database_url)
    return create_async_engine(url, pool_pre_ping=True, connect_args=connect_args)


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


def get_engine(request: Request) -> AsyncEngine:
    engine: AsyncEngine = request.app.state.engine
    return engine


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, rolled back on error."""
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
