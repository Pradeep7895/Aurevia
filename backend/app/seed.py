"""Development seed data.

    uv run python -m app.seed            # seed an empty database
    uv run python -m app.seed --reset    # wipe all app tables first

Demo logins (development only):
    admin@example.com   / Admin@12345
    guest@example.com   / Guest@12345   (plus guest2..guest6@example.com)
    owner1@example.com  / Hotel@12345   (owner1..owner20 -> one hotel each)
"""

import argparse
import asyncio
import random
from datetime import UTC, date, datetime, time, timedelta

from geoalchemy2.elements import WKTElement
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import create_engine, create_sessionmaker
from app.core.security import hash_password
from app.models import (
    Addon,
    Amenity,
    Base,
    Booking,
    BookingEvent,
    BookingRoom,
    CancellationPolicy,
    ChildPolicy,
    FloorBand,
    Hotel,
    HotelPhoto,
    Landmark,
    RatePlan,
    Review,
    Room,
    RoomType,
    SeasonRule,
    User,
)
from app.models.enums import (
    AddonUnit,
    BedType,
    BookingStatus,
    ChildChargeType,
    HotelStatus,
    MealPlan,
    PropertyType,
    Role,
    RoomCategory,
    RoomView,
    TravellerType,
)
from app.services.codes import booking_code, slugify
from app.services.platform_settings import DEFAULTS
from app.services.ratings import bayesian_score
from app.services.super_admin import provision_super_admin

RNG = random.Random(42)

AMENITIES = [
    ("wifi", "Free Wi-Fi", "general", "wifi"),
    ("parking", "Parking", "general", "car"),
    ("ac", "Air conditioning", "room", "snowflake"),
    ("tv", "Smart TV", "room", "tv"),
    ("minibar", "Minibar", "room", "wine"),
    ("safe", "In-room safe", "room", "lock"),
    ("kettle", "Tea / coffee maker", "room", "coffee"),
    ("workdesk", "Work desk", "business", "briefcase"),
    ("restaurant", "Restaurant", "food", "utensils"),
    ("room_service", "24h room service", "food", "concierge-bell"),
    ("bar", "Bar", "food", "martini"),
    ("pool", "Swimming pool", "wellness", "waves"),
    ("gym", "Fitness centre", "wellness", "dumbbell"),
    ("spa", "Spa", "wellness", "flower"),
    ("lift", "Lift", "general", "arrow-up-down"),
    ("front_desk", "24h front desk", "general", "clock"),
    ("airport_shuttle", "Airport shuttle", "general", "plane"),
    ("laundry", "Laundry", "general", "shirt"),
    ("conference", "Conference room", "business", "presentation"),
    ("wheelchair", "Wheelchair accessible", "accessibility", "accessibility"),
    ("power_backup", "Power backup", "general", "zap"),
    ("cctv", "CCTV security", "general", "cctv"),
    ("kids_play", "Kids play area", "general", "baby"),
    ("beach_access", "Beach access", "general", "umbrella"),
    ("bathtub", "Bathtub", "room", "bath"),
]

POLICIES = [
    (
        "flexible",
        "Flexible",
        "Free cancellation until 24 hours before check-in, then the first night is charged.",
        [{"hours_before": 24, "refund_pct": 100}, {"hours_before": 0, "charge_nights": 1}],
        True,
    ),
    (
        "moderate",
        "Moderate",
        "Free cancellation until 72 hours before check-in, then 50% refund.",
        [{"hours_before": 72, "refund_pct": 100}, {"hours_before": 0, "refund_pct": 50}],
        True,
    ),
    (
        "strict",
        "Strict",
        "Free cancellation until 7 days before check-in, then no refund.",
        [{"hours_before": 168, "refund_pct": 100}, {"hours_before": 0, "refund_pct": 0}],
        True,
    ),
    (
        "non_refundable",
        "Non-refundable",
        "This rate cannot be refunded.",
        [{"hours_before": 0, "refund_pct": 0}],
        False,
    ),
]

