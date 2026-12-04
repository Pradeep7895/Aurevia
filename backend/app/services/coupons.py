import uuid
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Booking, Coupon, CouponRedemption
from app.services.pricing import POINT_VALUE, coupon_discount


async def validate_coupon(
    session: AsyncSession,
    code: str,
    user_id: uuid.UUID | None,
    hotel_id: uuid.UUID,
    subtotal: int,
    *,
    for_update: bool = False,
) -> tuple[Coupon, int]:
    stmt = select(Coupon).where(func.upper(Coupon.code) == code.upper())
    if for_update:
        stmt = stmt.with_for_update()
    coupon = await session.scalar(stmt)
    today = date.today()
    if coupon is None or not coupon.is_active:
        raise AppError("INVALID_COUPON", "This coupon code isn't valid.")
    if coupon.hotel_id and coupon.hotel_id != hotel_id:
        raise AppError("INVALID_COUPON", "This coupon isn't valid for this hotel.")
    if (coupon.valid_from and today < coupon.valid_from) or (
        coupon.valid_to and today > coupon.valid_to
    ):
        raise AppError("INVALID_COUPON", "This coupon has expired or isn't active yet.")
    if coupon.usage_limit is not None and coupon.used_count >= coupon.usage_limit:
        raise AppError("INVALID_COUPON", "This coupon has been fully used.")
    if user_id is not None:
        used = await session.scalar(
            select(func.count()).where(
                CouponRedemption.coupon_id == coupon.id, CouponRedemption.user_id == user_id
            )
        )
        if (used or 0) >= coupon.per_user_limit:
            raise AppError("INVALID_COUPON", "You've already used this coupon.")
    if subtotal < coupon.min_amount:
        raise AppError(
            "INVALID_COUPON",
            f"Spend at least ₹{coupon.min_amount // 100:,} to use this coupon.",
        )
    amount = coupon_discount(
        subtotal, coupon.discount_type.value, coupon.value, coupon.max_discount, coupon.min_amount
    )
    return coupon, amount


async def reserve_coupon(session: AsyncSession, coupon: Coupon, booking: Booking) -> None:
    """Reserve a coupon slot at checkout so concurrent requests respect quota limits."""
    coupon.used_count += 1
    session.add(
        CouponRedemption(
            coupon_id=coupon.id,
            user_id=booking.guest_user_id,
            booking_id=booking.id,
            amount=booking.discount
            - booking.points_redeemed * POINT_VALUE
            - int(((booking.price_breakdown or {}).get("deal") or {}).get("amount", 0)),
        )
    )


async def release_coupon(session: AsyncSession, booking: Booking) -> None:
    """Release a reserved coupon slot when an unpaid booking hold expires, fails, or cancels."""
    if booking.coupon_id is None:
        return
    coupon = await session.get(Coupon, booking.coupon_id, with_for_update=True)
    deleted = await session.scalar(
        delete(CouponRedemption)
        .where(CouponRedemption.booking_id == booking.id)
        .returning(CouponRedemption.id)
    )
    if deleted is not None and coupon is not None:
        coupon.used_count = max(0, coupon.used_count - 1)
