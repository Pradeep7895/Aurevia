"""Booking risk flags from a guest's history, shown to hotels and admins."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking
from app.models.enums import BookingStatus

STAYED = (BookingStatus.CHECKED_IN, BookingStatus.CHECKED_OUT, BookingStatus.COMPLETED)


def assess(no_shows: int, cancellations: int, stays: int) -> dict[str, Any]:
    reasons = []
    if no_shows:
        reasons.append(f"{no_shows} no-show{'s' if no_shows > 1 else ''}")
    if cancellations >= 3 and cancellations > stays:
        reasons.append(f"{cancellations} cancellations vs {stays} stays")
    if no_shows >= 2:
        level = "high"
    elif reasons:
        level = "medium"
    else:
        level = "low"
    return {
        "level": level,
        "reasons": reasons,
        "no_shows": no_shows,
        "cancellations": cancellations,
        "stays": stays,
    }


async def guest_risk(
    session: AsyncSession, user_ids: set[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    if not user_ids:
        return {}
    counts: dict[uuid.UUID, dict[BookingStatus, int]] = {u: {} for u in user_ids}
    rows = await session.execute(
        select(Booking.guest_user_id, Booking.status, func.count())
        .where(Booking.guest_user_id.in_(user_ids))
        .group_by(Booking.guest_user_id, Booking.status)
    )
    for uid, status, n in rows:
        counts[uid][status] = int(n)
    return {
        uid: assess(
            c.get(BookingStatus.NO_SHOW, 0),
            c.get(BookingStatus.CANCELLED_BY_GUEST, 0),
            sum(c.get(s, 0) for s in STAYED),
        )
        for uid, c in counts.items()
    }
