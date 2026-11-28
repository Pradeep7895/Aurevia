import uuid
from datetime import date, time
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Timestamps, UUIDPk, str_enum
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

hotel_amenities = Table(
    "hotel_amenities",
    Base.metadata,
    Column("hotel_id", ForeignKey("hotels.id", ondelete="CASCADE"), primary_key=True),
    Column("amenity_id", ForeignKey("amenities.id", ondelete="CASCADE"), primary_key=True),
)

room_type_amenities = Table(
    "room_type_amenities",
    Base.metadata,
    Column("room_type_id", ForeignKey("room_types.id", ondelete="CASCADE"), primary_key=True),
    Column("amenity_id", ForeignKey("amenities.id", ondelete="CASCADE"), primary_key=True),
)


class Amenity(UUIDPk, Base):
    __tablename__ = "amenities"

    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(40))  # general, room, food, wellness, ...
    icon: Mapped[str | None] = mapped_column(String(40))


class CancellationPolicy(UUIDPk, Timestamps, Base):
    __tablename__ = "cancellation_policies"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    # [{"hours_before": 24, "refund_pct": 100}, {"hours_before": 0, "refund_pct": 0}]
    rules: Mapped[list[Any]] = mapped_column(default=list)
    is_refundable: Mapped[bool] = mapped_column(Boolean, default=True)


class Hotel(UUIDPk, Timestamps, Base):
    __tablename__ = "hotels"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    name: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    star_category: Mapped[int] = mapped_column(Integer, default=3)
    property_type: Mapped[PropertyType] = mapped_column(
        str_enum(PropertyType), default=PropertyType.HOTEL
    )
    address_line: Mapped[str] = mapped_column(String(300), default="")
    city: Mapped[str] = mapped_column(String(80), default="", index=True)
    state: Mapped[str] = mapped_column(String(80), default="")
    pincode: Mapped[str] = mapped_column(String(10), default="")
    location: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    check_in_time: Mapped[time] = mapped_column(Time, default=time(14, 0))
    check_out_time: Mapped[time] = mapped_column(Time, default=time(11, 0))
    # {"couple": "...", "child": "...", "pet": "...", "id_proof": "...", "smoking": "..."}
    policies: Mapped[dict[str, Any]] = mapped_column(default=dict)
    couple_friendly: Mapped[bool] = mapped_column(Boolean, default=False)
    local_id_accepted: Mapped[bool] = mapped_column(Boolean, default=True)
    pet_friendly: Mapped[bool] = mapped_column(Boolean, default=False)
    accessible: Mapped[bool] = mapped_column(Boolean, default=False)
    gstin: Mapped[str | None] = mapped_column(String(15))
    registration_number: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[HotelStatus] = mapped_column(
        str_enum(HotelStatus), default=HotelStatus.DRAFT, index=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    featured: Mapped[bool] = mapped_column(Boolean, default=False)
    commission_pct: Mapped[float | None] = mapped_column(Numeric(5, 2))
    weekend_multiplier_pct: Mapped[int] = mapped_column(Integer, default=100)
    # payment options
    pay_at_hotel_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    part_pay_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    part_pay_pct: Mapped[int] = mapped_column(Integer, default=25)
    # ratings (denormalised; recomputed on each review)
    rating_avg: Mapped[float] = mapped_column(Float, default=0)
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    bayesian_score: Mapped[float] = mapped_column(Float, default=0, index=True)
    sub_ratings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    ai_review_summary: Mapped[dict[str, Any] | None] = mapped_column()
    bank_details: Mapped[dict[str, Any]] = mapped_column(default=dict)

    amenities: Mapped[list[Amenity]] = relationship(secondary=hotel_amenities, lazy="selectin")
    photos: Mapped[list["HotelPhoto"]] = relationship(
        back_populates="hotel",
        order_by="HotelPhoto.sort_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    __table_args__ = (Index("ix_hotels_location", "location", postgresql_using="gist"),)


class HotelDocument(UUIDPk, Timestamps, Base):
    __tablename__ = "hotel_documents"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    doc_type: Mapped[str] = mapped_column(String(40))  # gst, licence, id_proof, other
    file_url: Mapped[str] = mapped_column(String(500))
    file_name: Mapped[str] = mapped_column(String(200))
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class HotelPhoto(UUIDPk, Timestamps, Base):
    __tablename__ = "hotel_photos"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    room_type_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("room_types.id", ondelete="CASCADE")
    )
    url: Mapped[str] = mapped_column(String(500))
    caption: Mapped[str | None] = mapped_column(String(200))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    hotel: Mapped[Hotel] = relationship(back_populates="photos")


class Landmark(UUIDPk, Base):
    __tablename__ = "landmarks"

    city: Mapped[str] = mapped_column(String(80), index=True)
    name: Mapped[str] = mapped_column(String(150))
    kind: Mapped[str] = mapped_column(String(40))  # airport, railway, centre, beach, ...
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False)
    )


