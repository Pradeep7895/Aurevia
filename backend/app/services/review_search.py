"""Review text search (Postgres full-text) used by the AI assistant and hotel pages.

pgvector embeddings can replace this later (reviews.embedding column is ready); full-text search
keeps the stack light: no model download is needed to run the app.
"""

import uuid
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Hotel, Review
from app.models.enums import HotelStatus, ReviewStatus


def _document() -> Any:
    return func.to_tsvector(
        "english", func.coalesce(Review.title, "") + " " + func.coalesce(Review.body, "")
    )


async def search_reviews(
    session: AsyncSession,
    query: str,
    *,
    lat: float | None = None,
    lng: float | None = None,
    radius_km: float = 25,
    city: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Hotels whose reviews best match `query`, with the matching snippets."""
    tsq = func.websearch_to_tsquery("english", query)
    rank = func.ts_rank(_document(), tsq)
    stmt = (
        select(
            Hotel.id,
            Hotel.name,
            Hotel.slug,
            Hotel.city,
            Hotel.rating_avg,
            Hotel.rating_count,
            func.sum(rank).label("score"),
            func.count(Review.id).label("matches"),
            func.array_agg(Review.body).label("snippets"),
        )
        .join(Review, Review.hotel_id == Hotel.id)
        .where(
            Hotel.status == HotelStatus.APPROVED,
            Review.status == ReviewStatus.PUBLISHED,
            _document().op("@@")(tsq),
        )
        .group_by(Hotel.id)
        .order_by(func.sum(rank).desc(), Hotel.bayesian_score.desc())
        .limit(limit)
    )
    if lat is not None and lng is not None:
        point = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)
        stmt = stmt.where(func.ST_DWithin(Hotel.location, point, radius_km * 1000))
    elif city:
        stmt = stmt.where(Hotel.city.ilike(f"%{city}%"))
    rows = await session.execute(stmt)
    return [
        {
            "hotel_id": str(r.id),
            "name": r.name,
            "slug": r.slug,
            "city": r.city,
            "rating_avg": r.rating_avg,
            "rating_count": r.rating_count,
            "matching_reviews": int(r.matches),
            "snippets": [s[:200] for s in (r.snippets or [])[:3]],
        }
        for r in rows
    ]


async def recent_reviews(
    session: AsyncSession, hotel_id: uuid.UUID, limit: int = 30
) -> list[Review]:
    return list(
        (
            await session.scalars(
                select(Review)
                .where(Review.hotel_id == hotel_id, Review.status == ReviewStatus.PUBLISHED)
                .order_by(Review.created_at.desc())
                .limit(limit)
            )
        ).all()
    )
