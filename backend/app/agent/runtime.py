"""Process-wide agent runtime: Postgres checkpointer + compiled graphs (signed-in / anonymous)."""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from psycopg_pool import AsyncConnectionPool

from app.agent.admin_tools import ADMIN_TOOLS
from app.agent.context import AgentContext
from app.agent.graph import build_graph
from app.agent.llm import get_llm
from app.agent.manager_tools import MANAGER_TOOLS
from app.agent.tools import ALL_TOOLS, PUBLIC_TOOLS
from app.core.config import get_settings
from app.core.db import psycopg_dsn

_lock = asyncio.Lock()
_pool: AsyncConnectionPool | None = None
_checkpointer: BaseCheckpointSaver[Any] | None = None
_graphs: dict[str, CompiledStateGraph[Any, Any, Any, Any]] = {}

CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def mask_sensitive(text: str) -> str:
    """Never send card-like numbers to the model or store them in history."""
    return CARD_RE.sub("[card number removed]", text)


def _conninfo() -> str:
    return psycopg_dsn(get_settings().database_url)


async def get_checkpointer() -> BaseCheckpointSaver[Any]:
    global _pool, _checkpointer
    async with _lock:
        if _checkpointer is None:
            _pool = AsyncConnectionPool(
                _conninfo(),
                max_size=10,
                open=False,
                kwargs={"autocommit": True, "prepare_threshold": 0},
            )
            await _pool.open()
            saver = AsyncPostgresSaver(_pool)  # type: ignore[arg-type]
            await saver.setup()
            _checkpointer = saver
    return _checkpointer


async def get_graph(mode: str | bool) -> CompiledStateGraph[Any, Any, Any, Any]:
    key = ("guest" if mode else "public") if isinstance(mode, bool) else mode
    if key not in _graphs:
        checkpointer = await get_checkpointer()
        tools = (
            ADMIN_TOOLS
            if key == "admin"
            else MANAGER_TOOLS
            if key == "hotel"
            else ALL_TOOLS
            if key == "guest"
            else PUBLIC_TOOLS
        )
        _graphs[key] = build_graph(get_llm(), tools, checkpointer)
    return _graphs[key]


async def close() -> None:
    if _pool is not None:
        await _pool.close()


def sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def stream_run(
    graph: CompiledStateGraph[Any, Any, Any, Any],
    ctx: AgentContext,
    graph_input: Any,
) -> AsyncIterator[str]:
    """Run the graph and translate its stream into SSE events for the browser."""
    config: RunnableConfig = {
        "configurable": {"thread_id": ctx.thread_id, "ctx": ctx},
        "recursion_limit": 25,
    }
    seen_cards: set[str] = set()
    try:
        stream: AsyncIterator[tuple[str, Any]] = graph.astream(  # type: ignore[assignment]
            graph_input, config, stream_mode=["messages", "custom", "updates"]
        )
        async for mode, chunk in stream:
            if mode == "messages":
                message, meta = chunk
                if (
                    isinstance(message, AIMessageChunk)
                    and meta.get("langgraph_node") == "agent"
                    and isinstance(message.content, str)
                    and message.content
                ):
                    yield sse("token", {"text": message.content})
                elif isinstance(message, ToolMessage):
                    yield sse("tool_end", {"name": message.name})
                    card = message.artifact
                    if card:
                        key = json.dumps(card, sort_keys=True, default=str)[:400]
                        if key not in seen_cards:
                            seen_cards.add(key)
                            yield sse("ui", card)
            elif mode == "custom":
                if chunk.get("type") == "tool_status":
                    yield sse("tool_start", {"text": chunk["text"]})
                elif chunk.get("type") == "ui":
                    card = chunk["card"]
                    key = json.dumps(card, sort_keys=True, default=str)[:400]
                    if key not in seen_cards:
                        seen_cards.add(key)
                        yield sse("ui", card)
            elif mode == "updates" and "__interrupt__" in chunk:
                for item in chunk["__interrupt__"]:
                    yield sse("interrupt", item.value)
        yield sse("done", {})
    except Exception as exc:
        logging.getLogger(__name__).exception("Assistant run failed")
        message = (
            getattr(exc, "message", None) or "The assistant ran into a problem. Please try again."
        )
        yield sse("error", {"message": message})


def new_message_input(text: str) -> dict[str, Any]:
    return {"messages": [HumanMessage(mask_sensitive(text))]}


def resume_input(value: dict[str, Any]) -> Command[Any]:
    return Command(resume=value)


async def history(graph: CompiledStateGraph[Any, Any, Any, Any], thread_id: str) -> dict[str, Any]:
    """Messages (+ cards) of a thread for re-rendering the chat, and any pending interrupt."""
    state = await graph.aget_state({"configurable": {"thread_id": thread_id}})
    out: list[dict[str, Any]] = []
    for m in state.values.get("messages", []) if state.values else []:
        if isinstance(m, HumanMessage):
            out.append({"role": "user", "content": m.content})
        elif isinstance(m, AIMessage) and isinstance(m.content, str) and m.content.strip():
            out.append({"role": "assistant", "content": m.content})
        elif isinstance(m, ToolMessage) and m.artifact:
            out.append({"role": "card", "card": m.artifact})
    pending = [i.value for task in state.tasks for i in task.interrupts] if state.tasks else []
    return {"messages": out, "pending_interrupt": pending[0] if pending else None}