# city -> (state, centre lat/lng, landmarks, hotels)
CITIES = {
    "New Delhi": (
        "Delhi",
        (28.6315, 77.2167),
        [
            ("Indira Gandhi International Airport", "airport", 28.5562, 77.1000),
            ("New Delhi Railway Station", "railway", 28.6430, 77.2194),
            ("Connaught Place", "centre", 28.6315, 77.2167),
            ("India Gate", "attraction", 28.6129, 77.2295),
        ],
        [
            ("The Imperial Court", 5, PropertyType.HOTEL, 28.6250, 77.2185),
            ("Lotus Residency", 3, PropertyType.HOTEL, 28.6440, 77.2120),
            ("Karol Bagh Comfort Inn", 2, PropertyType.HOTEL, 28.6519, 77.1909),
            ("Aerocity Business Suites", 4, PropertyType.HOTEL, 28.5490, 77.1210),
        ],
    ),
    "Mumbai": (
        "Maharashtra",
        (18.9398, 72.8355),
        [
            ("Chhatrapati Shivaji Maharaj International Airport", "airport", 19.0896, 72.8656),
            ("Chhatrapati Shivaji Maharaj Terminus", "railway", 18.9398, 72.8355),
            ("Gateway of India", "attraction", 18.9220, 72.8347),
            ("Juhu Beach", "beach", 19.0988, 72.8267),
        ],
        [
            ("Marine Drive Palace", 5, PropertyType.HOTEL, 18.9440, 72.8230),
            ("Colaba Heritage Stay", 3, PropertyType.HOMESTAY, 18.9150, 72.8290),
            ("Juhu Sands Resort", 4, PropertyType.RESORT, 19.1020, 72.8270),
            ("Bandra Budget Rooms", 2, PropertyType.HOTEL, 19.0560, 72.8400),
        ],
    ),
    "Goa": (
        "Goa",
        (15.5553, 73.7517),
        [
            ("Goa International Airport (Dabolim)", "airport", 15.3808, 73.8314),
            ("Baga Beach", "beach", 15.5553, 73.7517),
            ("Calangute Beach", "beach", 15.5440, 73.7553),
            ("Panaji City Centre", "centre", 15.4909, 73.8278),
        ],
        [
            ("Sea Breeze Inn", 3, PropertyType.HOTEL, 15.5560, 73.7560),
            ("Baga Bay Beach Resort", 4, PropertyType.RESORT, 15.5590, 73.7510),
            ("Calangute Palms Villa", 4, PropertyType.VILLA, 15.5420, 73.7600),
            ("Backpacker's Nest Goa", 2, PropertyType.HOSTEL, 15.5500, 73.7590),
        ],
    ),
    "Bengaluru": (
        "Karnataka",
        (12.9756, 77.6066),
        [
            ("Kempegowda International Airport", "airport", 13.1986, 77.7066),
            ("KSR Bengaluru City Junction", "railway", 12.9781, 77.5695),
            ("MG Road", "centre", 12.9756, 77.6066),
        ],
        [
            ("Garden City Grand", 5, PropertyType.HOTEL, 12.9720, 77.6000),
            ("Koramangala Tech Stay", 3, PropertyType.HOTEL, 12.9352, 77.6245),
            ("Indiranagar Boutique Rooms", 3, PropertyType.HOTEL, 12.9784, 77.6408),
            ("Whitefield Residency", 4, PropertyType.APARTMENT, 12.9698, 77.7500),
        ],
    ),
    "Jaipur": (
        "Rajasthan",
        (26.9239, 75.8267),
        [
            ("Jaipur International Airport", "airport", 26.8242, 75.8122),
            ("Jaipur Junction", "railway", 26.9196, 75.7878),
            ("Hawa Mahal", "attraction", 26.9239, 75.8267),
        ],
        [
            ("Rajmahal Heritage Haveli", 4, PropertyType.HOTEL, 26.9200, 75.8200),
            ("Pink City Comfort", 3, PropertyType.HOTEL, 26.9150, 75.8000),
            ("Amber Fort View Resort", 5, PropertyType.RESORT, 26.9855, 75.8513),
            ("Jaipur Backpackers Hostel", 2, PropertyType.HOSTEL, 26.9120, 75.7900),
        ],
    ),
}