class FloorBand(UUIDPk, Base):
    __tablename__ = "floor_bands"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(20))  # lower / middle / upper / custom
    label: Mapped[str] = mapped_column(String(60))
    min_floor: Mapped[int] = mapped_column(Integer)
    max_floor: Mapped[int] = mapped_column(Integer)
    multiplier_pct: Mapped[int] = mapped_column(Integer, default=100)  # 110 = x1.10

    __table_args__ = (UniqueConstraint("hotel_id", "code"),)


class RoomType(UUIDPk, Timestamps, Base):
    __tablename__ = "room_types"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[RoomCategory] = mapped_column(str_enum(RoomCategory))
    description: Mapped[str] = mapped_column(Text, default="")
    size_sqft: Mapped[int | None] = mapped_column(Integer)
    bed_type: Mapped[BedType] = mapped_column(str_enum(BedType), default=BedType.QUEEN)
    max_adults: Mapped[int] = mapped_column(Integer, default=2)
    max_children: Mapped[int] = mapped_column(Integer, default=1)
    max_occupancy: Mapped[int] = mapped_column(Integer, default=3)
    extra_beds_allowed: Mapped[int] = mapped_column(Integer, default=0)
    base_price: Mapped[int] = mapped_column(Integer)  # paise per night
    extra_adult_price: Mapped[int] = mapped_column(Integer, default=0)  # paise per night
    extra_bed_price: Mapped[int] = mapped_column(Integer, default=0)  # paise per night
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    amenities: Mapped[list[Amenity]] = relationship(secondary=room_type_amenities, lazy="selectin")
    rate_plans: Mapped[list["RatePlan"]] = relationship(
        back_populates="room_type", cascade="all, delete-orphan", lazy="selectin"
    )
    photos: Mapped[list[HotelPhoto]] = relationship(
        order_by="HotelPhoto.sort_order", lazy="selectin", viewonly=True
    )


class Room(UUIDPk, Timestamps, Base):
    __tablename__ = "rooms"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    room_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("room_types.id", ondelete="CASCADE"), index=True
    )
    room_number: Mapped[str] = mapped_column(String(20))
    floor: Mapped[int] = mapped_column(Integer)
    view: Mapped[RoomView] = mapped_column(str_enum(RoomView), default=RoomView.NONE)
    smoking: Mapped[bool] = mapped_column(Boolean, default=False)
    accessible: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[RoomStatus] = mapped_column(str_enum(RoomStatus), default=RoomStatus.ACTIVE)
    housekeeping_status: Mapped[HousekeepingStatus] = mapped_column(
        str_enum(HousekeepingStatus), default=HousekeepingStatus.CLEAN
    )

    __table_args__ = (UniqueConstraint("hotel_id", "room_number"),)


class RatePlan(UUIDPk, Timestamps, Base):
    __tablename__ = "rate_plans"

    room_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("room_types.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    meal_plan: Mapped[MealPlan] = mapped_column(str_enum(MealPlan, 8))
    refundable: Mapped[bool] = mapped_column(Boolean, default=True)
    cancellation_policy_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cancellation_policies.id")
    )
    meal_price_per_person: Mapped[int] = mapped_column(Integer, default=0)  # paise / night
    discount_pct: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    room_type: Mapped[RoomType] = relationship(back_populates="rate_plans")
    cancellation_policy: Mapped[CancellationPolicy] = relationship(lazy="joined")


class RateOverride(UUIDPk, Base):
    __tablename__ = "rate_overrides"

    room_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("room_types.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    price: Mapped[int | None] = mapped_column(Integer)  # paise; None = keep base price
    min_stay: Mapped[int | None] = mapped_column(Integer)
    closed: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (UniqueConstraint("room_type_id", "date"),)


class SeasonRule(UUIDPk, Base):
    __tablename__ = "season_rules"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)  # inclusive
    multiplier_pct: Mapped[int] = mapped_column(Integer, default=100)


class ChildPolicy(UUIDPk, Base):
    __tablename__ = "child_policies"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    age_from: Mapped[int] = mapped_column(Integer)
    age_to: Mapped[int] = mapped_column(Integer)  # inclusive
    charge_type: Mapped[ChildChargeType] = mapped_column(str_enum(ChildChargeType))
    price: Mapped[int] = mapped_column(Integer, default=0)  # paise / night for CHILD


class Addon(UUIDPk, Timestamps, Base):
    __tablename__ = "addons"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(300), default="")
    pricing_unit: Mapped[AddonUnit] = mapped_column(str_enum(AddonUnit))
    price: Mapped[int] = mapped_column(Integer)  # paise
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
