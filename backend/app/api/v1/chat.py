"""AI assistant: chat threads and streaming (Server-Sent Events) runs."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import select

from app.agent import runtime
from app.agent.context import AgentContext
from app.agent.llm import assistant_available
from app.core import ratelimit
from app.core.deps import OptionalUser, SessionDep, client_ip
from app.core.errors import AppError, NotFoundError
from app.core.redis import get_redis
from app.models import ChatThread, User

router = APIRouter(prefix="/chat", tags=["assistant"])
RedisDep = Annotated[Redis, Depends(get_redis)]


class Location(BaseModel):
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class MessageIn(Location):
    content: str = Field(min_length=1, max_length=2000)


class ResumeIn(Location):
    result: str = Field(pattern="^(paid|cancelled|confirm|decline)$")


@router.get("/status")
async def status() -> dict[str, bool]:
    return {"available": assistant_available()}


async def _thread(session: SessionDep, thread_id: uuid.UUID, user: User | None) -> ChatThread:
    thread = await session.get(ChatThread, thread_id)
    if thread is None:
        raise NotFoundError("Chat not found")
    if thread.user_id is not None and (user is None or thread.user_id != user.id):
        raise NotFoundError("Chat not found")
    if thread.user_id is None and user is not None:
        thread.user_id = user.id  # claim an anonymous chat after signing in
        await session.commit()
    return thread


@router.post("/threads", status_code=201)
async def create_thread(
    request: Request, session: SessionDep, redis: RedisDep, user: OptionalUser
) -> dict[str, str]:
    key = f"chat_thread:{user.id if user else client_ip(request)}"
    await ratelimit.enforce(
        redis, key, 20, 300, "Too many chat sessions created. Wait a moment."
    )
    thread = ChatThread(user_id=user.id if user else None)
    session.add(thread)
    await session.commit()
    return {"id": str(thread.id)}


@router.get("/threads")
async def list_threads(session: SessionDep, user: OptionalUser) -> list[dict[str, Any]]:
    if user is None:
        return []
    rows = (
        await session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user.id)
            .order_by(ChatThread.last_message_at.desc().nulls_last(), ChatThread.created_at.desc())
            .limit(30)
        )
    ).all()
    return [
        {
            "id": str(t.id),
            "title": t.title,
            "last_message_at": t.last_message_at.isoformat() if t.last_message_at else None,
        }
        for t in rows
    ]


@router.get("/threads/{thread_id}")
async def get_thread(
    thread_id: uuid.UUID, session: SessionDep, user: OptionalUser
) -> dict[str, Any]:
    thread = await _thread(session, thread_id, user)
    if not assistant_available():
        return {
            "id": str(thread.id),
            "title": thread.title,
            "messages": [],
            "pending_interrupt": None,
        }
    graph = await runtime.get_graph(user is not None)
    return {
        "id": str(thread.id),
        "title": thread.title,
        **await runtime.history(graph, str(thread.id)),
    }


@router.delete("/threads/{thread_id}")
async def delete_thread(
    thread_id: uuid.UUID, session: SessionDep, user: OptionalUser
) -> dict[str, str]:
    thread = await _thread(session, thread_id, user)
    await session.delete(thread)
    await session.commit()
    if assistant_available():
        checkpointer = await runtime.get_checkpointer()
        await checkpointer.adelete_thread(str(thread_id))
    return {"status": "deleted"}


async def _limit(redis: Redis, request: Request, user: User | None) -> None:
    key = f"chat:{user.id if user else client_ip(request)}"
    await ratelimit.enforce(redis, key, 20, 60, "You're sending messages too fast. Wait a moment.")


def _context(
    request: Request, thread: ChatThread, user: User | None, loc: Location
) -> AgentContext:
    return AgentContext(
        sessionmaker=request.app.state.sessionmaker,
        thread_id=str(thread.id),
        user_id=user.id if user else None,
        user_name=user.full_name if user else None,
        email_verified=bool(user and user.email_verified),
        lat=loc.lat,
        lng=loc.lng,
    )


def _stream(gen: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/threads/{thread_id}/messages")
async def send_message(
    thread_id: uuid.UUID,
    data: MessageIn,
    request: Request,
    session: SessionDep,
    redis: RedisDep,
    user: OptionalUser,
) -> StreamingResponse:
    if not assistant_available():
        raise AppError("ASSISTANT_UNAVAILABLE", "The assistant isn't configured yet.", 503)
    thread = await _thread(session, thread_id, user)
    await _limit(redis, request, user)
    if thread.title == "New chat":
        thread.title = runtime.mask_sensitive(data.content)[:60]
    thread.last_message_at = datetime.now(UTC)
    await session.commit()
    graph = await runtime.get_graph(user is not None)
    ctx = _context(request, thread, user, data)
    return _stream(runtime.stream_run(graph, ctx, runtime.new_message_input(data.content)))


@router.post("/threads/{thread_id}/resume")
async def resume(
    thread_id: uuid.UUID,
    data: ResumeIn,
    request: Request,
    session: SessionDep,
    redis: RedisDep,
    user: OptionalUser,
) -> StreamingResponse:
    if not assistant_available():
        raise AppError("ASSISTANT_UNAVAILABLE", "The assistant isn't configured yet.", 503)
    thread = await _thread(session, thread_id, user)
    await _limit(redis, request, user)
    graph = await runtime.get_graph(user is not None)
    ctx = _context(request, thread, user, data)
    return _stream(runtime.stream_run(graph, ctx, runtime.resume_input({"result": data.result})))