STAR_PRICE_FACTOR = {2: 0.65, 3: 1.0, 4: 1.6, 5: 2.6}

# (name, category, bed, max_adults, max_children, max_occ, extra_beds, base rupees, sqft)
ROOM_TEMPLATES = [
    ("Standard Room", RoomCategory.STANDARD, BedType.QUEEN, 2, 1, 3, 1, 2400, 220),
    ("Deluxe Room", RoomCategory.DELUXE, BedType.KING, 2, 1, 3, 1, 3600, 300),
    ("Family Room", RoomCategory.FAMILY, BedType.TWIN, 4, 2, 5, 1, 5200, 420),
    ("Executive Suite", RoomCategory.SUITE, BedType.KING, 3, 2, 4, 1, 8800, 620),
]

REVIEW_TEXT = {
    5: [
        ("Perfect stay", "Spotless rooms, very helpful staff and a lovely breakfast spread."),
        (
            "Would come back",
            "Great location and the high-floor view was amazing. Check-in was quick.",
        ),
    ],
    4: [
        (
            "Very good",
            "Comfortable bed and clean bathroom. Wi-Fi was a little slow in the evening.",
        ),
        ("Good value", "Good value for money, friendly staff. Breakfast could have more variety."),
    ],
    3: [
        ("Okay for a night", "Decent room but the AC was noisy. Location is convenient."),
        ("Average", "Room was fine, service was slow at dinner. Nothing special."),
    ],
    2: [("Needs work", "Bathroom was not very clean and the front desk was unhelpful.")],
}


# Verified Unsplash hotel photography (exteriors / pools / lobbies, and rooms).
HOTEL_PHOTOS = [
    "1542314831-068cd1dbfeeb",
    "1566073771259-6a8506099945",
    "1520250497591-112f2f40a3f4",
    "1551882547-ff40c63fe5fa",
    "1571896349842-33c89424de2d",
    "1564501049412-61c2a3083791",
    "1540541338287-41700207dee6",
    "1584132967334-10e028bd69f7",
    "1445019980597-93fa8acb246c",
    "1455587734955-081b22074882",
    "1535827841776-24afc1e255ac",
    "1549294413-26f195200c16",
    "1561501900-3701fa6a0864",
    "1563911302283-d2bc129e7570",
    "1568084680786-a84f91d1153c",
    "1586611292717-f828b167408c",
    "1600011689032-8b628b8a8747",
    "1610641818989-c2051b5e2cfd",
    "1615460549969-36fa19521a4f",
    "1625244724120-1fd1d34d00f6",
]
ROOM_PHOTOS = [
    "1582719478250-c89cae4dc85b",
    "1590490360182-c33d57733427",
    "1611892440504-42a792e24d32",
    "1618773928121-c32242e63f39",
    "1578683010236-d716f9a3f461",
    "1631049307264-da0ec9d70304",
]


def unsplash(photo_id: str, w: int) -> str:
    return f"https://images.unsplash.com/photo-{photo_id}?auto=format&fit=crop&w={w}&q=75"


def gallery_url(hotel_index: int, i: int) -> str:
    """Photo i (0-4) of hotel N; slot 2 is a room shot, the rest rotate the hotel pool."""
    if i == 2:
        return unsplash(ROOM_PHOTOS[hotel_index % len(ROOM_PHOTOS)], 1200)
    return unsplash(HOTEL_PHOTOS[(hotel_index + i * 2) % len(HOTEL_PHOTOS)], 1200)


