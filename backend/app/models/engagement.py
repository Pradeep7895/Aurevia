"""Hotel Q&A and hotel-run deals."""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class HotelQuestion(UUIDPk, Timestamps, Base):
    """A guest's public question on a hotel page, answered by the hotel."""

    __tablename__ = "hotel_questions"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False)


class HotelDeal(UUIDPk, Timestamps, Base):
    """An automatic % discount the hotel runs. Every condition that is set must hold."""

    __tablename__ = "hotel_deals"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    discount_pct: Mapped[int] = mapped_column(Integer)
    min_days_ahead: Mapped[int | None] = mapped_column(Integer)  # early bird
    max_days_ahead: Mapped[int | None] = mapped_column(Integer)  # last minute
    min_nights: Mapped[int | None] = mapped_column(Integer)  # long stay
    stay_from: Mapped[date | None] = mapped_column(Date)  # check-in window, inclusive
    stay_to: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
