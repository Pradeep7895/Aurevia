"""Location-based hotel search with availability-aware prices."""

import json
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from geoalchemy2 import Geography, Geometry
from sqlalchemy import cast, func, null, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Amenity, Booking, Hotel, HotelPhoto, Landmark
from app.models.enums import CANCELLED_STATUSES, HotelStatus, PropertyType
from app.models.hotel import hotel_amenities
from app.services import pricing
from app.services.geo import hotel_coords
from app.services.inventory import caps_of, free_counts_by_hotel, load_pricing, plan_of

MAX_CANDIDATES = 150


@dataclass
class SearchParams:
    q: str | None = None
    lat: float | None = None
    lng: float | None = None
    radius_km: float = 15
    user_lat: float | None = None
    user_lng: float | None = None
    check_in: date | None = None
    check_out: date | None = None
    rooms: list[pricing.Party] = field(default_factory=lambda: [pricing.Party(2)])
    min_price: int | None = None
    max_price: int | None = None
    stars: list[int] = field(default_factory=list)
    min_rating: float | None = None
    property_types: list[PropertyType] = field(default_factory=list)
    amenities: list[str] = field(default_factory=list)
    meal_plans: list[str] = field(default_factory=list)
    free_cancellation: bool = False
    couple_friendly: bool = False
    pet_friendly: bool = False
    accessible: bool = False
    pay_at_hotel: bool = False
    sort: str = "recommended"
    page: int = 1
    page_size: int = 20


def parse_rooms(raw: str | None) -> list[pricing.Party]:
    """`rooms` query param: JSON like [{"adults":2,"children":[4,9]}]."""
    if not raw:
        return [pricing.Party(2)]
    try:
        data = json.loads(raw)
        parties = [
            pricing.Party(int(r.get("adults", 2)), tuple(int(a) for a in r.get("children", [])))
            for r in data
        ]
    except (ValueError, TypeError, AttributeError) as exc:
        raise AppError("INVALID_ROOMS", "Invalid rooms parameter.") from exc
    if not 1 <= len(parties) <= 5 or any(p.adults < 1 or p.adults > 12 for p in parties):
        raise AppError("INVALID_ROOMS", "Choose 1-5 rooms with at least one adult each.")
    if any(a < 0 or a > 17 for p in parties for a in p.children_ages):
        raise AppError("INVALID_ROOMS", "Child ages must be between 0 and 17.")
    return parties


def _geo(lat: float, lng: float) -> Any:
    return cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)


async def suggest_places(session: AsyncSession, q: str, limit: int = 8) -> list[dict[str, Any]]:
    like = f"%{q.strip()}%"
    geom = func.ST_Centroid(func.ST_Collect(cast(Hotel.location, Geometry)))
    city_rows = await session.execute(
        select(Hotel.city, Hotel.state, func.ST_Y(geom), func.ST_X(geom), func.count(Hotel.id))
        .where(
            Hotel.status == HotelStatus.APPROVED,
            Hotel.city.ilike(like),
            Hotel.location.is_not(None),
        )
        .group_by(Hotel.city, Hotel.state)
        .limit(limit)
    )
    out: list[dict[str, Any]] = [
        {
            "type": "city",
            "label": city,
            "sublabel": f"{state} · {n} hotel{'s' if n != 1 else ''}",
            "lat": float(lat),
            "lng": float(lng),
        }
        for city, state, lat, lng, n in city_rows
    ]
    lgeom = cast(Landmark.location, Geometry)
    for name, city, kind, lat, lng in await session.execute(
        select(Landmark.name, Landmark.city, Landmark.kind, func.ST_Y(lgeom), func.ST_X(lgeom))
        .where(or_(Landmark.name.ilike(like), Landmark.city.ilike(like)))
        .limit(limit)
    ):
        out.append(
            {
                "type": "landmark",
                "label": name,
                "sublabel": f"{kind.title()} · {city}",
                "lat": float(lat),
                "lng": float(lng),
            }
        )
    hgeom = cast(Hotel.location, Geometry)
    for name, slug, city, lat, lng in await session.execute(
        select(Hotel.name, Hotel.slug, Hotel.city, func.ST_Y(hgeom), func.ST_X(hgeom))
        .where(
            Hotel.status == HotelStatus.APPROVED,
            Hotel.name.ilike(like),
            Hotel.location.is_not(None),
        )
        .limit(5)
    ):
        out.append(
            {
                "type": "hotel",
                "label": name,
                "sublabel": city,
                "slug": slug,
                "lat": float(lat),
                "lng": float(lng),
            }
        )
    return out[: limit + 5]


async def _resolve_query(session: AsyncSession, params: SearchParams) -> None:
    """Turn a typed place into a centre point when no coordinates were given."""
    if params.lat is not None or not params.q:
        return
    places = await suggest_places(session, params.q, limit=3)
    q = params.q.strip().lower()
    exact = next((p for p in places if p["label"].lower() == q), None)
    place = exact or (places[0] if places else None)
    if place:
        params.lat, params.lng = place["lat"], place["lng"]
        if place["type"] == "city":
            params.radius_km = max(params.radius_km, 30)


