"""Signed-in user extras: notifications and wishlist."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.deps import CurrentUser, GuestUser, SessionDep
from app.core.errors import NotFoundError
from app.models import Hotel, HotelPhoto, Notification, Wishlist
from app.models.enums import HotelStatus

router = APIRouter(tags=["me"])


@router.get("/notifications")
async def list_notifications(
    user: CurrentUser, session: SessionDep, limit: int = Query(default=20, ge=1, le=100)
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
    ).all()
    unread = await session.scalar(
        select(func.count()).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )
    return {
        "items": [
            {
                "id": str(n.id),
                "type": n.type,
                "title": n.title,
                "body": n.body,
                "data": n.data,
                "read_at": n.read_at.isoformat() if n.read_at else None,
                "created_at": n.created_at.isoformat(),
            }
            for n in rows
        ],
        "unread": int(unread or 0),
    }


@router.post("/notifications/{notification_id}/read")
async def mark_read(
    notification_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> dict[str, str]:
    n = await session.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise NotFoundError("Notification not found")
    n.read_at = n.read_at or datetime.now(UTC)
    await session.commit()
    return {"status": "read"}


@router.post("/notifications/read-all")
async def mark_all_read(user: CurrentUser, session: SessionDep) -> dict[str, str]:
    await session.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    await session.commit()
    return {"status": "read"}


@router.get("/wishlist")
async def wishlist(user: GuestUser, session: SessionDep) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(Wishlist, Hotel)
            .join(Hotel, Hotel.id == Wishlist.hotel_id)
            .where(Wishlist.user_id == user.id, Hotel.status == HotelStatus.APPROVED)
            .order_by(Wishlist.created_at.desc())
        )
    ).all()
    out = []
    for w, h in rows:
        photo = await session.scalar(
            select(HotelPhoto.url)
            .where(HotelPhoto.hotel_id == h.id, HotelPhoto.room_type_id.is_(None))
            .order_by(HotelPhoto.sort_order)
            .limit(1)
        )
        out.append(
            {
                "hotel_id": str(h.id),
                "slug": h.slug,
                "name": h.name,
                "city": h.city,
                "star_category": h.star_category,
                "rating_avg": h.rating_avg,
                "rating_count": h.rating_count,
                "photo": photo,
                "added_at": w.created_at.isoformat(),
            }
        )
    return out


@router.post("/wishlist/{hotel_id}", status_code=201)
async def add_to_wishlist(
    hotel_id: uuid.UUID, user: GuestUser, session: SessionDep
) -> dict[str, str]:
    hotel = await session.get(Hotel, hotel_id)
    if hotel is None or hotel.status != HotelStatus.APPROVED:
        raise NotFoundError("Hotel not found")
    session.add(Wishlist(user_id=user.id, hotel_id=hotel_id))
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()  # already saved: idempotent
    return {"status": "saved"}


@router.delete("/wishlist/{hotel_id}")
async def remove_from_wishlist(
    hotel_id: uuid.UUID, user: GuestUser, session: SessionDep
) -> dict[str, str]:
    row = await session.scalar(
        select(Wishlist).where(Wishlist.user_id == user.id, Wishlist.hotel_id == hotel_id)
    )
    if row:
        await session.delete(row)
        await session.commit()
    return {"status": "removed"}
