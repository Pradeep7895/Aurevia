"""Hotel-run deals: automatic % discounts for early bird, last-minute and long stays."""

import uuid
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import HotelDeal


def deal_applies(deal: HotelDeal, check_in: date, check_out: date, today: date) -> bool:
    ahead = (check_in - today).days
    nights = (check_out - check_in).days
    return (
        deal.is_active
        and (deal.min_days_ahead is None or ahead >= deal.min_days_ahead)
        and (deal.max_days_ahead is None or ahead <= deal.max_days_ahead)
        and (deal.min_nights is None or nights >= deal.min_nights)
        and (deal.stay_from is None or check_in >= deal.stay_from)
        and (deal.stay_to is None or check_in <= deal.stay_to)
    )


def best_deal(
    deals: list[HotelDeal], check_in: date, check_out: date, today: date
) -> HotelDeal | None:
    """Deals don't stack: the biggest one that applies wins."""
    fits = [d for d in deals if deal_applies(d, check_in, check_out, today)]
    return max(fits, key=lambda d: d.discount_pct, default=None)


def describe(deal: HotelDeal) -> str:
    parts = []
    if deal.min_days_ahead is not None:
        parts.append(f"book {deal.min_days_ahead}+ days ahead")
    if deal.max_days_ahead is not None:
        parts.append(f"check in within {deal.max_days_ahead} days")
    if deal.min_nights is not None:
        parts.append(f"stay {deal.min_nights}+ nights")
    if deal.stay_from or deal.stay_to:
        if deal.stay_from and deal.stay_to:
            parts.append(f"check in between {deal.stay_from:%d %b} and {deal.stay_to:%d %b %Y}")
        elif deal.stay_from:
            parts.append(f"check in from {deal.stay_from:%d %b %Y}")
        else:
            parts.append(f"check in by {deal.stay_to:%d %b %Y}")
    return f"{deal.discount_pct}% off" + (f" when you {', '.join(parts)}" if parts else "")


def deal_out(deal: HotelDeal) -> dict[str, Any]:
    return {
        "id": str(deal.id),
        "name": deal.name,
        "discount_pct": deal.discount_pct,
        "min_days_ahead": deal.min_days_ahead,
        "max_days_ahead": deal.max_days_ahead,
        "min_nights": deal.min_nights,
        "stay_from": deal.stay_from.isoformat() if deal.stay_from else None,
        "stay_to": deal.stay_to.isoformat() if deal.stay_to else None,
        "is_active": deal.is_active,
        "description": describe(deal),
    }


async def active_deals(session: AsyncSession, hotel_id: uuid.UUID) -> list[HotelDeal]:
    today = date.today()
    rows = await session.scalars(
        select(HotelDeal).where(HotelDeal.hotel_id == hotel_id, HotelDeal.is_active.is_(True))
    )
    # a deal whose check-in window is over will never apply again
    return [d for d in rows if d.stay_to is None or d.stay_to >= today]
