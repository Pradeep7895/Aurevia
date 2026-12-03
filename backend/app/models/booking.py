import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import DATERANGE, ExcludeConstraint, Range
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk, str_enum
from app.models.enums import (
    BookingSource,
    BookingStatus,
    PaymentOption,
    RequestStatus,
    TravellerType,
)


class Booking(UUIDPk, Timestamps, Base):
    __tablename__ = "bookings"

    code: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    guest_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hotels.id"), index=True)
    check_in: Mapped[date] = mapped_column(Date, index=True)
    check_out: Mapped[date] = mapped_column(Date)
    nights: Mapped[int] = mapped_column(Integer)
    adults: Mapped[int] = mapped_column(Integer)
    children_ages: Mapped[list[Any]] = mapped_column(default=list)
    rooms_count: Mapped[int] = mapped_column(Integer, default=1)
    traveller_type: Mapped[TravellerType | None] = mapped_column(str_enum(TravellerType))
    status: Mapped[BookingStatus] = mapped_column(str_enum(BookingStatus), index=True)
    payment_option: Mapped[PaymentOption] = mapped_column(
        str_enum(PaymentOption), default=PaymentOption.FULL
    )
    source: Mapped[BookingSource] = mapped_column(
        str_enum(BookingSource), default=BookingSource.WEB
    )
    # money, all integer paise
    subtotal: Mapped[int] = mapped_column(Integer, default=0)
    discount: Mapped[int] = mapped_column(Integer, default=0)
    tax: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    amount_payable_now: Mapped[int] = mapped_column(Integer, default=0)
    amount_paid: Mapped[int] = mapped_column(Integer, default=0)
    amount_refunded: Mapped[int] = mapped_column(Integer, default=0)
    extra_charges: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    coupon_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("coupons.id"))
    # loyalty points taken from the guest for this booking (0 once given back)
    points_redeemed: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    price_breakdown: Mapped[dict[str, Any]] = mapped_column(default=dict)
    cancellation_policy: Mapped[dict[str, Any]] = mapped_column(default=dict)  # snapshot
    special_requests: Mapped[str | None] = mapped_column(Text)
    request_tags: Mapped[list[Any]] = mapped_column(default=list)
    guest_details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    gst_details: Mapped[dict[str, Any] | None] = mapped_column()
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    hold_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    id_verification: Mapped[dict[str, Any] | None] = mapped_column()
    review_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    reminder_sent: Mapped[bool] = mapped_column(Boolean, default=False)

    rooms: Mapped[list["BookingRoom"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", lazy="selectin"
    )
    addons: Mapped[list["BookingAddon"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        UniqueConstraint("guest_user_id", "idempotency_key"),
        Index("ix_bookings_hotel_check_in", "hotel_id", "check_in"),
    )


class BookingRoom(UUIDPk, Timestamps, Base):
    __tablename__ = "booking_rooms"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    room_type_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("room_types.id"))
    room_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rooms.id"), index=True)
    rate_plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rate_plans.id"))
    floor_band: Mapped[str | None] = mapped_column(String(20))
    floor_guaranteed: Mapped[bool] = mapped_column(Boolean, default=False)
    adults: Mapped[int] = mapped_column(Integer)
    children_ages: Mapped[list[Any]] = mapped_column(default=list)
    extra_beds: Mapped[int] = mapped_column(Integer, default=0)
    nightly_prices: Mapped[list[Any]] = mapped_column(default=list)
    subtotal: Mapped[int] = mapped_column(Integer, default=0)
    stay_range: Mapped[Range[date]] = mapped_column(DATERANGE)
    # true only while the room is actually occupied by this booking (confirmed .. checked out)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    booking: Mapped[Booking] = relationship(back_populates="rooms")

    __table_args__ = (
        # The database itself refuses two active bookings of one room on overlapping nights.
        ExcludeConstraint(
            ("room_id", "="),
            ("stay_range", "&&"),
            name="no_overlapping_room_bookings",
            using="gist",
            where=text("is_active"),
        ),
    )


class BookingAddon(UUIDPk, Base):
    __tablename__ = "booking_addons"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    addon_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("addons.id"))
    name: Mapped[str] = mapped_column(String(100))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    total: Mapped[int] = mapped_column(Integer)


class BookingEvent(UUIDPk, Timestamps, Base):
    __tablename__ = "booking_events"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(Text)


class RoomHold(UUIDPk, Timestamps, Base):
    __tablename__ = "room_holds"

    room_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"))
    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    stay_range: Mapped[Range[date]] = mapped_column(DATERANGE)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    released: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        Index("ix_room_holds_room_range", "room_id", "stay_range", postgresql_using="gist"),
    )


class FolioCharge(UUIDPk, Timestamps, Base):
    __tablename__ = "folio_charges"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), index=True
    )
    description: Mapped[str] = mapped_column(String(200))
    amount: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class HotelCancelRequest(UUIDPk, Timestamps, Base):
    __tablename__ = "hotel_cancel_requests"

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"))
    hotel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hotels.id"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus), default=RequestStatus.PENDING
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
