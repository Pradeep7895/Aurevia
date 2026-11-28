"""Integration fixtures: real Postgres (hms_test database) + Redis (db 15).

Run with RUN_INTEGRATION=1 and the docker compose infra up.
Everything (engine, app, client) lives on the test's own event loop.
"""

import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.core.config import Settings, get_settings
from app.core.db import create_sessionmaker
from app.main import create_app
from app.models import Base

pytestmark = pytest.mark.integration


def _test_db_url() -> str:
    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return explicit
    base = get_settings().database_url
    return base.rsplit("/", 1)[0] + "/hms_test"


def _test_redis_url() -> str:
    return get_settings().redis_url.rsplit("/", 1)[0] + "/15"


_schema_ready = False


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    global _schema_ready
    eng = create_async_engine(_test_db_url())
    async with eng.begin() as conn:
        if not _schema_ready:
            for ext in ("postgis", "vector", "btree_gist", "pgcrypto"):
                await conn.execute(text(f"CREATE EXTENSION IF NOT EXISTS {ext}"))
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
            _schema_ready = True
        else:
            names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
            await conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with create_sessionmaker(engine)() as s:
        yield s


@pytest_asyncio.fixture
async def redis() -> AsyncIterator[Redis]:
    client = Redis.from_url(_test_redis_url(), decode_responses=True)
    await client.flushdb()
    yield client
    await client.aclose()


@pytest_asyncio.fixture
async def app(engine: AsyncEngine, redis: Redis) -> FastAPI:
    application = create_app(Settings(app_env="test"))
    application.state.engine = engine
    application.state.sessionmaker = create_sessionmaker(engine)
    application.state.redis = redis
    return application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