def room_type_url(hotel_index: int, j: int) -> str:
    return unsplash(ROOM_PHOTOS[(hotel_index + j) % len(ROOM_PHOTOS)], 1000)


def point(lat: float, lng: float) -> WKTElement:
    return WKTElement(f"POINT({lng} {lat})", srid=4326)


def rupees(amount: float) -> int:
    """Rupees -> paise, rounded to the nearest 50 rupees for realistic prices."""
    return int(round(amount / 50.0) * 50) * 100


async def reset(session: AsyncSession) -> None:
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    await session.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    await session.commit()


async def seed(session: AsyncSession) -> None:
    _refuse_outside_dev()
    if await session.scalar(select(User).where(User.email == "guest@example.com")):
        print("Seed data already present (use --reset to re-seed).")
        return

    # --- users -------------------------------------------------------------------------
    settings = get_settings()
    if settings.super_admin_configured:
        await provision_super_admin(session, actor_ip="seed")
        admin_rows: list[User] = []
    else:
        admin_rows = [
            User(
                email="admin@example.com",
                full_name="Platform Admin",
                role=Role.ADMIN,
                password_hash=hash_password("Admin@12345"),
                email_verified=True,
            )
        ]
    guest_hash = hash_password("Guest@12345")
    guests = [
        User(
            email="guest@example.com" if i == 1 else f"guest{i}@example.com",
            full_name=name,
            phone=f"98765{43210 + i}",
            role=Role.GUEST,
            password_hash=guest_hash,
            email_verified=True,
        )
        for i, name in enumerate(
            ["Riya Sharma", "Arjun Mehta", "Meera Nair", "Kabir Singh", "Ananya Rao", "Dev Patel"],
            start=1,
        )
    ]
    session.add_all([*admin_rows, *guests])

    # --- reference data ----------------------------------------------------------------
    amenities = {
        code: Amenity(code=code, name=name, category=cat, icon=icon)
        for code, name, cat, icon in AMENITIES
    }
    session.add_all(amenities.values())
    policies = {
        code: CancellationPolicy(
            code=code, name=name, description=desc, rules=rules, is_refundable=refundable
        )
        for code, name, desc, rules, refundable in POLICIES
    }
    session.add_all(policies.values())
    await session.flush()

    owner_hash = hash_password("Hotel@12345")
    hotel_index = 0
    today = date.today()

    for city, (state, _centre, landmarks, hotels) in CITIES.items():
        for lname, kind, lat, lng in landmarks:
            session.add(Landmark(city=city, name=lname, kind=kind, location=point(lat, lng)))

        for hname, stars, ptype, lat, lng in hotels:
            hotel_index += 1
            owner = User(
                email=f"owner{hotel_index}@example.com",
                full_name=f"{hname} Manager",
                phone=f"90000{10000 + hotel_index}",
                role=Role.HOTEL,
                password_hash=owner_hash,
                email_verified=True,
            )
            session.add(owner)
            await session.flush()

            factor = STAR_PRICE_FACTOR[stars]
            is_beach = city == "Goa" or "Juhu" in hname
            amen_codes = ["wifi", "ac", "tv", "front_desk", "cctv", "power_backup", "kettle"]
            if stars >= 3:
                amen_codes += ["restaurant", "room_service", "lift", "laundry", "parking", "safe"]
            if stars >= 4:
                amen_codes += ["pool", "gym", "bar", "minibar", "workdesk", "airport_shuttle"]
            if stars >= 5:
                amen_codes += ["spa", "conference", "bathtub", "wheelchair", "kids_play"]
            if is_beach:
                amen_codes.append("beach_access")

            hotel = Hotel(
                owner_user_id=owner.id,
                name=hname,
                slug=slugify(f"{hname}-{city}"),
                description=(
                    f"{hname} is a {stars}-star {ptype.value} in {city}, "
                    "with warm hospitality, comfortable rooms and easy access to the city's "
                    "main attractions."
                ),
                star_category=stars,
                property_type=ptype,
                address_line=f"{RNG.randint(1, 250)}, Main Road",
                city=city,
                state=state,
                pincode=str(RNG.randint(110001, 799999)),
                location=point(lat, lng),
                contact_phone=owner.phone,
                contact_email=owner.email,
                check_in_time=time(14, 0),
                check_out_time=time(11, 0),
                policies={
                    "id_proof": "Government photo ID required for all adult guests at check-in.",
                    "couple": "Unmarried couples welcome. Local IDs accepted."
                    if stars != 2
                    else "Couples must carry valid photo ID; local IDs not accepted.",
                    "child": "Children up to 5 years stay free without an extra bed.",
                    "pet": "Pets allowed on request." if is_beach else "Pets are not allowed.",
                    "smoking": "Smoking only in designated areas.",
                },
                couple_friendly=stars != 2,
                local_id_accepted=stars != 2,
                pet_friendly=is_beach,
                accessible=stars >= 4,
                gstin=f"07AAAAA{hotel_index:04d}A1Z5",
                status=HotelStatus.APPROVED,
                weekend_multiplier_pct=110 if stars >= 3 else 100,
                pay_at_hotel_enabled=stars <= 3,
                part_pay_enabled=stars >= 4,
                part_pay_pct=25,
                featured=stars == 5,
                amenities=[amenities[c] for c in amen_codes],
            )
            session.add(hotel)
            await session.flush()

            for i in range(5):
                session.add(
                    HotelPhoto(
                        hotel_id=hotel.id,
                        url=gallery_url(hotel_index, i),
                        caption=["Exterior", "Lobby", "Room", "Restaurant", "View"][i],
                        sort_order=i,
                    )
                )

            # floors and bands
            top_floor = {2: 3, 3: 5, 4: 8, 5: 12}[stars]
            bands = [("lower", "Lower floors (1-3)", 1, 3, 100)]
            if top_floor >= 4:
                bands.append(("middle", "Middle floors (4-7)", 4, 7, 110))
            if top_floor >= 8:
                bands.append(("upper", "Upper floors (8+)", 8, 99, 120))
            for code, label, lo, hi, mult in bands:
                session.add(
                    FloorBand(
                        hotel_id=hotel.id,
                        code=code,
                        label=label,
                        min_floor=lo,
                        max_floor=min(hi, top_floor) if code != "upper" else 99,
                        multiplier_pct=mult,
                    )
                )

            for cp in DEFAULTS["child_policy_defaults"]:
                session.add(
                    ChildPolicy(
                        hotel_id=hotel.id,
                        age_from=cp["age_from"],
                        age_to=cp["age_to"],
                        charge_type=ChildChargeType(cp["charge_type"]),
                        price=int(cp["price"] * factor),
                    )
                )

            # room types (budget hotels skip suites)
            templates = ROOM_TEMPLATES if stars >= 3 else ROOM_TEMPLATES[:3]
            room_types: list[RoomType] = []
            for name, cat, bed, ma, mc, mo, eb, base, sqft in templates:
                rt = RoomType(
                    hotel_id=hotel.id,
                    name=name,
                    category=cat,
                    bed_type=bed,
                    description=f"{name} with {bed.value} bed, {sqft} sq ft.",
                    size_sqft=sqft,
                    max_adults=ma,
                    max_children=mc,
                    max_occupancy=mo,
                    extra_beds_allowed=eb,
                    base_price=rupees(base * factor),
                    extra_adult_price=rupees(800 * factor),
                    extra_bed_price=rupees(1000 * factor),
                    amenities=[amenities[c] for c in amen_codes if amenities[c].category == "room"],
                )
                session.add(rt)
                room_types.append(rt)
            await session.flush()

            first_plan: dict[object, RatePlan] = {}
            for j, rt in enumerate(room_types):
                session.add(
                    HotelPhoto(
                        hotel_id=hotel.id,
                        room_type_id=rt.id,
                        url=room_type_url(hotel_index, j),
                        caption=rt.name,
                        sort_order=10,
                    )
                )
                plans = [
                    ("Room only", MealPlan.EP, True, "flexible", 0, 0),
                    ("With breakfast", MealPlan.CP, True, "flexible", 400, 0),
                    ("Breakfast + dinner", MealPlan.MAP, True, "moderate", 900, 0),
                    ("Room only - non-refundable", MealPlan.EP, False, "non_refundable", 0, 12),
                ]
                for pname, meal, refundable, pol, meal_price, disc in plans:
                    plan = RatePlan(
                        room_type_id=rt.id,
                        name=pname,
                        meal_plan=meal,
                        refundable=refundable,
                        cancellation_policy_id=policies[pol].id,
                        meal_price_per_person=rupees(meal_price * factor),
                        discount_pct=disc,
                    )
                    session.add(plan)
                    first_plan.setdefault(rt.id, plan)

            # physical rooms: ~6 per floor; suites on the top floors only
            rooms: list[Room] = []
            per_floor = 6 if stars <= 3 else 8
            for floor in range(1, top_floor + 1):
                for n in range(1, per_floor + 1):
                    if len(room_types) == 4 and floor >= top_floor - 1 and n <= 2:
                        rt = room_types[3]
                    elif n <= per_floor // 2:
                        rt = room_types[0]
                    elif n <= per_floor - 1:
                        rt = room_types[1]
                    else:
                        rt = room_types[2]
                    view = RoomView.SEA if is_beach and n % 2 == 0 else RoomView.CITY
                    room = Room(
                        hotel_id=hotel.id,
                        room_type_id=rt.id,
                        room_number=f"{floor}{n:02d}",
                        floor=floor,
                        view=view,
                        accessible=floor == 1 and n == 1,
                    )
                    session.add(room)
                    rooms.append(room)

            for name, unit, price in [
                ("Airport pickup", AddonUnit.PER_STAY, 1200),
                ("Early check-in (from 10 AM)", AddonUnit.PER_STAY, 800),
                ("Late check-out (till 3 PM)", AddonUnit.PER_STAY, 800),
                ("Baby cot", AddonUnit.PER_STAY, 300),
                ("Room decoration (anniversary / birthday)", AddonUnit.PER_STAY, 2500),
                ("Parking", AddonUnit.PER_NIGHT, 200),
            ] + ([("Spa session (60 min)", AddonUnit.PER_PERSON, 2500)] if stars >= 4 else []):
                session.add(
                    Addon(
                        hotel_id=hotel.id,
                        name=name,
                        pricing_unit=unit,
                        price=rupees(price * factor),
                    )
                )

            if city == "Goa":
                session.add(
                    SeasonRule(
                        hotel_id=hotel.id,
                        name="Christmas & New Year",
                        start_date=date(today.year, 12, 20),
                        end_date=date(today.year + 1, 1, 5),
                        multiplier_pct=140,
                    )
                )
            await session.flush()

            # past completed stays with reviews
            quality = {2: 3.2, 3: 3.9, 4: 4.3, 5: 4.6}[stars] + RNG.uniform(-0.3, 0.3)
            ratings: list[int] = []
            for _ in range(RNG.randint(4, 14)):
                guest = RNG.choice(guests)
                nights = RNG.randint(1, 4)
                check_in = today - timedelta(days=RNG.randint(10, 300))
                room = RNG.choice(rooms)
                rt = next(r for r in room_types if r.id == room.room_type_id)
                subtotal = rt.base_price * nights
                tax = subtotal * (5 if rt.base_price <= 750000 else 18) // 100
                booking = Booking(
                    code=booking_code(),
                    guest_user_id=guest.id,
                    hotel_id=hotel.id,
                    check_in=check_in,
                    check_out=check_in + timedelta(days=nights),
                    nights=nights,
                    adults=2,
                    rooms_count=1,
                    traveller_type=RNG.choice(list(TravellerType)),
                    status=BookingStatus.COMPLETED,
                    subtotal=subtotal,
                    tax=tax,
                    total=subtotal + tax,
                    amount_payable_now=subtotal + tax,
                    amount_paid=subtotal + tax,
                    guest_details={
                        "name": guest.full_name,
                        "email": guest.email,
                        "phone": guest.phone,
                    },
                    confirmed_at=datetime.combine(check_in - timedelta(days=7), time(10), UTC),
                    checked_in_at=datetime.combine(check_in, time(14), UTC),
                    checked_out_at=datetime.combine(
                        check_in + timedelta(days=nights), time(11), UTC
                    ),
                    review_requested=True,
                    reminder_sent=True,
                )
                session.add(booking)
                await session.flush()
                session.add(
                    BookingRoom(
                        booking_id=booking.id,
                        room_type_id=rt.id,
                        room_id=room.id,
                        rate_plan_id=first_plan[rt.id].id,
                        floor_band="lower",
                        adults=2,
                        subtotal=subtotal,
                        stay_range=Range(check_in, check_in + timedelta(days=nights)),
                        is_active=False,
                    )
                )
                session.add(
                    BookingEvent(
                        booking_id=booking.id,
                        from_status=None,
                        to_status=BookingStatus.COMPLETED.value,
                        reason="seed",
                    )
                )
                overall = max(1, min(5, round(RNG.gauss(quality, 0.7))))
                ratings.append(overall)
                title, body = RNG.choice(REVIEW_TEXT.get(overall, REVIEW_TEXT[2]))

                def sub(o: int = overall) -> int:
                    return max(1, min(5, o + RNG.choice([-1, 0, 0, 1])))

                session.add(
                    Review(
                        booking_id=booking.id,
                        hotel_id=hotel.id,
                        user_id=guest.id,
                        overall=overall,
                        cleanliness=sub(),
                        location=sub(),
                        staff=sub(),
                        comfort=sub(),
                        value=sub(),
                        food=sub() if stars >= 3 else None,
                        title=title,
                        body=body,
                        traveller_type=booking.traveller_type,
                    )
                )
            await session.flush()
            hotel.rating_count = len(ratings)
            hotel.rating_avg = round(sum(ratings) / len(ratings), 2)

    await session.flush()
    await _recompute_all_scores(session)
    await session.commit()
    admin_label = "1 super admin" if settings.super_admin_configured else "1 admin"
    print(f"Seeded {hotel_index} hotels, {len(guests)} guests, {admin_label}.")


async def _recompute_all_scores(session: AsyncSession) -> None:
    from app.services.ratings import recompute_hotel_rating

    hotels = (await session.scalars(select(Hotel))).all()
    total = sum(h.rating_avg * h.rating_count for h in hotels)
    count = sum(h.rating_count for h in hotels)
    mean = total / count if count else 0
    for h in hotels:
        await recompute_hotel_rating(session, h, platform_mean=mean)
        h.bayesian_score = bayesian_score(
            h.rating_avg, h.rating_count, mean, DEFAULTS["bayesian_c"]
        )


def _refuse_outside_dev() -> None:
    # Demo accounts use published passwords and --reset truncates every table.
    env = get_settings().app_env
    if env in ("production", "staging"):
        raise SystemExit(f"Refusing to seed or reset an {env} database (APP_ENV={env}).")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="truncate all tables first")
    args = parser.parse_args()
    _refuse_outside_dev()
    engine = create_engine(get_settings().database_url)
    sessionmaker = create_sessionmaker(engine)
    async with sessionmaker() as session:
        if args.reset:
            await reset(session)
        await seed(session)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
