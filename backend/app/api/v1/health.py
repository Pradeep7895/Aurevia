from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings, get_settings
from app.core.db import get_engine
from app.core.redis import get_redis
from app.services import health

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    env: str
    db: str
    redis: str
    extensions: dict[str, bool]


@router.get("/health", response_model=HealthResponse)
async def get_health(
    response: Response,
    engine: Annotated[AsyncEngine, Depends(get_engine)],
    redis: Annotated[Redis, Depends(get_redis)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    db_status = await health.check_db(engine)
    redis_status = await health.check_redis(redis)
    extensions = await health.check_db_extensions(engine) if db_status == "ok" else {}
    ok = db_status == "ok" and redis_status == "ok"
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if ok else "degraded",
        env=settings.app_env,
        db=db_status,
        redis=redis_status,
        extensions=extensions,
    )
