"""Guest bookings: checkout, my bookings, cancellation, voucher/invoice downloads."""

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from redis.asyncio import Redis
from sqlalchemy import func, or_, select

from app.core import ratelimit
from app.core.deps import CurrentUser, GuestUser, SessionDep
from app.core.errors import AppError
from app.core.redis import get_redis
from app.models import Booking, Hotel
from app.models.enums import BookingStatus, Role
from app.schemas.booking import CancelRequest, CheckoutRequest, CheckoutResponse, StayDates
from app.services import booking as booking_service
from app.services import booking_view, documents

router = APIRouter(tags=["bookings"])
RedisDep = Annotated[Redis, Depends(get_redis)]

TABS = {
    "upcoming": [BookingStatus.CONFIRMED, BookingStatus.CHECKED_IN, BookingStatus.PENDING_PAYMENT],
    "completed": [BookingStatus.CHECKED_OUT, BookingStatus.COMPLETED],
    "cancelled": [
        BookingStatus.CANCELLED_BY_GUEST,
        BookingStatus.CANCELLED_BY_HOTEL,
        BookingStatus.NO_SHOW,
        BookingStatus.EXPIRED,
        BookingStatus.FAILED,
    ],
}


@router.post("/bookings/checkout", response_model=CheckoutResponse)
async def checkout(
    data: CheckoutRequest, user: GuestUser, session: SessionDep, redis: RedisDep
) -> CheckoutResponse:
    if not user.email_verified:
        raise AppError("EMAIL_NOT_VERIFIED", "Verify your email before booking.", 403)
    await ratelimit.enforce(
        redis, f"checkout:{user.id}", 20, 900, "Too many booking attempts. Try again later."
    )
    return await booking_service.checkout(session, user, data)


@router.get("/bookings/me")
async def my_bookings(
    user: GuestUser,
    session: SessionDep,
    tab: str = Query(default="all", pattern="^(all|upcoming|completed|cancelled)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    stmt = select(Booking).where(Booking.guest_user_id == user.id)
    if tab in TABS:
        stmt = stmt.where(Booking.status.in_(TABS[tab]))
        if tab == "upcoming":
            stmt = stmt.where(Booking.check_out >= date.today())
    order = Booking.check_in.asc() if tab == "upcoming" else Booking.created_at.desc()
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.scalars(stmt.order_by(order).offset((page - 1) * page_size).limit(page_size))
    ).all()
    counts = dict(
        (
            await session.execute(
                select(Booking.status, func.count())
                .where(Booking.guest_user_id == user.id)
                .group_by(Booking.status)
            )
        ).all()
    )
    tab_counts = {name: sum(counts.get(s, 0) for s in statuses) for name, statuses in TABS.items()}
    return {
        "items": await booking_view.summaries(session, list(rows)),
        "total": total,
        "page": page,
        "page_size": page_size,
        "counts": tab_counts,
    }


@router.get("/bookings/{code}")
async def booking_detail(code: str, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    booking = await booking_view.get_booking_for(session, code, user)
    return await booking_view.detail(session, booking, with_risk=user.role != Role.GUEST)


@router.get("/bookings/{code}/checkout")
async def resume_checkout(code: str, user: GuestUser, session: SessionDep) -> CheckoutResponse:
    """Re-open payment for a still-pending booking (e.g. after closing the payment window)."""
    booking = await booking_view.get_booking_for(session, code, user)
    return await booking_service.checkout_response(session, booking)


@router.get("/bookings/{code}/cancel-preview")
async def cancel_preview(code: str, user: GuestUser, session: SessionDep) -> dict[str, Any]:
    booking = await booking_view.get_booking_for(session, code, user)
    await session.refresh(booking, ["rooms"])
    return await booking_service.cancellation_preview(session, booking)


@router.post("/bookings/{code}/cancel")
async def cancel(
    code: str, data: CancelRequest, user: GuestUser, session: SessionDep
) -> dict[str, Any]:
    booking = await booking_view.get_booking_for(session, code, user)
    return await booking_service.cancel_booking(session, booking, user.id, data.reason)


@router.post("/bookings/{code}/change-preview")
async def change_preview(
    code: str, data: StayDates, user: GuestUser, session: SessionDep
) -> dict[str, Any]:
    booking = await booking_view.get_booking_for(session, code, user)
    return await booking_service.change_dates(
        session, booking, data.check_in, data.check_out, user.id, apply=False
    )


@router.post("/bookings/{code}/change-dates")
async def change_dates(
    code: str, data: StayDates, user: GuestUser, session: SessionDep
) -> dict[str, Any]:
    booking = await booking_view.get_booking_for(session, code, user)
    return await booking_service.change_dates(
        session, booking, data.check_in, data.check_out, user.id, apply=True
    )


async def _doc_booking(code: str, user: CurrentUser, session: SessionDep) -> tuple[Booking, Hotel]:
    booking = await booking_view.get_booking_for(session, code, user)
    if booking.status in (
        BookingStatus.PENDING_PAYMENT,
        BookingStatus.EXPIRED,
        BookingStatus.FAILED,
    ):
        raise AppError(
            "NOT_CONFIRMED", "Documents are available once the booking is confirmed.", 409
        )
    hotel = await session.get(Hotel, booking.hotel_id)
    assert hotel is not None
    return booking, hotel


@router.get("/bookings/{code}/voucher.pdf")
async def voucher(code: str, user: CurrentUser, session: SessionDep) -> Response:
    booking, hotel = await _doc_booking(code, user, session)
    data = await booking_view.detail(session, booking)
    rooms = [
        {
            "room_type": r["room_type_name"],
            "plan": r["rate_plan_name"],
            "room_number": r["room_number"],
            "floor": r["floor"],
            "floor_band": r["floor_band"],
        }
        for r in data["rooms"]
    ]
    pdf = documents.voucher_pdf(booking, hotel, rooms)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{booking.code}-voucher.pdf"'},
    )


@router.get("/bookings/{code}/invoice.pdf")
async def invoice(code: str, user: CurrentUser, session: SessionDep) -> Response:
    booking, hotel = await _doc_booking(code, user, session)
    return Response(
        documents.invoice_pdf(booking, hotel),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{booking.code}-invoice.pdf"'},
    )


@router.get("/bookings/{code}/calendar.ics")
async def calendar(code: str, user: CurrentUser, session: SessionDep) -> Response:
    booking, hotel = await _doc_booking(code, user, session)
    return Response(
        documents.calendar_ics(booking, hotel),
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="{booking.code}.ics"'},
    )


@router.get("/bookings/search/by-guest")
async def search_my_bookings(
    user: CurrentUser, session: SessionDep, q: str = Query(min_length=2, max_length=50)
) -> list[dict[str, Any]]:
    """Small helper used by the chatbot and hotel desk to find a booking by code or name."""
    stmt = select(Booking).join(Hotel, Hotel.id == Booking.hotel_id)
    like = f"%{q.strip()}%"
    stmt = stmt.where(or_(Booking.code.ilike(like), Hotel.name.ilike(like)))
    if user.role == Role.GUEST:
        stmt = stmt.where(Booking.guest_user_id == user.id)
    elif user.role == Role.HOTEL:
        stmt = stmt.where(Hotel.owner_user_id == user.id)
    rows = (await session.scalars(stmt.order_by(Booking.created_at.desc()).limit(10))).all()
    return await booking_view.summaries(session, list(rows))
