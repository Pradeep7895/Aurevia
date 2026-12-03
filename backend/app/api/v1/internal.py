"""Secret-protected internal endpoints (e.g. external cron trigger on free-tier hosts)."""

import hmac
from typing import Annotated

from fastapi import APIRouter, Header, Request

from app.core.config import Settings, get_settings
from app.core.errors import AppError, NotFoundError
from app.workers import jobs

router = APIRouter(prefix="/internal", tags=["internal"])


@router.post("/cron/tick")
async def cron_tick(
    request: Request,
    x_cron_secret: Annotated[str | None, Header()] = None,
) -> dict[str, int]:
    """Run idempotent maintenance jobs (hold expiry, stay completion, reviews, reconciliation)."""
    settings: Settings = get_settings()
    if not settings.cron_secret:
        raise NotFoundError("Not found")
    if not x_cron_secret or not hmac.compare_digest(x_cron_secret, settings.cron_secret):
        raise AppError("FORBIDDEN", "Invalid cron secret.", 403)

    ctx = {"sessionmaker": request.app.state.sessionmaker}
    expired = await jobs.expire_holds(ctx)
    completed = await jobs.complete_stays(ctx)
    reviewed = await jobs.review_requests(ctx)
    reconciled = await jobs.reconcile_payments(ctx)
    return {
        "expired_holds": expired,
        "completed_stays": completed,
        "review_requests": reviewed,
        "reconciled_payments": reconciled,
    }
