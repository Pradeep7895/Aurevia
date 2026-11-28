"""All enums used by models, schemas and services. Stored as VARCHAR (non-native enums)."""

from enum import StrEnum


class Role(StrEnum):
    GUEST = "guest"
    HOTEL = "hotel"
    ADMIN = "admin"


class UserStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class HotelStatus(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class PropertyType(StrEnum):
    HOTEL = "hotel"
    RESORT = "resort"
    HOMESTAY = "homestay"
    HOSTEL = "hostel"
    VILLA = "villa"
    APARTMENT = "apartment"


class RoomCategory(StrEnum):
    STANDARD = "standard"
    SUPERIOR = "superior"
    DELUXE = "deluxe"
    PREMIUM = "premium"
    FAMILY = "family"
    JUNIOR_SUITE = "junior_suite"
    SUITE = "suite"
    PRESIDENTIAL = "presidential"
    DORMITORY = "dormitory"


class BedType(StrEnum):
    KING = "king"
    QUEEN = "queen"
    TWIN = "twin"
    SINGLE = "single"
    BUNK = "bunk"


class RoomView(StrEnum):
    NONE = "none"
    CITY = "city"
    GARDEN = "garden"
    POOL = "pool"
    SEA = "sea"
    MOUNTAIN = "mountain"


class RoomStatus(StrEnum):
    ACTIVE = "active"
    MAINTENANCE = "maintenance"
    BLOCKED = "blocked"


class HousekeepingStatus(StrEnum):
    CLEAN = "clean"
    DIRTY = "dirty"
    INSPECTED = "inspected"
    OUT_OF_ORDER = "out_of_order"


class MealPlan(StrEnum):
    EP = "EP"  # room only
    CP = "CP"  # breakfast
    MAP = "MAP"  # breakfast + one meal
    AP = "AP"  # all meals


class ChildChargeType(StrEnum):
    FREE = "free"
    CHILD = "child"
    ADULT = "adult"


class AddonUnit(StrEnum):
    PER_STAY = "per_stay"
    PER_NIGHT = "per_night"
    PER_PERSON = "per_person"
    PER_PERSON_NIGHT = "per_person_night"


class TravellerType(StrEnum):
    SOLO = "solo"
    COUPLE = "couple"
    FAMILY = "family"
    GROUP = "group"
    BUSINESS = "business"


class BookingStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    CHECKED_OUT = "checked_out"
    COMPLETED = "completed"
    CANCELLED_BY_GUEST = "cancelled_by_guest"
    CANCELLED_BY_HOTEL = "cancelled_by_hotel"
    NO_SHOW = "no_show"
    EXPIRED = "expired"
    FAILED = "failed"


# Statuses in which the booking's rooms are occupied (booking_rooms.is_active = true).
OCCUPYING_STATUSES = frozenset({BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN})

CANCELLED_STATUSES = frozenset(
    {
        BookingStatus.CANCELLED_BY_GUEST,
        BookingStatus.CANCELLED_BY_HOTEL,
        BookingStatus.EXPIRED,
        BookingStatus.FAILED,
        BookingStatus.NO_SHOW,
    }
)


class PaymentOption(StrEnum):
    FULL = "full"
    PART = "part"
    PAY_AT_HOTEL = "pay_at_hotel"


class BookingSource(StrEnum):
    WEB = "web"
    CHATBOT = "chatbot"


class PaymentStatus(StrEnum):
    CREATED = "created"
    CAPTURED = "captured"
    FAILED = "failed"


class PaymentPurpose(StrEnum):
    BOOKING = "booking"
    MODIFICATION = "modification"
    BALANCE = "balance"


class RefundStatus(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


class DiscountType(StrEnum):
    FLAT = "flat"
    PERCENT = "percent"


class ReviewStatus(StrEnum):
    PUBLISHED = "published"
    HIDDEN = "hidden"


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class PayoutStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
