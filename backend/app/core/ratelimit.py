"""Fixed-window rate limiting on Redis."""

from redis.asyncio import Redis

from app.core.errors import AppError


async def hit(redis: Redis, key: str, limit: int, window_seconds: int) -> int:
    """Count one hit; returns the count in the current window."""
    full_key = f"rl:{key}"
    count = int(await redis.incr(full_key))
    if count == 1:
        await redis.expire(full_key, window_seconds)
    return count


async def enforce(redis: Redis, key: str, limit: int, window_seconds: int, message: str) -> None:
    count = await hit(redis, key, limit, window_seconds)
    if count > limit:
        ttl = await redis.ttl(f"rl:{key}")
        raise AppError(
            "TOO_MANY_REQUESTS",
            message,
            429,
            details={"retry_after_seconds": max(int(ttl), 1)},
        )


async def reset(redis: Redis, key: str) -> None:
    await redis.delete(f"rl:{key}")
