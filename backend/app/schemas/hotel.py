import itertools
import uuid
from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    AddonUnit,
    BedType,
    ChildChargeType,
    HotelStatus,
    HousekeepingStatus,
    MealPlan,
    PropertyType,
    RoomCategory,
    RoomStatus,
    RoomView,
)
from app.schemas.common import ORMModel

# ----------------------------------------------------------------- reference


class AmenityOut(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    category: str
    icon: str | None


class CancellationPolicyOut(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    description: str
    rules: list[dict[str, Any]]
    is_refundable: bool


class PhotoOut(ORMModel):
    id: uuid.UUID
    url: str
    caption: str | None
    sort_order: int
    room_type_id: uuid.UUID | None


# ----------------------------------------------------------------- hotel profile


class HotelProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=5000)
    star_category: int = Field(ge=1, le=5)
    property_type: PropertyType
    address_line: str = Field(max_length=300)
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(default="", max_length=80)
    pincode: str = Field(default="", max_length=10)
    contact_phone: str | None = Field(default=None, max_length=20)
    contact_email: str | None = Field(default=None, max_length=320)
    check_in_time: time = time(14, 0)
    check_out_time: time = time(11, 0)
    policies: dict[str, str] = Field(default_factory=dict)
    couple_friendly: bool = False
    local_id_accepted: bool = True
    pet_friendly: bool = False
    accessible: bool = False
    gstin: str | None = Field(default=None, max_length=15)
    registration_number: str | None = Field(default=None, max_length=60)
    weekend_multiplier_pct: int = Field(default=100, ge=50, le=300)


class LocationIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class AmenitiesIn(BaseModel):
    amenity_ids: list[uuid.UUID]


class PaymentSettingsIn(BaseModel):
    pay_at_hotel_enabled: bool = False
    part_pay_enabled: bool = False
    part_pay_pct: int = Field(default=25, ge=10, le=90)
    bank_details: dict[str, str] = Field(default_factory=dict)


class HotelManageOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str
    star_category: int
    property_type: PropertyType
    address_line: str
    city: str
    state: str
    pincode: str
    lat: float | None = None
    lng: float | None = None
    contact_phone: str | None
    contact_email: str | None
    check_in_time: time
    check_out_time: time
    policies: dict[str, Any]
    couple_friendly: bool
    local_id_accepted: bool
    pet_friendly: bool
    accessible: bool
    gstin: str | None
    registration_number: str | None
    status: HotelStatus
    rejection_reason: str | None
    weekend_multiplier_pct: int
    pay_at_hotel_enabled: bool
    part_pay_enabled: bool
    part_pay_pct: int
    bank_details: dict[str, Any]
    commission_pct: float | None
    rating_avg: float
    rating_count: int
    amenities: list[AmenityOut]
    photos: list[PhotoOut]


class DocumentOut(ORMModel):
    id: uuid.UUID
    doc_type: str
    file_name: str
    verified: bool
    created_at: datetime


# ----------------------------------------------------------------- inventory


class FloorBandIn(BaseModel):
    code: str = Field(min_length=1, max_length=20, pattern=r"^[a-z0-9_]+$")
    label: str = Field(min_length=1, max_length=60)
    min_floor: int = Field(ge=0, le=200)
    max_floor: int = Field(ge=0, le=200)
    multiplier_pct: int = Field(default=100, ge=50, le=300)

    @model_validator(mode="after")
    def _range(self) -> "FloorBandIn":
        if self.max_floor < self.min_floor:
            raise ValueError("max_floor must be >= min_floor")
        return self


class FloorBandsIn(BaseModel):
    bands: list[FloorBandIn] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def _no_overlap(self) -> "FloorBandsIn":
        spans = sorted((b.min_floor, b.max_floor) for b in self.bands)
        for (_, hi), (lo2, _) in itertools.pairwise(spans):
            if lo2 <= hi:
                raise ValueError("Floor bands must not overlap")
        if len({b.code for b in self.bands}) != len(self.bands):
            raise ValueError("Floor band codes must be unique")
        return self


class FloorBandOut(FloorBandIn, ORMModel):
    id: uuid.UUID


class RoomTypeIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    category: RoomCategory
    description: str = Field(default="", max_length=2000)
    size_sqft: int | None = Field(default=None, ge=50, le=10000)
    bed_type: BedType
    max_adults: int = Field(ge=1, le=12)
    max_children: int = Field(ge=0, le=8)
    max_occupancy: int = Field(ge=1, le=16)
    extra_beds_allowed: int = Field(default=0, ge=0, le=4)
    base_price: int = Field(ge=10000, description="paise per night")
    extra_adult_price: int = Field(default=0, ge=0)
    extra_bed_price: int = Field(default=0, ge=0)
    is_active: bool = True
    amenity_ids: list[uuid.UUID] = Field(default_factory=list)


class RatePlanIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    meal_plan: MealPlan
    refundable: bool = True
    cancellation_policy_id: uuid.UUID
    meal_price_per_person: int = Field(default=0, ge=0)
    discount_pct: int = Field(default=0, ge=0, le=60)
    is_active: bool = True


class RatePlanOut(ORMModel):
    id: uuid.UUID
    room_type_id: uuid.UUID
    name: str
    meal_plan: MealPlan
    refundable: bool
    cancellation_policy_id: uuid.UUID
    meal_price_per_person: int
    discount_pct: int
    is_active: bool
    cancellation_policy: CancellationPolicyOut


class RoomTypeOut(ORMModel):
    id: uuid.UUID
    name: str
    category: RoomCategory
    description: str
    size_sqft: int | None
    bed_type: BedType
    max_adults: int
    max_children: int
    max_occupancy: int
    extra_beds_allowed: int
    base_price: int
    extra_adult_price: int
    extra_bed_price: int
    is_active: bool
    amenities: list[AmenityOut]
    rate_plans: list[RatePlanOut]
    photos: list[PhotoOut] = Field(default_factory=list)
    room_count: int = 0


class RoomIn(BaseModel):
    room_type_id: uuid.UUID
    room_number: str = Field(min_length=1, max_length=20)
    floor: int = Field(ge=0, le=200)
    view: RoomView = RoomView.NONE
    smoking: bool = False
    accessible: bool = False
    status: RoomStatus = RoomStatus.ACTIVE


class RoomUpdate(BaseModel):
    room_type_id: uuid.UUID | None = None
    view: RoomView | None = None
    smoking: bool | None = None
    accessible: bool | None = None
    status: RoomStatus | None = None
    housekeeping_status: HousekeepingStatus | None = None


class BulkRoomsIn(BaseModel):
    room_type_id: uuid.UUID
    floor_from: int = Field(ge=0, le=200)
    floor_to: int = Field(ge=0, le=200)
    number_from: int = Field(ge=1, le=99)
    number_to: int = Field(ge=1, le=99)
    view: RoomView = RoomView.NONE

    @model_validator(mode="after")
    def _ranges(self) -> "BulkRoomsIn":
        if self.floor_to < self.floor_from or self.number_to < self.number_from:
            raise ValueError("Ranges must go from low to high")
        if (self.floor_to - self.floor_from + 1) * (self.number_to - self.number_from + 1) > 500:
            raise ValueError("At most 500 rooms at once")
        return self


class RoomOut(ORMModel):
    id: uuid.UUID
    room_type_id: uuid.UUID
    room_number: str
    floor: int
    view: RoomView
    smoking: bool
    accessible: bool
    status: RoomStatus
    housekeeping_status: HousekeepingStatus


class AddonIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=300)
    pricing_unit: AddonUnit
    price: int = Field(ge=0)
    is_active: bool = True


