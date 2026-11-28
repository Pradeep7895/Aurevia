"""Admin-editable platform settings stored in the `settings` table, with code defaults."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Setting

# GST on accommodation is slab-based on the per-night tariff. These defaults must be verified
# against current Indian GST rules before launch; admins can change them in Settings.
DEFAULTS: dict[str, Any] = {
    "commission_pct": 15,
    "hold_minutes": 10,
    "gst_slabs": [
        {"max_tariff": 750000, "rate_pct": 5},  # tariff <= Rs 7,500 / night
        {"max_tariff": None, "rate_pct": 18},  # above Rs 7,500 / night
    ],
    "addon_gst_pct": 18,
    "child_policy_defaults": [
        {"age_from": 0, "age_to": 5, "charge_type": "free", "price": 0},
        {"age_from": 6, "age_to": 11, "charge_type": "child", "price": 50000},
        {"age_from": 12, "age_to": 17, "charge_type": "adult", "price": 0},
    ],
    "bayesian_c": 20,
    "review_window_days": 60,
    "no_show_cutoff_hour": 12,
    "max_rooms_per_booking": 5,
    "convenience_fee": 0,
}


async def get_setting(session: AsyncSession, key: str) -> Any:
    row = await session.get(Setting, key)
    if row is not None:
        return row.value
    return DEFAULTS[key]


async def get_all(session: AsyncSession) -> dict[str, Any]:
    values = dict(DEFAULTS)
    rows = (await session.scalars(select(Setting))).all()
    values.update({r.key: r.value for r in rows})
    return values


async def set_setting(session: AsyncSession, key: str, value: Any) -> None:
    if key not in DEFAULTS:
        raise KeyError(key)
    row = await session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value
