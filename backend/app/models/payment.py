import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, str_enum
from app.models.enums import (
    DiscountType,
    PaymentPurpose,
    PaymentStatus,
    PayoutStatus,
    RefundStatus,
)


class Payment(UUIDPk, Timestamps, Base):
    __tablename__ = "payments"

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    purpose: Mapped[PaymentPurpose] = mapped_column(
        str_enum(PaymentPurpose), default=PaymentPurpose.BOOKING
    )
    razorpay_order_id: Mapped[str] = mapped_column(String(64), unique=True)
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    amount: Mapped[int] = mapped_column(Integer)  # paise
    method: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus), default=PaymentStatus.CREATED
    )
    error: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict[str, Any]] = mapped_column(default=dict)


class Refund(UUIDPk, Timestamps, Base):
    __tablename__ = "refunds"

    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id"), index=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    razorpay_refund_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(200))
    status: Mapped[RefundStatus] = mapped_column(
        str_enum(RefundStatus), default=RefundStatus.PENDING
    )
    initiated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    error: Mapped[str | None] = mapped_column(Text)


class WebhookEvent(UUIDPk, Timestamps, Base):
    __tablename__ = "webhook_events"

    event_id: Mapped[str] = mapped_column(String(80), unique=True)
    event_type: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LedgerEntry(UUIDPk, Timestamps, Base):
    __tablename__ = "ledger_entries"

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), index=True)
    hotel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hotels.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # booking / refund / extra
    gross: Mapped[int] = mapped_column(Integer)
    commission: Mapped[int] = mapped_column(Integer)
    tax: Mapped[int] = mapped_column(Integer)
    net_to_hotel: Mapped[int] = mapped_column(Integer)
    payout_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("payouts.id"))


class Payout(UUIDPk, Timestamps, Base):
    __tablename__ = "payouts"

    hotel_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hotels.id"), index=True)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    amount: Mapped[int] = mapped_column(Integer)
    status: Mapped[PayoutStatus] = mapped_column(
        str_enum(PayoutStatus), default=PayoutStatus.PENDING
    )
    reference: Mapped[str | None] = mapped_column(String(80))


class Coupon(UUIDPk, Timestamps, Base):
    __tablename__ = "coupons"

    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    description: Mapped[str] = mapped_column(String(200), default="")
    discount_type: Mapped[DiscountType] = mapped_column(str_enum(DiscountType))
    value: Mapped[int] = mapped_column(Integer)  # paise for flat, percent for percent
    max_discount: Mapped[int | None] = mapped_column(Integer)
    min_amount: Mapped[int] = mapped_column(Integer, default=0)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    usage_limit: Mapped[int | None] = mapped_column(Integer)
    per_user_limit: Mapped[int] = mapped_column(Integer, default=1)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    hotel_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hotels.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class CouponRedemption(UUIDPk, Timestamps, Base):
    __tablename__ = "coupon_redemptions"

    coupon_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("coupons.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id"), unique=True)
    amount: Mapped[int] = mapped_column(Integer)
