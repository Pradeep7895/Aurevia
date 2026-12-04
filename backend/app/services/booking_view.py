"""Read models for bookings (guest list/detail, also reused by hotel/admin views)."""

import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models import (
    Booking,
    BookingEvent,
    FolioCharge,
    Hotel,
    HotelPhoto,
    Payment,
    RatePlan,
    Refund,
    Review,
    Room,
    RoomType,
    User,
)
from app.models.enums import BookingStatus, Role
from app.services import platform_settings
from app.services.risk import guest_risk


async def get_booking_for(session: AsyncSession, code: str, user: User) -> Booking:
    """Guests see their own bookings, hotels their hotel's, admins all."""
    booking = await session.scalar(select(Booking).where(Booking.code == code.upper()))
    if booking is None:
        raise NotFoundError("Booking not found")
    if user.role == Role.GUEST and booking.guest_user_id != user.id:
        raise NotFoundError("Booking not found")
    if user.role == Role.HOTEL:
        owner = await session.scalar(
            select(Hotel.owner_user_id).where(Hotel.id == booking.hotel_id)
        )
        if owner != user.id:
            raise NotFoundError("Booking not found")
    return booking


async def _hotel_cards(
    session: AsyncSession, hotel_ids: set[uuid.UUID]
) -> dict[uuid.UUID, dict[str, Any]]:
    hotels = (await session.scalars(select(Hotel).where(Hotel.id.in_(hotel_ids)))).all()
    out = {}
    for h in hotels:
        photo = await session.scalar(
            select(HotelPhoto.url)
            .where(HotelPhoto.hotel_id == h.id, HotelPhoto.room_type_id.is_(None))
            .order_by(HotelPhoto.sort_order)
            .limit(1)
        )
        out[h.id] = {"hotel": h, "photo": photo}
    return out


async def summaries(
    session: AsyncSession, bookings: list[Booking], *, with_risk: bool = False
) -> list[dict[str, Any]]:
    """`with_risk` adds the guest's risk flag: for hotel and admin views only, never guests."""
    cards = await _hotel_cards(session, {b.hotel_id for b in bookings})
    risks = await guest_risk(session, {b.guest_user_id for b in bookings}) if with_risk else {}
    reviewed = set(
        (
            await session.scalars(
                select(Review.booking_id).where(Review.booking_id.in_([b.id for b in bookings]))
            )
        ).all()
    )
    window = int(await platform_settings.get_setting(session, "review_window_days"))
    today = date.today()
    out = []
    for b in bookings:
        card = cards[b.hotel_id]
        h: Hotel = card["hotel"]
        can_review = (
            b.status in (BookingStatus.CHECKED_OUT, BookingStatus.COMPLETED)
            and b.id not in reviewed
            and b.check_out >= today - timedelta(days=window)
        )
        out.append(
            {
                "code": b.code,
                "status": b.status.value,
                "hotel_id": str(h.id),
                "hotel_name": h.name,
                "hotel_slug": h.slug,
                "hotel_city": h.city,
                "hotel_photo": card["photo"],
                "check_in": b.check_in.isoformat(),
                "check_out": b.check_out.isoformat(),
                "nights": b.nights,
                "rooms_count": b.rooms_count,
                "adults": b.adults,
                "children": len(b.children_ages or []),
                "total": b.total,
                "amount_paid": b.amount_paid,
                "created_at": b.created_at.isoformat(),
                "can_review": can_review,
                "reviewed": b.id in reviewed,
                "guest_name": (b.guest_details or {}).get("name"),
                **({"guest_risk": risks[b.guest_user_id]} if with_risk else {}),
            }
        )
    return out


