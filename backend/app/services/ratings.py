"""Hotel rating aggregation and Bayesian ranking score."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Hotel, Review
from app.models.enums import ReviewStatus
from app.services import platform_settings

SUB_RATINGS = ("cleanliness", "location", "staff", "comfort", "value", "food")


def bayesian_score(avg: float, count: int, platform_mean: float, c: float) -> float:
    """(C*m + sum) / (C + n): pulls hotels with few reviews towards the platform mean."""
    if count == 0:
        return 0.0
    return round((c * platform_mean + avg * count) / (c + count), 4)


async def platform_mean_rating(session: AsyncSession) -> float:
    value = await session.scalar(
        select(func.avg(Review.overall)).where(Review.status == ReviewStatus.PUBLISHED)
    )
    return float(value or 0)


async def recompute_hotel_rating(
    session: AsyncSession, hotel: Hotel, platform_mean: float | None = None
) -> None:
    published = Review.status == ReviewStatus.PUBLISHED
    cols = [func.count(Review.id), func.avg(Review.overall)] + [
        func.avg(getattr(Review, s)) for s in SUB_RATINGS
    ]
    row = (await session.execute(select(*cols).where(Review.hotel_id == hotel.id, published))).one()
    count = int(row[0] or 0)
    avg = float(row[1] or 0)
    hotel.rating_count = count
    hotel.rating_avg = round(avg, 2)
    hotel.sub_ratings = {
        name: round(float(v), 2) for name, v in zip(SUB_RATINGS, row[2:], strict=True) if v
    }
    mean = platform_mean if platform_mean is not None else await platform_mean_rating(session)
    c = float(await platform_settings.get_setting(session, "bayesian_c"))
    hotel.bayesian_score = bayesian_score(avg, count, mean, c)
