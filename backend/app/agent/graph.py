"""LangGraph agent: agent <-> tools loop with human confirmation (interrupts) inside tools."""

import logging
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, SystemMessage, trim_messages
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from sqlalchemy import select

from app.agent.context import get_ctx
from app.agent.prompts import system_prompt
from app.core.errors import AppError
from app.models import UserMemory

logger = logging.getLogger(__name__)
MAX_HISTORY_MESSAGES = 40


def tool_error(exc: Exception) -> str:
    """Turn expected errors into a message the model can act on."""
    if isinstance(exc, AppError):
        return f"Error: {exc.message}"
    logger.exception("Tool failed", exc_info=exc)
    return "Error: that didn't work. Apologise briefly and suggest trying again."


async def _memories(config: RunnableConfig) -> dict[str, str]:
    ctx = get_ctx(config)
    if not ctx.signed_in:
        return {}
    async with ctx.sessionmaker() as session:
        rows = (
            await session.scalars(select(UserMemory).where(UserMemory.user_id == ctx.user_id))
        ).all()
    return {r.key: r.value for r in rows}


def build_graph(
    llm: BaseChatModel, tools: list[BaseTool], checkpointer: BaseCheckpointSaver[Any] | None
) -> CompiledStateGraph[Any, Any, Any, Any]:
    model = llm.bind_tools(tools)

    async def agent(state: MessagesState, config: RunnableConfig) -> dict[str, list[BaseMessage]]:
        ctx = get_ctx(config)
        history = trim_messages(
            state["messages"],
            strategy="last",
            token_counter=len,
            max_tokens=MAX_HISTORY_MESSAGES,
            start_on="human",
            include_system=False,
            allow_partial=False,
        )
        prompt = [SystemMessage(system_prompt(ctx, await _memories(config))), *history]
        response = await model.ainvoke(prompt, config)
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools, handle_tool_errors=tool_error))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer)
