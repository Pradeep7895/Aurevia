"""Dependency health checks used by /health."""

import logging

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

REQUIRED_EXTENSIONS = ("postgis", "vector", "btree_gist")


async def check_db(engine: AsyncEngine) -> str:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return "ok"
    except Exception as exc:  # noqa: BLE001 - health check must never raise
        logger.warning("DB health check failed: %s", exc)
        return "error"


async def check_db_extensions(engine: AsyncEngine) -> dict[str, bool]:
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT extname FROM pg_extension"))
            installed = {r[0] for r in rows}
        return {ext: ext in installed for ext in REQUIRED_EXTENSIONS}
    except Exception:  # noqa: BLE001
        return {ext: False for ext in REQUIRED_EXTENSIONS}


async def check_redis(client: Redis) -> str:
    try:
        await client.ping()
        return "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Redis health check failed: %s", exc)
        return "error"
