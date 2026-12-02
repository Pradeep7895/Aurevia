import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DDL, DateTime, ForeignKey, String, Text, UniqueConstraint, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Wishlist(UUIDPk, Timestamps, Base):
    __tablename__ = "wishlists"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    hotel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hotels.id", ondelete="CASCADE"))

    __table_args__ = (UniqueConstraint("user_id", "hotel_id"),)


class Notification(UUIDPk, Timestamps, Base):
    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict[str, Any]] = mapped_column(default=dict)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChatThread(UUIDPk, Timestamps, Base):
    __tablename__ = "chat_threads"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(150), default="New chat")
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserMemory(UUIDPk, Timestamps, Base):
    __tablename__ = "user_memories"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(60))
    value: Mapped[str] = mapped_column(String(300))

    __table_args__ = (UniqueConstraint("user_id", "key"),)


class AuditLog(UUIDPk, Timestamps, Base):
    __tablename__ = "audit_logs"

    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    before: Mapped[dict[str, Any] | None] = mapped_column()
    after: Mapped[dict[str, Any] | None] = mapped_column()
    outcome: Mapped[str] = mapped_column(String(20), default="success", server_default="success")
    request_id: Mapped[str | None] = mapped_column(String(64), index=True)
    ip: Mapped[str | None] = mapped_column(String(64))


for _ddl_sql in (
    """
    CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
    RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        RAISE EXCEPTION 'audit_logs is append-only; UPDATE and DELETE are forbidden';
    END;
    $$
    """,
    "DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs",
    """
    CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_log_mutation()
    """,
):
    event.listen(
        AuditLog.__table__,
        "after_create",
        DDL(_ddl_sql).execute_if(dialect="postgresql"),  # type: ignore[no-untyped-call]
    )


class Setting(Timestamps, Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
