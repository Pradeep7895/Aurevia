"""ARQ background worker.

Run with:  arq app.workers.worker.WorkerSettings
Cron times are UTC (IST = UTC+5:30).
"""

import logging
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.db import create_engine, create_sessionmaker
from app.core.logging import setup_logging
from app.workers import jobs

logger = logging.getLogger(__name__)
settings = get_settings()


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(settings.log_level)
    ctx["engine"] = create_engine(settings.database_url)
    ctx["sessionmaker"] = create_sessionmaker(ctx["engine"])
    logger.info("Worker started")


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["engine"].dispose()
    logger.info("Worker stopped")


def _agent_jobs() -> list[Any]:
    try:
        from app.agent.summaries import refresh_review_summaries

        return [refresh_review_summaries]
    except ImportError:  # pragma: no cover - agent deps missing
        return []


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    functions: ClassVar[list[Any]] = [jobs.send_booking_email, *_agent_jobs()]
    cron_jobs: ClassVar[list[Any]] = [
        cron(jobs.expire_holds, second=0),  # every minute
        cron(jobs.complete_stays, minute={5, 35}),
        cron(jobs.review_requests, minute=15),  # hourly
        cron(jobs.reconcile_payments, minute=45),  # hourly
        cron(jobs.checkin_reminders, hour=4, minute=30),  # 10:00 IST
        cron(jobs.hotel_morning_summary, hour=2, minute=30),  # 08:00 IST
        cron(jobs.notify_no_show_candidates, hour=7, minute=0),  # 12:30 IST
        cron(jobs.admin_digest, hour=3, minute=30),  # 09:00 IST
        *([cron(job, hour={1, 13}, minute=0) for job in _agent_jobs()]),
    ]
    on_startup = startup
    on_shutdown = shutdown