async def detail(
    session: AsyncSession, booking: Booking, *, with_risk: bool = False
) -> dict[str, Any]:
    await session.refresh(booking, ["rooms", "addons"])
    summary = (await summaries(session, [booking], with_risk=with_risk))[0]
    hotel = await session.get(Hotel, booking.hotel_id)
    assert hotel is not None
    rt_ids = {r.room_type_id for r in booking.rooms}
    plan_ids = {r.rate_plan_id for r in booking.rooms}
    room_ids = {r.room_id for r in booking.rooms if r.room_id}
    rts = {
        rt.id: rt
        for rt in (await session.scalars(select(RoomType).where(RoomType.id.in_(rt_ids)))).all()
    }
    plans = {
        p.id: p
        for p in (await session.scalars(select(RatePlan).where(RatePlan.id.in_(plan_ids)))).all()
    }
    rooms = {
        r.id: r for r in (await session.scalars(select(Room).where(Room.id.in_(room_ids)))).all()
    }
    payments = (
        await session.scalars(
            select(Payment).where(Payment.booking_id == booking.id).order_by(Payment.created_at)
        )
    ).all()
    refunds = (
        await session.scalars(
            select(Refund).where(Refund.booking_id == booking.id).order_by(Refund.created_at)
        )
    ).all()
    events = (
        await session.scalars(
            select(BookingEvent)
            .where(BookingEvent.booking_id == booking.id)
            .order_by(BookingEvent.created_at)
        )
    ).all()
    folio = (
        await session.scalars(
            select(FolioCharge)
            .where(FolioCharge.booking_id == booking.id)
            .order_by(FolioCharge.created_at)
        )
    ).all()
    room_assigned = booking.status not in (
        BookingStatus.PENDING_PAYMENT,
        BookingStatus.EXPIRED,
        BookingStatus.FAILED,
    )
    return {
        **summary,
        "id": str(booking.id),
        "payment_option": booking.payment_option.value,
        "source": booking.source.value,
        "subtotal": booking.subtotal,
        "discount": booking.discount,
        "tax": booking.tax,
        "amount_payable_now": booking.amount_payable_now,
        "amount_refunded": booking.amount_refunded,
        "extra_charges": booking.extra_charges,
        "balance_due": max(0, booking.total + booking.extra_charges - booking.amount_paid)
        if booking.status
        not in (BookingStatus.CANCELLED_BY_GUEST, BookingStatus.CANCELLED_BY_HOTEL)
        else 0,
        "price_breakdown": booking.price_breakdown,
        "cancellation_policy": booking.cancellation_policy,
        "special_requests": booking.special_requests,
        "request_tags": booking.request_tags,
        "guest_details": booking.guest_details,
        "gst_details": booking.gst_details,
        "traveller_type": booking.traveller_type.value if booking.traveller_type else None,
        "hold_expires_at": booking.hold_expires_at.isoformat() if booking.hold_expires_at else None,
        "confirmed_at": booking.confirmed_at.isoformat() if booking.confirmed_at else None,
        "cancelled_at": booking.cancelled_at.isoformat() if booking.cancelled_at else None,
        "cancel_reason": booking.cancel_reason,
        "checked_in_at": booking.checked_in_at.isoformat() if booking.checked_in_at else None,
        "checked_out_at": booking.checked_out_at.isoformat() if booking.checked_out_at else None,
        "id_verification": booking.id_verification,
        "rooms": [
            {
                "id": str(r.id),
                "room_type_id": str(r.room_type_id),
                "room_type_name": rts[r.room_type_id].name if r.room_type_id in rts else None,
                "rate_plan_id": str(r.rate_plan_id),
                "rate_plan_name": plans[r.rate_plan_id].name if r.rate_plan_id in plans else None,
                "meal_plan": plans[r.rate_plan_id].meal_plan.value
                if r.rate_plan_id in plans
                else None,
                "floor_band": r.floor_band,
                "floor_guaranteed": r.floor_guaranteed,
                "room_id": str(r.room_id) if r.room_id and room_assigned else None,
                "room_number": rooms[r.room_id].room_number
                if r.room_id in rooms and room_assigned
                else None,
                "floor": rooms[r.room_id].floor if r.room_id in rooms and room_assigned else None,
                "adults": r.adults,
                "children_ages": r.children_ages,
                "extra_beds": r.extra_beds,
                "nightly_prices": r.nightly_prices,
                "subtotal": r.subtotal,
            }
            for r in booking.rooms
        ],
        "addons": [
            {"name": a.name, "quantity": a.quantity, "total": a.total} for a in booking.addons
        ],
        "hotel": {
            "id": str(hotel.id),
            "name": hotel.name,
            "slug": hotel.slug,
            "address": hotel.address_line,
            "city": hotel.city,
            "phone": hotel.contact_phone,
            "email": hotel.contact_email,
            "check_in_time": hotel.check_in_time.strftime("%H:%M"),
            "check_out_time": hotel.check_out_time.strftime("%H:%M"),
            "policies": hotel.policies,
        },
        "payments": [
            {
                "id": str(p.id),
                "purpose": p.purpose.value,
                "amount": p.amount,
                "status": p.status.value,
                "method": p.method,
                "order_id": p.razorpay_order_id,
                "payment_id": p.razorpay_payment_id,
                "created_at": p.created_at.isoformat(),
            }
            for p in payments
        ],
        "refunds": [
            {
                "id": str(r.id),
                "amount": r.amount,
                "status": r.status.value,
                "reason": r.reason,
                "created_at": r.created_at.isoformat(),
            }
            for r in refunds
        ],
        "events": [
            {
                "from": e.from_status,
                "to": e.to_status,
                "reason": e.reason,
                "at": e.created_at.isoformat(),
            }
            for e in events
        ],
        "folio": [
            {"description": f.description, "amount": f.amount, "at": f.created_at.isoformat()}
            for f in folio
        ],
    }
