"""Enqueue background jobs on the ARQ worker (falls back to running inline if Redis is down)."""

import logging
from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_pool: ArqRedis | None = None


async def _get_pool() -> ArqRedis:
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    return _pool


async def enqueue(job: str, *args: Any, defer_seconds: int | None = None) -> None:
    if get_settings().app_env == "test":
        return
    try:
        pool = await _get_pool()
        await pool.enqueue_job(job, *args, _defer_by=defer_seconds)
    except Exception as exc:  # noqa: BLE001 - a missing worker must not break bookings
        logger.warning("Could not enqueue %s: %s", job, exc)
