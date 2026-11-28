from fastapi import APIRouter
from sqlalchemy import select

from app.core.deps import SessionDep
from app.models import Amenity, CancellationPolicy
from app.schemas.hotel import AmenityOut, CancellationPolicyOut

router = APIRouter(tags=["reference"])


@router.get("/amenities", response_model=list[AmenityOut])
async def list_amenities(session: SessionDep) -> list[Amenity]:
    return list(await session.scalars(select(Amenity).order_by(Amenity.category, Amenity.name)))


@router.get("/cancellation-policies", response_model=list[CancellationPolicyOut])
async def list_policies(session: SessionDep) -> list[CancellationPolicy]:
    return list(await session.scalars(select(CancellationPolicy).order_by(CancellationPolicy.name)))
