"""Enqueue background jobs on the ARQ worker (or run inline when enabled on free-tier hosts)."""

import asyncio
import logging
from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)
_pool: ArqRedis | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None
_bg_tasks: set[asyncio.Task[Any]] = set()


def set_inline_sessionmaker(sessionmaker: async_sessionmaker[AsyncSession]) -> None:
    """Register the app sessionmaker for optional inline job execution."""
    global _sessionmaker
    _sessionmaker = sessionmaker


async def _get_pool() -> ArqRedis:
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    return _pool


async def _run_inline(job: str, args: tuple[Any, ...], defer_seconds: int | None) -> None:
    if _sessionmaker is None:
        return
    if defer_seconds and defer_seconds > 0:
        await asyncio.sleep(defer_seconds)
    try:
        from app.workers import jobs

        fn = getattr(jobs, job, None)
        if fn is None and job == "refresh_review_summaries":  # lives with the agent, not in jobs
            from app.agent.summaries import refresh_review_summaries

            fn = refresh_review_summaries
        if fn is None:
            return
        await fn({"sessionmaker": _sessionmaker}, *args)
    except Exception as exc:  # noqa: BLE001 - background email/job failure must not crash API
        logger.warning("Inline background job %s failed: %s", job, exc)


async def enqueue(job: str, *args: Any, defer_seconds: int | None = None) -> None:
    settings = get_settings()
    if settings.app_env == "test":
        return
    if settings.enable_inline_worker and _sessionmaker is not None:
        task = asyncio.create_task(_run_inline(job, args, defer_seconds))
        _bg_tasks.add(task)
        task.add_done_callback(_bg_tasks.discard)
        return
    try:
        pool = await _get_pool()
        await pool.enqueue_job(job, *args, _defer_by=defer_seconds)
    except Exception as exc:  # noqa: BLE001 - a missing worker must not break bookings
        logger.warning("Could not enqueue %s: %s", job, exc)