async def search_hotels(session: AsyncSession, params: SearchParams) -> dict[str, Any]:
    await _resolve_query(session, params)
    stmt = select(Hotel).where(Hotel.status == HotelStatus.APPROVED, Hotel.location.is_not(None))
    dist_center = dist_user = None
    if params.lat is not None and params.lng is not None:
        center = _geo(params.lat, params.lng)
        dist_center = func.ST_Distance(Hotel.location, center) / 1000.0
        stmt = stmt.where(func.ST_DWithin(Hotel.location, center, params.radius_km * 1000))
    elif params.q:
        like = f"%{params.q.strip()}%"
        stmt = stmt.where(or_(Hotel.name.ilike(like), Hotel.city.ilike(like)))
    if params.user_lat is not None and params.user_lng is not None:
        dist_user = (
            func.ST_Distance(Hotel.location, _geo(params.user_lat, params.user_lng)) / 1000.0
        )

    if params.stars:
        stmt = stmt.where(Hotel.star_category.in_(params.stars))
    if params.min_rating:
        stmt = stmt.where(Hotel.rating_avg >= params.min_rating)
    if params.property_types:
        stmt = stmt.where(Hotel.property_type.in_(params.property_types))
    for flag in ("couple_friendly", "pet_friendly", "accessible"):
        if getattr(params, flag):
            stmt = stmt.where(getattr(Hotel, flag).is_(True))
    if params.pay_at_hotel:
        stmt = stmt.where(Hotel.pay_at_hotel_enabled.is_(True))
    if params.amenities:
        having = (
            select(hotel_amenities.c.hotel_id)
            .join(Amenity, Amenity.id == hotel_amenities.c.amenity_id)
            .where(Amenity.code.in_(params.amenities))
            .group_by(hotel_amenities.c.hotel_id)
            .having(func.count() >= len(set(params.amenities)))
        )
        stmt = stmt.where(Hotel.id.in_(having))

    columns: list[Any] = [Hotel]
    columns.append(dist_center.label("dc") if dist_center is not None else null().label("dc"))
    columns.append(dist_user.label("du") if dist_user is not None else null().label("du"))
    order = dist_center if dist_center is not None else Hotel.bayesian_score.desc()
    rows = (
        await session.execute(
            stmt.with_only_columns(*columns).order_by(order).limit(MAX_CANDIDATES)
        )
    ).all()
    hotels = [r[0] for r in rows]
    distances = {r[0].id: (r[1], r[2]) for r in rows}
    hotel_ids = [h.id for h in hotels]

    check_in = params.check_in or date.today() + timedelta(days=1)
    check_out = params.check_out or check_in + timedelta(days=1)
    if check_out <= check_in:
        raise AppError("INVALID_DATES", "Check-out must be after check-in.")
    free_counts = await free_counts_by_hotel(session, hotel_ids, check_in, check_out)
    popularity = (
        dict(
            (
                await session.execute(
                    select(Booking.hotel_id, func.count(Booking.id))
                    .where(
                        Booking.hotel_id.in_(hotel_ids),
                        Booking.created_at >= datetime.now(UTC) - timedelta(days=30),
                        Booking.status.not_in(CANCELLED_STATUSES),
                    )
                    .group_by(Booking.hotel_id)
                )
            ).all()
        )
        if hotel_ids
        else {}
    )

    items: list[dict[str, Any]] = []
    sold_out: list[dict[str, Any]] = []
    for hotel in hotels:
        priced = await _price_hotel(
            session, hotel, params, check_in, check_out, free_counts.get(hotel.id, {})
        )
        if priced is None:
            continue
        if params.meal_plans and not set(params.meal_plans) & set(priced["meal_plans"]):
            continue
        if params.free_cancellation and not priced["free_cancellation"]:
            continue
        dc, du = distances[hotel.id]
        item = {
            "id": str(hotel.id),
            "slug": hotel.slug,
            "name": hotel.name,
            "city": hotel.city,
            "address": hotel.address_line,
            "star_category": hotel.star_category,
            "property_type": hotel.property_type.value,
            "rating_avg": hotel.rating_avg,
            "rating_count": hotel.rating_count,
            "bayesian_score": hotel.bayesian_score,
            "distance_km": round(float(dc), 1) if dc is not None else None,
            "distance_from_user_km": round(float(du), 1) if du is not None else None,
            "couple_friendly": hotel.couple_friendly,
            "pay_at_hotel": hotel.pay_at_hotel_enabled,
            "featured": hotel.featured,
            "amenities": [a.code for a in hotel.amenities][:8],
            "photos": [p.url for p in hotel.photos if p.room_type_id is None][:5],
            "popularity": int(popularity.get(hotel.id, 0)),
            **priced,
        }
        if priced["available"]:
            if params.min_price and (item["from_price"] or 0) < params.min_price:
                continue
            if params.max_price and (item["from_price"] or 0) > params.max_price:
                continue
            items.append(item)
        else:
            sold_out.append(item)

    coords = await hotel_coords(session, [uuid.UUID(i["id"]) for i in items + sold_out])
    for i in items + sold_out:
        i["lat"], i["lng"] = coords.get(uuid.UUID(i["id"]), (None, None))

    sorters = {
        "distance": lambda i: (i["distance_km"] is None, i["distance_km"] or 0),
        "price_asc": lambda i: i["from_price"] or 0,
        "price_desc": lambda i: -(i["from_price"] or 0),
        "rating": lambda i: -i["bayesian_score"],
        "popularity": lambda i: -i["popularity"],
        # blend of quality, closeness and value
        "recommended": lambda i: (
            -(
                i["bayesian_score"] * 2
                - (min(i["distance_km"], 20) / 10 if i["distance_km"] is not None else 0)
                + (0.3 if i["featured"] else 0)
                + min(i["popularity"], 10) / 20
            )
        ),
    }
    items.sort(key=sorters.get(params.sort, sorters["recommended"]))
    total = len(items)
    start = (params.page - 1) * params.page_size
    page_items = items[start : start + params.page_size]
    if start + params.page_size >= total:
        page_items += sold_out[: max(0, params.page_size - len(page_items))]
    return {
        "items": page_items,
        "total": total,
        "sold_out": len(sold_out),
        "page": params.page,
        "page_size": params.page_size,
        "center": {"lat": params.lat, "lng": params.lng} if params.lat is not None else None,
        "check_in": check_in.isoformat(),
        "check_out": check_out.isoformat(),
    }


