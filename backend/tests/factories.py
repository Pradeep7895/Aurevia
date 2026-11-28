"""Small async builders for test data (kept explicit rather than magic)."""

from datetime import date, time
from typing import Any

from geoalchemy2.elements import WKTElement
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import (
    Addon,
    CancellationPolicy,
    ChildPolicy,
    FloorBand,
    Hotel,
    RatePlan,
    Room,
    RoomType,
    User,
)
from app.models.enums import (
    AddonUnit,
    BedType,
    ChildChargeType,
    HotelStatus,
    MealPlan,
    Role,
    RoomCategory,
)

PASSWORD = "Secret@123"
_counter = 0


def _n() -> int:
    global _counter
    _counter += 1
    return _counter


async def make_user(session: AsyncSession, role: Role = Role.GUEST, **kw: Any) -> User:
    n = _n()
    user = User(
        email=kw.pop("email", f"user{n}@example.com"),
        full_name=kw.pop("full_name", f"User {n}"),
        role=role,
        password_hash=hash_password(kw.pop("password", PASSWORD)),
        email_verified=kw.pop("email_verified", True),
        **kw,
    )
    session.add(user)
    await session.flush()
    return user


async def make_policies(session: AsyncSession) -> dict[str, CancellationPolicy]:
    existing = {p.code: p for p in (await session.scalars(select(CancellationPolicy))).all()}
    if existing:
        return existing
    policies = {
        "flexible": CancellationPolicy(
            code="flexible",
            name="Flexible",
            rules=[
                {"hours_before": 24, "refund_pct": 100},
                {"hours_before": 0, "charge_nights": 1},
            ],
        ),
        "moderate": CancellationPolicy(
            code="moderate",
            name="Moderate",
            rules=[{"hours_before": 72, "refund_pct": 100}, {"hours_before": 0, "refund_pct": 50}],
        ),
        "non_refundable": CancellationPolicy(
            code="non_refundable",
            name="Non-refundable",
            rules=[{"hours_before": 0, "refund_pct": 0}],
            is_refundable=False,
        ),
    }
    session.add_all(policies.values())
    await session.flush()
    return policies


async def make_hotel(
    session: AsyncSession,
    *,
    lat: float = 28.6315,
    lng: float = 77.2167,
    city: str = "New Delhi",
    status: HotelStatus = HotelStatus.APPROVED,
    rooms_per_floor: int = 2,
    floors: int = 9,
    base_price: int = 300000,
    owner: User | None = None,
    **kw: Any,
) -> dict[str, Any]:
    """Hotel with floor bands, one Deluxe room type, rate plans, rooms and an add-on."""
    owner = owner or await make_user(session, Role.HOTEL)
    policies = await make_policies(session)
    n = _n()
    hotel = Hotel(
        owner_user_id=owner.id,
        name=kw.pop("name", f"Test Hotel {n}"),
        slug=f"test-hotel-{n}",
        city=city,
        location=WKTElement(f"POINT({lng} {lat})", srid=4326),
        status=status,
        check_in_time=time(14, 0),
        weekend_multiplier_pct=kw.pop("weekend_multiplier_pct", 100),
        **kw,
    )
    session.add(hotel)
    await session.flush()
    for code, lo, hi, mult in [("lower", 1, 3, 100), ("middle", 4, 7, 110), ("upper", 8, 99, 120)]:
        session.add(
            FloorBand(
                hotel_id=hotel.id,
                code=code,
                label=code.title(),
                min_floor=lo,
                max_floor=hi,
                multiplier_pct=mult,
            )
        )
    for af, at, ct, price in [
        (0, 5, ChildChargeType.FREE, 0),
        (6, 11, ChildChargeType.CHILD, 50000),
        (12, 17, ChildChargeType.ADULT, 0),
    ]:
        session.add(
            ChildPolicy(hotel_id=hotel.id, age_from=af, age_to=at, charge_type=ct, price=price)
        )
    rt = RoomType(
        hotel_id=hotel.id,
        name="Deluxe Room",
        category=RoomCategory.DELUXE,
        bed_type=BedType.KING,
        max_adults=2,
        max_children=1,
        max_occupancy=3,
        extra_beds_allowed=1,
        base_price=base_price,
        extra_adult_price=80000,
        extra_bed_price=100000,
    )
    session.add(rt)
    await session.flush()
    plans = {
        "ep": RatePlan(
            room_type_id=rt.id,
            name="Room only",
            meal_plan=MealPlan.EP,
            cancellation_policy_id=policies["flexible"].id,
        ),
        "cp": RatePlan(
            room_type_id=rt.id,
            name="With breakfast",
            meal_plan=MealPlan.CP,
            cancellation_policy_id=policies["moderate"].id,
            meal_price_per_person=40000,
        ),
        "nr": RatePlan(
            room_type_id=rt.id,
            name="Non-refundable",
            meal_plan=MealPlan.EP,
            refundable=False,
            cancellation_policy_id=policies["non_refundable"].id,
            discount_pct=10,
        ),
    }
    session.add_all(plans.values())
    rooms = []
    for floor in range(1, floors + 1):
        for i in range(1, rooms_per_floor + 1):
            room = Room(
                hotel_id=hotel.id, room_type_id=rt.id, room_number=f"{floor}{i:02d}", floor=floor
            )
            session.add(room)
            rooms.append(room)
    addon = Addon(
        hotel_id=hotel.id, name="Airport pickup", pricing_unit=AddonUnit.PER_STAY, price=120000
    )
    session.add(addon)
    await session.flush()
    return {
        "hotel": hotel,
        "owner": owner,
        "room_type": rt,
        "plans": plans,
        "rooms": rooms,
        "addon": addon,
        "policies": policies,
    }


def d(s: str) -> date:
    return date.fromisoformat(s)
