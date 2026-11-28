"""Shared async Redis client."""

from fastapi import Request
from redis.asyncio import Redis


def create_redis(redis_url: str) -> Redis:
    client: Redis = Redis.from_url(redis_url, decode_responses=True)
    return client


def get_redis(request: Request) -> Redis:
    client: Redis = request.app.state.redis
    return client