class AddonOut(AddonIn, ORMModel):
    id: uuid.UUID


class ChildPolicyIn(BaseModel):
    age_from: int = Field(ge=0, le=17)
    age_to: int = Field(ge=0, le=17)
    charge_type: ChildChargeType
    price: int = Field(default=0, ge=0)


class ChildPoliciesIn(BaseModel):
    rules: list[ChildPolicyIn] = Field(min_length=1, max_length=6)


class ChildPolicyOut(ChildPolicyIn, ORMModel):
    id: uuid.UUID


class SeasonRuleIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    start_date: date
    end_date: date
    multiplier_pct: int = Field(ge=50, le=400)

    @model_validator(mode="after")
    def _dates(self) -> "SeasonRuleIn":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class SeasonRuleOut(SeasonRuleIn, ORMModel):
    id: uuid.UUID


class OnboardingStatus(BaseModel):
    status: HotelStatus
    checklist: dict[str, bool]
    can_submit: bool
    rejection_reason: str | None


class PhotoOrderIn(BaseModel):
    photo_ids: list[uuid.UUID]


class DealIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    discount_pct: int = Field(ge=1, le=50)
    min_days_ahead: int | None = Field(default=None, ge=1, le=365)
    max_days_ahead: int | None = Field(default=None, ge=0, le=60)
    min_nights: int | None = Field(default=None, ge=2, le=30)
    stay_from: date | None = None
    stay_to: date | None = None

    @model_validator(mode="after")
    def _consistent(self) -> "DealIn":
        if (
            self.min_days_ahead is not None
            and self.max_days_ahead is not None
            and self.min_days_ahead > self.max_days_ahead
        ):
            raise ValueError("min_days_ahead can't be more than max_days_ahead")
        if self.stay_from and self.stay_to and self.stay_to < self.stay_from:
            raise ValueError("stay_to must be on or after stay_from")
        return self
