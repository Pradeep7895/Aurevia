"""Loads pricing context and room availability from the database.

A room is free for [check_in, check_out) when it is ACTIVE and has
  - no active booking_room overlapping those nights, and
  - no unexpired, unreleased hold overlapping those nights.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import and_, exists, func, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models import (
    BookingRoom,
    ChildPolicy,
    FloorBand,
    Hotel,
    RateOverride,
    RatePlan,
    Room,
    RoomHold,
    RoomType,
    SeasonRule,
)
from app.models.enums import RoomStatus
from app.services import platform_settings
from app.services.pricing import (
    ChildRule,
    Override,
    PlanInfo,
    RateContext,
    RoomCaps,
    Season,
)


@dataclass
class Band:
    code: str
    label: str
    min_floor: int
    max_floor: int
    multiplier_pct: int

    def contains(self, floor: int) -> bool:
        return self.min_floor <= floor <= self.max_floor


@dataclass
class HotelPricing:
    hotel: Hotel
    bands: list[Band]
    child_rules: list[ChildRule]
    seasons: list[Season]
    room_types: dict[uuid.UUID, RoomType]
    overrides: dict[uuid.UUID, dict[date, Override]] = field(default_factory=dict)
    gst_slabs: list[dict[str, object]] = field(default_factory=list)
    addon_gst_pct: int = 18

    def band_for_floor(self, floor: int) -> Band:
        for b in self.bands:
            if b.contains(floor):
                return b
        return Band("all", "Any floor", 0, 999, 100)

    def band(self, code: str | None) -> Band | None:
        return next((b for b in self.bands if b.code == code), None)

    def context(self, room_type_id: uuid.UUID) -> RateContext:
        return RateContext(
            weekend_pct=self.hotel.weekend_multiplier_pct,
            seasons=self.seasons,
            overrides=self.overrides.get(room_type_id, {}),
        )


def caps_of(rt: RoomType) -> RoomCaps:
    return RoomCaps(
        max_adults=rt.max_adults,
        max_children=rt.max_children,
        max_occupancy=rt.max_occupancy,
        extra_beds_allowed=rt.extra_beds_allowed,
        base_price=rt.base_price,
        extra_adult_price=rt.extra_adult_price,
        extra_bed_price=rt.extra_bed_price,
    )


def plan_of(plan: RatePlan) -> PlanInfo:
    return PlanInfo(
        meal_price_per_person=plan.meal_price_per_person, discount_pct=plan.discount_pct
    )


async def load_pricing(
    session: AsyncSession,
    hotel: Hotel,
    check_in: date | None = None,
    check_out: date | None = None,
    only_active: bool = True,
) -> HotelPricing:
    bands = [
        Band(b.code, b.label, b.min_floor, b.max_floor, b.multiplier_pct)
        for b in (
            await session.scalars(
                select(FloorBand)
                .where(FloorBand.hotel_id == hotel.id)
                .order_by(FloorBand.min_floor)
            )
        ).all()
    ]
    child_rules = [
        ChildRule(c.age_from, c.age_to, c.charge_type.value, c.price)
        for c in (
            await session.scalars(select(ChildPolicy).where(ChildPolicy.hotel_id == hotel.id))
        ).all()
    ]
    if not child_rules:
        child_rules = [
            ChildRule(r["age_from"], r["age_to"], r["charge_type"], r["price"])
            for r in await platform_settings.get_setting(session, "child_policy_defaults")
        ]
    seasons = [
        Season(s.start_date, s.end_date, s.multiplier_pct)
        for s in (
            await session.scalars(select(SeasonRule).where(SeasonRule.hotel_id == hotel.id))
        ).all()
    ]
    stmt = select(RoomType).where(RoomType.hotel_id == hotel.id)
    if only_active:
        stmt = stmt.where(RoomType.is_active.is_(True))
    room_types = {rt.id: rt for rt in (await session.scalars(stmt)).all()}
    overrides: dict[uuid.UUID, dict[date, Override]] = defaultdict(dict)
    if room_types and check_in and check_out:
        rows = await session.scalars(
            select(RateOverride).where(
                RateOverride.room_type_id.in_(room_types.keys()),
                RateOverride.date >= check_in,
                RateOverride.date < check_out,
            )
        )
        for o in rows:
            overrides[o.room_type_id][o.date] = Override(o.price, o.min_stay, o.closed)
    settings = await platform_settings.get_all(session)
    return HotelPricing(
        hotel=hotel,
        bands=bands,
        child_rules=child_rules,
        seasons=seasons,
        room_types=room_types,
        overrides=dict(overrides),
        gst_slabs=settings["gst_slabs"],
        addon_gst_pct=int(settings["addon_gst_pct"]),
    )


def _busy_conditions(check_in: date, check_out: date) -> list[ColumnElement[bool]]:
    stay = Range(check_in, check_out)
    now = datetime.now(UTC)
    booked = exists().where(
        BookingRoom.room_id == Room.id,
        BookingRoom.is_active.is_(True),
        BookingRoom.stay_range.op("&&")(stay),
    )
    held = exists().where(
        RoomHold.room_id == Room.id,
        RoomHold.released.is_(False),
        RoomHold.expires_at > now,
        RoomHold.stay_range.op("&&")(stay),
    )
    return [~booked, ~held]


@dataclass(frozen=True)
class FreeRoom:
    id: uuid.UUID
    room_type_id: uuid.UUID
    floor: int
    room_number: str


async def free_rooms(
    session: AsyncSession,
    hotel_ids: list[uuid.UUID],
    check_in: date,
    check_out: date,
    room_type_ids: list[uuid.UUID] | None = None,
    exclude_booking: uuid.UUID | None = None,
) -> dict[uuid.UUID, list[FreeRoom]]:
    """room_type_id -> free rooms (ordered by floor, number)."""
    if not hotel_ids:
        return {}
    conditions = _busy_conditions(check_in, check_out)
    if exclude_booking is not None:
        # when re-checking (or moving) our own booking, its own rooms and holds don't count
        stay = Range(check_in, check_out)
        conditions[0] = ~exists().where(
            BookingRoom.room_id == Room.id,
            BookingRoom.is_active.is_(True),
            BookingRoom.stay_range.op("&&")(stay),
            BookingRoom.booking_id != exclude_booking,
        )
        conditions[1] = ~exists().where(
            RoomHold.room_id == Room.id,
            RoomHold.released.is_(False),
            RoomHold.expires_at > datetime.now(UTC),
            RoomHold.stay_range.op("&&")(stay),
            RoomHold.booking_id != exclude_booking,
        )
    stmt = select(Room.id, Room.room_type_id, Room.floor, Room.room_number).where(
        Room.hotel_id.in_(hotel_ids), Room.status == RoomStatus.ACTIVE, and_(*conditions)
    )
    if room_type_ids:
        stmt = stmt.where(Room.room_type_id.in_(room_type_ids))
    stmt = stmt.order_by(Room.floor, Room.room_number)
    out: dict[uuid.UUID, list[FreeRoom]] = defaultdict(list)
    for rid, rtid, floor, number in await session.execute(stmt):
        out[rtid].append(FreeRoom(rid, rtid, floor, number))
    return dict(out)


async def free_counts_by_hotel(
    session: AsyncSession, hotel_ids: list[uuid.UUID], check_in: date, check_out: date
) -> dict[uuid.UUID, dict[uuid.UUID, int]]:
    """hotel_id -> room_type_id -> number of free rooms (single query, used by search)."""
    if not hotel_ids:
        return {}
    stmt = (
        select(Room.hotel_id, Room.room_type_id, func.count(Room.id))
        .where(
            Room.hotel_id.in_(hotel_ids),
            Room.status == RoomStatus.ACTIVE,
            and_(*_busy_conditions(check_in, check_out)),
        )
        .group_by(Room.hotel_id, Room.room_type_id)
    )
    out: dict[uuid.UUID, dict[uuid.UUID, int]] = defaultdict(dict)
    for hid, rtid, n in await session.execute(stmt):
        out[hid][rtid] = int(n)
    return dict(out)
