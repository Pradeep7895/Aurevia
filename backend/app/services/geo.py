import uuid

from geoalchemy2 import Geometry
from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Hotel


def point(lat: float, lng: float) -> WKTElement:
    return WKTElement(f"POINT({lng} {lat})", srid=4326)


async def hotel_coords(
    session: AsyncSession, hotel_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[float, float]]:
    if not hotel_ids:
        return {}
    geom = func.cast(Hotel.location, Geometry)
    rows = await session.execute(
        select(Hotel.id, func.ST_Y(geom), func.ST_X(geom)).where(
            Hotel.id.in_(hotel_ids), Hotel.location.is_not(None)
        )
    )
    return {r[0]: (float(r[1]), float(r[2])) for r in rows}
