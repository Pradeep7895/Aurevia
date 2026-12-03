"""Per-request context handed to the agent through the LangGraph config (never to the model)."""

import uuid
from dataclasses import dataclass
from typing import Any

from langchain_core.runnables import RunnableConfig
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.enums import Role


@dataclass
class AgentContext:
    sessionmaker: async_sessionmaker[AsyncSession]
    thread_id: str
    user_id: uuid.UUID | None = None
    user_name: str | None = None
    user_role: Role | None = None
    hotel_id: uuid.UUID | None = None
    hotel_name: str | None = None
    email_verified: bool = False
    lat: float | None = None
    lng: float | None = None

    @property
    def signed_in(self) -> bool:
        return self.user_id is not None

    @property
    def is_hotel_manager(self) -> bool:
        return self.user_role == Role.HOTEL

    @property
    def is_super_admin(self) -> bool:
        return self.user_role == Role.ADMIN


def get_ctx(config: RunnableConfig | dict[str, Any]) -> AgentContext:
    ctx = (config.get("configurable") or {}).get("ctx")
    if not isinstance(ctx, AgentContext):
        raise RuntimeError("Agent context missing from config")
    return ctx