async def _price_hotel(
    session: AsyncSession,
    hotel: Hotel,
    params: SearchParams,
    check_in: date,
    check_out: date,
    free: dict[uuid.UUID, int],
) -> dict[str, Any] | None:
    ctx = await load_pricing(session, hotel, check_in, check_out)
    if not ctx.room_types:
        return None
    lowest_band = min((b.multiplier_pct for b in ctx.bands), default=100)
    remaining = dict(free)
    per_party_best: list[tuple[int, int, str]] = []  # (total, nights, room type name)
    meal_plans: set[str] = set()
    free_cancel = False
    rooms_left: int | None = None
    for party in params.rooms:
        best: tuple[int, int, str, uuid.UUID] | None = None
        for rt in ctx.room_types.values():
            if remaining.get(rt.id, 0) < 1:
                continue
            rctx = ctx.context(rt.id)
            if pricing.stay_restriction(check_in, check_out, rctx):
                continue
            occ = pricing.occupancy_for(caps_of(rt), party, ctx.child_rules)
            if not occ.fits:
                continue
            for plan in rt.rate_plans:
                if not plan.is_active:
                    continue
                meal_plans.add(plan.meal_plan.value)
                if plan.refundable and plan.cancellation_policy.is_refundable:
                    free_cancel = free_cancel or any(
                        r.get("refund_pct") == 100 and r.get("hours_before", 0) > 0
                        for r in plan.cancellation_policy.rules
                    )
                prices = pricing.nightly_prices(
                    caps_of(rt), plan_of(plan), lowest_band, occ, check_in, check_out, rctx
                )
                total = sum(p for _, p in prices)
                if best is None or total < best[0]:
                    best = (total, len(prices), rt.name, rt.id)
        if best is None:
            return {
                "available": False,
                "from_price": None,
                "total_price": None,
                "room_type": None,
                "meal_plans": sorted(meal_plans),
                "free_cancellation": free_cancel,
                "rooms_left": 0,
                "breakfast_available": "CP" in meal_plans or "MAP" in meal_plans,
            }
        remaining[best[3]] -= 1
        left = free.get(best[3], 0)
        rooms_left = left if rooms_left is None else min(rooms_left, left)
        per_party_best.append(best[:3])
    total = sum(b[0] for b in per_party_best)
    nights = per_party_best[0][1]
    return {
        "available": True,
        "from_price": total // max(1, nights),
        "total_price": total,
        "room_type": per_party_best[0][2],
        "meal_plans": sorted(meal_plans),
        "free_cancellation": free_cancel,
        "rooms_left": rooms_left if rooms_left is not None and rooms_left <= 3 else None,
        "breakfast_available": "CP" in meal_plans or "MAP" in meal_plans,
    }


async def hotel_photos(session: AsyncSession, hotel_id: uuid.UUID) -> list[str]:
    rows = await session.scalars(
        select(HotelPhoto.url)
        .where(HotelPhoto.hotel_id == hotel_id, HotelPhoto.room_type_id.is_(None))
        .order_by(HotelPhoto.sort_order)
    )
    return list(rows)
