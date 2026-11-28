import uuid
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk, str_enum
from app.models.enums import RequestStatus, ReviewStatus, TravellerType

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2


class Review(UUIDPk, Timestamps, Base):
    __tablename__ = "reviews"

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), unique=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hotels.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    overall: Mapped[int] = mapped_column(SmallInteger)
    cleanliness: Mapped[int] = mapped_column(SmallInteger)
    location: Mapped[int] = mapped_column(SmallInteger)
    staff: Mapped[int] = mapped_column(SmallInteger)
    comfort: Mapped[int] = mapped_column(SmallInteger)
    value: Mapped[int] = mapped_column(SmallInteger)
    food: Mapped[int | None] = mapped_column(SmallInteger)
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    traveller_type: Mapped[TravellerType | None] = mapped_column(str_enum(TravellerType))
    status: Mapped[ReviewStatus] = mapped_column(
        str_enum(ReviewStatus), default=ReviewStatus.PUBLISHED, index=True
    )
    helpful_count: Mapped[int] = mapped_column(Integer, default=0)
    embedding: Mapped[Any | None] = mapped_column(Vector(EMBEDDING_DIM))

    photos: Mapped[list["ReviewPhoto"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    reply: Mapped["ReviewReply | None"] = relationship(
        cascade="all, delete-orphan", lazy="selectin", uselist=False
    )


class ReviewPhoto(UUIDPk, Base):
    __tablename__ = "review_photos"

    review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reviews.id", ondelete="CASCADE"), index=True
    )
    url: Mapped[str] = mapped_column(String(500))


class ReviewReply(UUIDPk, Timestamps, Base):
    __tablename__ = "review_replies"

    review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reviews.id", ondelete="CASCADE"), unique=True
    )
    body: Mapped[str] = mapped_column(Text)


class ReviewReport(UUIDPk, Timestamps, Base):
    __tablename__ = "review_reports"

    review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reviews.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(300))
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus), default=RequestStatus.PENDING
    )

    __table_args__ = (UniqueConstraint("review_id", "user_id"),)


class ReviewHelpful(UUIDPk, Base):
    __tablename__ = "review_helpful"

    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    __table_args__ = (UniqueConstraint("review_id", "user_id"),)
