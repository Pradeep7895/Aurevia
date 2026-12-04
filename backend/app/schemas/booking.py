import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import BookingSource, BookingStatus, PaymentOption, TravellerType
from app.schemas.common import ORMModel

MAX_NIGHTS = 30


class RoomSelection(BaseModel):
    room_type_id: uuid.UUID
    rate_plan_id: uuid.UUID
    floor_band: str | None = Field(default=None, max_length=20)  # None = no preference
    adults: int = Field(ge=1, le=12)
    children_ages: list[int] = Field(default_factory=list, max_length=8)

    @field_validator("children_ages")
    @classmethod
    def _ages(cls, v: list[int]) -> list[int]:
        if any(a < 0 or a > 17 for a in v):
            raise ValueError("Child ages must be between 0 and 17")
        return v


class AddonSelection(BaseModel):
    addon_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=20)


class StayDates(BaseModel):
    check_in: date
    check_out: date

    @model_validator(mode="after")
    def _dates(self) -> "StayDates":
        if self.check_out <= self.check_in:
            raise ValueError("Check-out must be after check-in")
        if (self.check_out - self.check_in).days > MAX_NIGHTS:
            raise ValueError(f"Stays are limited to {MAX_NIGHTS} nights")
        if self.check_in < date.today():
            raise ValueError("Check-in can't be in the past")
        return self


class QuoteRequest(StayDates):
    hotel_id: uuid.UUID
    rooms: list[RoomSelection] = Field(min_length=1, max_length=5)
    addons: list[AddonSelection] = Field(default_factory=list, max_length=20)
    coupon_code: str | None = Field(default=None, max_length=30)
    payment_option: PaymentOption = PaymentOption.FULL
    use_points: bool = False


class GuestDetails(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=10, max_length=20)
    other_guests: list[str] = Field(default_factory=list, max_length=20)


class GstDetails(BaseModel):
    gstin: str = Field(pattern=r"^[0-9]{2}[A-Z0-9]{13}$")
    company_name: str = Field(min_length=2, max_length=150)
    address: str = Field(default="", max_length=300)


class CheckoutRequest(QuoteRequest):
    guest: GuestDetails
    gst_details: GstDetails | None = None
    special_requests: str | None = Field(default=None, max_length=1000)
    request_tags: list[str] = Field(default_factory=list, max_length=10)
    traveller_type: TravellerType | None = None
    idempotency_key: str = Field(min_length=8, max_length=80)
    accept_policies: bool

    @field_validator("accept_policies")
    @classmethod
    def _accepted(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please accept the hotel and cancellation policies")
        return v


class RazorpayCheckout(BaseModel):
    key_id: str
    order_id: str
    amount: int
    currency: str
    name: str
    description: str
    prefill: dict[str, str]
    mock: bool = False


class CheckoutResponse(BaseModel):
    booking_code: str
    status: BookingStatus
    amount_payable_now: int
    total: int
    hold_expires_at: datetime | None
    razorpay: RazorpayCheckout | None


class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class BookingRoomOut(ORMModel):
    id: uuid.UUID
    room_type_id: uuid.UUID
    room_id: uuid.UUID | None
    rate_plan_id: uuid.UUID
    floor_band: str | None
    floor_guaranteed: bool
    adults: int
    children_ages: list[int]
    extra_beds: int
    nightly_prices: list[Any]
    subtotal: int
    room_type_name: str | None = None
    rate_plan_name: str | None = None
    meal_plan: str | None = None
    room_number: str | None = None
    floor: int | None = None


class BookingAddonOut(ORMModel):
    name: str
    quantity: int
    total: int


class BookingSummary(BaseModel):
    code: str
    status: BookingStatus
    hotel_id: uuid.UUID
    hotel_name: str
    hotel_slug: str
    hotel_city: str
    hotel_photo: str | None
    check_in: date
    check_out: date
    nights: int
    rooms_count: int
    adults: int
    children: int
    total: int
    amount_paid: int
    created_at: datetime
    can_review: bool = False
    reviewed: bool = False


class BookingDetail(BookingSummary):
    id: uuid.UUID
    payment_option: PaymentOption
    source: BookingSource
    subtotal: int
    discount: int
    tax: int
    amount_payable_now: int
    amount_refunded: int
    extra_charges: int
    price_breakdown: dict[str, Any]
    cancellation_policy: dict[str, Any]
    special_requests: str | None
    request_tags: list[str]
    guest_details: dict[str, Any]
    gst_details: dict[str, Any] | None
    traveller_type: TravellerType | None
    hold_expires_at: datetime | None
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    checked_in_at: datetime | None
    checked_out_at: datetime | None
    rooms: list[BookingRoomOut]
    addons: list[BookingAddonOut]
    hotel: dict[str, Any]
    payments: list[dict[str, Any]]
    refunds: list[dict[str, Any]]
    events: list[dict[str, Any]]
    folio: list[dict[str, Any]] = Field(default_factory=list)


class CancelPreview(BaseModel):
    can_cancel: bool
    reason: str | None = None
    refund_amount: int
    amount_paid: int
    rule: dict[str, Any] | None
    policy_name: str | None


class CancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
