"""Admin: hotel approvals and hotel management."""

import uuid
from typing import Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update

from app.api.v1.hotel_manage import hotel_out, onboarding_checklist
from app.core.deps import AdminUser, SessionDep, client_ip
from app.core.errors import AppError, NotFoundError
from app.models import Hotel, HotelDocument, Room, RoomType, User
from app.models.enums import HotelStatus
from app.schemas.common import Page
from app.schemas.hotel import HotelManageOut
from app.services import storage
from app.services.audit import audit
from app.services.email import render, send_email
from app.services.notifications import notify

router = APIRouter(prefix="/admin/hotels", tags=["admin: hotels"])


class AdminHotelRow(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    city: str
    star_category: int
    status: HotelStatus
    owner_name: str
    owner_email: str
    rating_avg: float
    rating_count: int
    rooms: int
    featured: bool
    commission_pct: float | None
    created_at: Any


class AdminHotelDetail(BaseModel):
    hotel: HotelManageOut
    owner: dict[str, Any]
    documents: list[dict[str, Any]]
    checklist: dict[str, bool]
    room_types: int
    rooms: int


class RejectIn(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)


class HotelAdminUpdate(BaseModel):
    commission_pct: float | None = Field(default=None, ge=0, le=50)
    featured: bool | None = None


@router.get("", response_model=Page[AdminHotelRow])
async def list_hotels(
    session: SessionDep,
    _: AdminUser,
    status: HotelStatus | None = None,
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[AdminHotelRow]:
    rooms_sq = (
        select(Room.hotel_id, func.count(Room.id).label("rooms")).group_by(Room.hotel_id).subquery()
    )
    stmt = (
        select(Hotel, User, func.coalesce(rooms_sq.c.rooms, 0))
        .join(User, User.id == Hotel.owner_user_id)
        .outerjoin(rooms_sq, rooms_sq.c.hotel_id == Hotel.id)
    )
    if status:
        stmt = stmt.where(Hotel.status == status)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Hotel.name.ilike(like), Hotel.city.ilike(like), User.email.ilike(like))
        )
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = await session.execute(
        stmt.order_by(Hotel.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )
    items = [
        AdminHotelRow(
            id=h.id,
            name=h.name,
            slug=h.slug,
            city=h.city,
            star_category=h.star_category,
            status=h.status,
            owner_name=u.full_name,
            owner_email=u.email,
            rating_avg=h.rating_avg,
            rating_count=h.rating_count,
            rooms=int(rooms),
            featured=h.featured,
            commission_pct=float(h.commission_pct) if h.commission_pct is not None else None,
            created_at=h.created_at,
        )
        for h, u, rooms in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)


async def _get(session: SessionDep, hotel_id: uuid.UUID) -> Hotel:
    hotel = await session.get(Hotel, hotel_id)
    if hotel is None:
        raise NotFoundError("Hotel not found")
    return hotel


@router.get("/{hotel_id}", response_model=AdminHotelDetail)
async def hotel_detail(hotel_id: uuid.UUID, session: SessionDep, _: AdminUser) -> AdminHotelDetail:
    hotel = await _get(session, hotel_id)
    owner = await session.get(User, hotel.owner_user_id)
    docs = (
        await session.scalars(select(HotelDocument).where(HotelDocument.hotel_id == hotel.id))
    ).all()
    return AdminHotelDetail(
        hotel=await hotel_out(session, hotel),
        owner={
            "id": str(owner.id) if owner else None,
            "name": owner.full_name if owner else "",
            "email": owner.email if owner else "",
            "phone": owner.phone if owner else None,
        },
        documents=[
            {
                "id": str(d.id),
                "doc_type": d.doc_type,
                "file_name": d.file_name,
                "verified": d.verified,
                "url": storage.signed_url(d.file_url),
            }
            for d in docs
        ],
        checklist=await onboarding_checklist(session, hotel),
        room_types=int(
            await session.scalar(select(func.count()).where(RoomType.hotel_id == hotel.id)) or 0
        ),
        rooms=int(await session.scalar(select(func.count()).where(Room.hotel_id == hotel.id)) or 0),
    )


async def _email_owner(session: SessionDep, hotel: Hotel, subject: str, lines: list[str]) -> None:
    owner = await session.get(User, hotel.owner_user_id)
    if owner:
        await send_email(owner.email, subject, render(subject, lines))


@router.post("/{hotel_id}/approve")
async def approve(
    hotel_id: uuid.UUID, session: SessionDep, admin: AdminUser, request: Request
) -> dict[str, str]:
    hotel = await _get(session, hotel_id)
    if hotel.status not in (HotelStatus.PENDING, HotelStatus.SUSPENDED, HotelStatus.REJECTED):
        raise AppError(
            "INVALID_STATUS", f"Can't approve a hotel that is {hotel.status.value}.", 409
        )
    before = hotel.status.value
    hotel.status = HotelStatus.APPROVED
    hotel.rejection_reason = None
    await session.execute(
        update(HotelDocument).where(HotelDocument.hotel_id == hotel.id).values(verified=True)
    )
    audit(
        session,
        admin.id,
        "hotel.approve",
        "hotel",
        hotel.id,
        {"status": before},
        {"status": "approved"},
        client_ip(request),
    )
    notify(
        session,
        hotel.owner_user_id,
        "hotel_approved",
        "Your listing is live!",
        f"{hotel.name} is now visible to guests.",
    )
    await session.commit()
    await _email_owner(
        session,
        hotel,
        "Your listing is approved",
        [f"Good news! {hotel.name} is now live on AUREVIA and guests can book it."],
    )
    return {"status": "approved"}


@router.post("/{hotel_id}/reject")
async def reject(
    hotel_id: uuid.UUID, data: RejectIn, session: SessionDep, admin: AdminUser, request: Request
) -> dict[str, str]:
    hotel = await _get(session, hotel_id)
    if hotel.status != HotelStatus.PENDING:
        raise AppError("INVALID_STATUS", "Only pending hotels can be rejected.", 409)
    hotel.status = HotelStatus.REJECTED
    hotel.rejection_reason = data.reason
    audit(
        session,
        admin.id,
        "hotel.reject",
        "hotel",
        hotel.id,
        None,
        {"reason": data.reason},
        client_ip(request),
    )
    notify(
        session, hotel.owner_user_id, "hotel_rejected", "Your listing needs changes", data.reason
    )
    await session.commit()
    await _email_owner(
        session,
        hotel,
        "Your listing needs changes",
        [
            f"We couldn't approve {hotel.name} yet.",
            f"Reason: {data.reason}",
            "Update your listing and submit it again.",
        ],
    )
    return {"status": "rejected"}


@router.post("/{hotel_id}/suspend")
async def suspend(
    hotel_id: uuid.UUID, data: RejectIn, session: SessionDep, admin: AdminUser, request: Request
) -> dict[str, str]:
    hotel = await _get(session, hotel_id)
    hotel.status = HotelStatus.SUSPENDED
    hotel.rejection_reason = data.reason
    audit(
        session,
        admin.id,
        "hotel.suspend",
        "hotel",
        hotel.id,
        None,
        {"reason": data.reason},
        client_ip(request),
    )
    notify(
        session, hotel.owner_user_id, "hotel_suspended", "Your listing was suspended", data.reason
    )
    await session.commit()
    return {"status": "suspended"}


@router.patch("/{hotel_id}")
async def update_hotel(
    hotel_id: uuid.UUID, data: HotelAdminUpdate, session: SessionDep, admin: AdminUser
) -> dict[str, Any]:
    hotel = await _get(session, hotel_id)
    values = data.model_dump(exclude_unset=True)
    before = {k: getattr(hotel, k) for k in values}
    for k, v in values.items():
        setattr(hotel, k, v)
    audit(
        session,
        admin.id,
        "hotel.admin_update",
        "hotel",
        hotel.id,
        {
            k: (float(v) if v is not None and k == "commission_pct" else v)
            for k, v in before.items()
        },
        values,
    )
    await session.commit()
    return {"id": str(hotel.id), **values}
