"""Public hotel discovery: places, search, hotel details, availability and price quotes."""

import json
import uuid
from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from geoalchemy2 import Geography, Geometry
from redis.asyncio import Redis
from sqlalchemy import cast, func, select

from app.core.deps import OptionalUser, SessionDep
from app.core.errors import AppError, NotFoundError
from app.core.redis import get_redis
from app.models import Addon, Hotel, Landmark
from app.models.enums import HotelStatus, PropertyType
from app.schemas.booking import QuoteRequest
from app.services import search as search_service
from app.services.deals import active_deals
from app.services.deals import describe as describe_deal
from app.services.geo import hotel_coords
from app.services.inventory import free_counts_by_hotel
from app.services.quote import build_quote, get_bookable_hotel, room_availability

router = APIRouter(tags=["hotels"])
RedisDep = Annotated[Redis, Depends(get_redis)]


def _csv(value: str | None) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()] if value else []


@router.get("/places/suggest")
async def places_suggest(
    session: SessionDep, q: str = Query(min_length=2, max_length=80)
) -> list[dict[str, Any]]:
    return await search_service.suggest_places(session, q)


@router.get("/hotels/search")
async def search_hotels(
    session: SessionDep,
    redis: RedisDep,
    q: str | None = Query(default=None, max_length=100),
    lat: float | None = Query(default=None, ge=-90, le=90),
    lng: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float = Query(default=15, ge=1, le=100),
    user_lat: float | None = Query(default=None, ge=-90, le=90),
    user_lng: float | None = Query(default=None, ge=-180, le=180),
    check_in: date | None = None,
    check_out: date | None = None,
    rooms: str | None = Query(default=None, max_length=500),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    stars: str | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    property_types: str | None = None,
    amenities: str | None = None,
    meal_plans: str | None = None,
    free_cancellation: bool = False,
    couple_friendly: bool = False,
    pet_friendly: bool = False,
    accessible: bool = False,
    pay_at_hotel: bool = False,
    sort: str = Query(
        default="recommended",
        pattern="^(recommended|distance|price_asc|price_desc|rating|popularity)$",
    ),
    page: int = Query(default=1, ge=1, le=50),
    page_size: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    if check_in and check_in < date.today():
        raise AppError("INVALID_DATES", "Check-in can't be in the past.")
    if check_in and check_out and (check_out - check_in).days > 30:
        raise AppError("INVALID_DATES", "Stays are limited to 30 nights.")
    try:
        params = search_service.SearchParams(
            q=q,
            lat=lat,
            lng=lng,
            radius_km=radius_km,
            user_lat=user_lat,
            user_lng=user_lng,
            check_in=check_in,
            check_out=check_out,
            rooms=search_service.parse_rooms(rooms),
            min_price=min_price,
            max_price=max_price,
            stars=[int(s) for s in _csv(stars)],
            min_rating=min_rating,
            property_types=[PropertyType(p) for p in _csv(property_types)],
            amenities=_csv(amenities),
            meal_plans=_csv(meal_plans),
            free_cancellation=free_cancellation,
            couple_friendly=couple_friendly,
            pet_friendly=pet_friendly,
            accessible=accessible,
            pay_at_hotel=pay_at_hotel,
            sort=sort,
            page=page,
            page_size=page_size,
        )
    except ValueError as exc:
        raise AppError("INVALID_FILTER", "One of the filters has an invalid value.") from exc

    cache_key = "search:" + json.dumps(
        {k: str(v) for k, v in sorted(params.__dict__.items())}, sort_keys=True
    )
    cached = await redis.get(cache_key)
    if cached:
        result: dict[str, Any] = json.loads(cached)
        return result
    result = await search_service.search_hotels(session, params)
    await redis.set(cache_key, json.dumps(result, default=str), ex=60)
    return result


@router.get("/hotels/featured")
async def featured_hotels(
    session: SessionDep, redis: RedisDep, limit: int = Query(default=8, le=20)
) -> list[dict[str, Any]]:
    tomorrow = date.today() + timedelta(days=1)
    cache_key = f"featured:{limit}:{tomorrow.isoformat()}"
    cached = await redis.get(cache_key)
    if cached:
        cached_list: list[dict[str, Any]] = json.loads(cached)
        return cached_list
    hotels = (
        await session.scalars(
            select(Hotel)
            .where(Hotel.status == HotelStatus.APPROVED)
            .order_by(Hotel.featured.desc(), Hotel.bayesian_score.desc())
            .limit(limit)
        )
    ).all()
    coords = await hotel_coords(session, [h.id for h in hotels])
    params = search_service.SearchParams(check_in=tomorrow, check_out=tomorrow + timedelta(days=1))
    free = await free_counts_by_hotel(
        session, [h.id for h in hotels], tomorrow, tomorrow + timedelta(days=1)
    )
    out = []
    for h in hotels:
        priced = await search_service._price_hotel(
            session, h, params, tomorrow, tomorrow + timedelta(days=1), free.get(h.id, {})
        )
        out.append(
            {
                "id": str(h.id),
                "slug": h.slug,
                "name": h.name,
                "city": h.city,
                "star_category": h.star_category,
                "rating_avg": h.rating_avg,
                "rating_count": h.rating_count,
                "photos": [p.url for p in h.photos if p.room_type_id is None][:3],
                "from_price": priced["from_price"] if priced else None,
                "lat": coords.get(h.id, (None, None))[0],
                "lng": coords.get(h.id, (None, None))[1],
            }
        )
    await redis.set(cache_key, json.dumps(out, default=str), ex=60)
    return out


@router.get("/hotels/{slug}")
async def hotel_detail(
    slug: str,
    session: SessionDep,
    user_lat: float | None = Query(default=None, ge=-90, le=90),
    user_lng: float | None = Query(default=None, ge=-180, le=180),
) -> dict[str, Any]:
    hotel = await session.scalar(
        select(Hotel).where(Hotel.slug == slug, Hotel.status == HotelStatus.APPROVED)
    )
    if hotel is None:
        raise NotFoundError("Hotel not found")
    coords = (await hotel_coords(session, [hotel.id])).get(hotel.id)
    distance_from_user = None
    if user_lat is not None and user_lng is not None:
        user_point = cast(func.ST_SetSRID(func.ST_MakePoint(user_lng, user_lat), 4326), Geography)
        d = await session.scalar(
            select(func.ST_Distance(Hotel.location, user_point)).where(Hotel.id == hotel.id)
        )
        distance_from_user = round(float(d) / 1000, 1) if d is not None else None

    lgeom = cast(Landmark.location, Geometry)
    landmarks = [
        {
            "name": n,
            "kind": k,
            "distance_km": round(float(dist) / 1000, 1),
            "lat": float(la),
            "lng": float(lo),
        }
        for n, k, dist, la, lo in await session.execute(
            select(
                Landmark.name,
                Landmark.kind,
                func.ST_Distance(
                    Landmark.location,
                    select(Hotel.location).where(Hotel.id == hotel.id).scalar_subquery(),
                ),
                func.ST_Y(lgeom),
                func.ST_X(lgeom),
            )
            .where(Landmark.city == hotel.city)
            .order_by(
                func.ST_Distance(
                    Landmark.location,
                    select(Hotel.location).where(Hotel.id == hotel.id).scalar_subquery(),
                )
            )
            .limit(6)
        )
    ]
    addons = (
        await session.scalars(
            select(Addon)
            .where(Addon.hotel_id == hotel.id, Addon.is_active.is_(True))
            .order_by(Addon.price)
        )
    ).all()
    amenities_by_cat: dict[str, list[dict[str, Any]]] = {}
    for a in hotel.amenities:
        amenities_by_cat.setdefault(a.category, []).append(
            {"code": a.code, "name": a.name, "icon": a.icon}
        )
    return {
        "id": str(hotel.id),
        "slug": hotel.slug,
        "name": hotel.name,
        "description": hotel.description,
        "star_category": hotel.star_category,
        "property_type": hotel.property_type.value,
        "address": hotel.address_line,
        "city": hotel.city,
        "state": hotel.state,
        "pincode": hotel.pincode,
        "lat": coords[0] if coords else None,
        "lng": coords[1] if coords else None,
        "distance_from_user_km": distance_from_user,
        "contact_phone": hotel.contact_phone,
        "check_in_time": hotel.check_in_time.strftime("%H:%M"),
        "check_out_time": hotel.check_out_time.strftime("%H:%M"),
        "policies": hotel.policies,
        "couple_friendly": hotel.couple_friendly,
        "local_id_accepted": hotel.local_id_accepted,
        "pet_friendly": hotel.pet_friendly,
        "accessible": hotel.accessible,
        "pay_at_hotel": hotel.pay_at_hotel_enabled,
        "part_pay": hotel.part_pay_enabled,
        "part_pay_pct": hotel.part_pay_pct,
        "rating_avg": hotel.rating_avg,
        "rating_count": hotel.rating_count,
        "sub_ratings": hotel.sub_ratings,
        "ai_review_summary": hotel.ai_review_summary,
        "deals": [
            {"name": d.name, "discount_pct": d.discount_pct, "description": describe_deal(d)}
            for d in await active_deals(session, hotel.id)
        ],
        "photos": [
            {"url": p.url, "caption": p.caption} for p in hotel.photos if p.room_type_id is None
        ],
        "amenities": amenities_by_cat,
        "landmarks": landmarks,
        "addons": [
            {
                "id": str(a.id),
                "name": a.name,
                "description": a.description,
                "pricing_unit": a.pricing_unit.value,
                "price": a.price,
            }
            for a in addons
        ],
    }


@router.get("/hotels/{hotel_id}/availability")
async def availability(
    hotel_id: uuid.UUID,
    session: SessionDep,
    check_in: date,
    check_out: date,
    rooms: str | None = Query(default=None, max_length=500),
) -> dict[str, Any]:
    if check_out <= check_in:
        raise AppError("INVALID_DATES", "Check-out must be after check-in.")
    if check_in < date.today():
        raise AppError("INVALID_DATES", "Check-in can't be in the past.")
    if (check_out - check_in).days > 30:
        raise AppError("INVALID_DATES", "Stays are limited to 30 nights.")
    hotel = await get_bookable_hotel(session, hotel_id)
    return await room_availability(
        session, hotel, check_in, check_out, search_service.parse_rooms(rooms)
    )


@router.post("/pricing/quote")
async def quote(data: QuoteRequest, session: SessionDep, user: OptionalUser) -> dict[str, Any]:
    result = await build_quote(session, data, user.id if user else None)
    return result.as_dict()
