"""Background jobs run by the ARQ worker (see worker.py for schedules)."""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.models import Booking, Hotel, Payment, User
from app.models.enums import BookingStatus, PaymentStatus, Role
from app.services import booking as booking_service
from app.services import booking_view, documents
from app.services.booking_state import transition
from app.services.email import render, send_email
from app.services.notifications import notify, notify_admins

logger = logging.getLogger(__name__)


def _sm(ctx: dict[str, Any]) -> async_sessionmaker[AsyncSession]:
    sm: async_sessionmaker[AsyncSession] = ctx["sessionmaker"]
    return sm


def _money(paise: int) -> str:
    return f"₹{paise / 100:,.0f}"


async def _guest_email(session: AsyncSession, booking: Booking) -> str | None:
    """The account's own (verified) address. guest_details.email is typed freely at checkout,
    so mailing it would let anyone send platform email to any address."""
    guest = await session.get(User, booking.guest_user_id)
    return guest.email if guest else None


async def expire_holds(ctx: dict[str, Any]) -> int:
    async with _sm(ctx)() as session:
        n = await booking_service.expire_holds(session)
    if n:
        logger.info("Expired %d unpaid bookings", n)
    return n


async def send_booking_email(ctx: dict[str, Any], booking_id: str, kind: str) -> None:
    async with _sm(ctx)() as session:
        booking = await session.get(Booking, uuid.UUID(booking_id))
        if booking is None:
            return
        hotel = await session.get(Hotel, booking.hotel_id)
        assert hotel is not None
        to = await _guest_email(session, booking)
        name = booking.guest_details.get("name", "there")
        url = f"{get_settings().app_base_url}/bookings/{booking.code}"
        dates = f"{booking.check_in:%a %d %b} - {booking.check_out:%a %d %b %Y}"
        attachments = None
        if kind == "confirmed":
            detail = await booking_view.detail(session, booking)
            rooms = [
                {
                    "room_type": r["room_type_name"],
                    "plan": r["rate_plan_name"],
                    "room_number": r["room_number"],
                    "floor": r["floor"],
                    "floor_band": r["floor_band"],
                }
                for r in detail["rooms"]
            ]
            attachments = [
                (
                    f"{booking.code}-voucher.pdf",
                    documents.voucher_pdf(booking, hotel, rooms),
                    "application/pdf",
                )
            ]
            subject = f"Booking confirmed · {hotel.name} · {booking.code}"
            lines = [
                f"Hi {name}, your stay is confirmed!",
                f"{hotel.name}, {hotel.city}",
                f"{dates} · {booking.nights} night(s)",
                f"Total {_money(booking.total)} · Paid {_money(booking.amount_paid)}",
                "Your voucher is attached. Show its QR code at check-in.",
            ]
        elif kind == "cancelled":
            subject = f"Booking cancelled · {booking.code}"
            lines = [
                f"Hi {name}, your booking at {hotel.name} ({dates}) has been cancelled.",
                f"Refund: {_money(booking.amount_refunded)}. Refunds usually reach you in 5-7 working days."
                if booking.amount_refunded
                else "No refund applies under the cancellation policy.",
            ]
        elif kind == "changed":
            subject = f"New dates confirmed · {hotel.name} · {booking.code}"
            due = booking.total + booking.extra_charges - booking.amount_paid  # as booking_view
            lines = [
                f"Hi {name}, your stay has moved to {dates} · {booking.nights} night(s).",
                f"New total {_money(booking.total)}"
                + (f" · {_money(due)} due at the hotel" if due > 0 else ""),
                "Any refund for a cheaper stay reaches you in 5-7 working days.",
            ]
        elif kind == "failed":
            subject = f"We couldn't complete booking {booking.code}"
            lines = [
                f"Hi {name}, the rooms you chose at {hotel.name} were taken while you were paying.",
                f"Your payment of {_money(booking.amount_refunded)} is being refunded in full.",
            ]
        else:
            return
        if to:
            await send_email(
                to, subject, render(subject, lines, ("View booking", url)), attachments
            )
        if kind == "confirmed" and hotel.contact_email:
            await send_email(
                hotel.contact_email,
                f"New booking {booking.code}",
                render(
                    f"New booking {booking.code}",
                    [
                        f"{name} · {dates}",
                        f"{booking.rooms_count} room(s) · {booking.adults} adult(s)"
                        + (
                            f", {len(booking.children_ages)} child(ren)"
                            if booking.children_ages
                            else ""
                        ),
                        f"Special requests: {booking.special_requests}"
                        if booking.special_requests
                        else "",
                    ],
                    (
                        "Open dashboard",
                        f"{get_settings().app_base_url}/hotel/bookings/{booking.code}",
                    ),
                ),
            )


async def complete_stays(ctx: dict[str, Any]) -> int:
    """CHECKED_OUT -> COMPLETED after 2 hours, then ask for a review."""
    cutoff = datetime.now(UTC) - timedelta(hours=2)
    async with _sm(ctx)() as session:
        rows = (
            await session.scalars(
                select(Booking).where(
                    Booking.status == BookingStatus.CHECKED_OUT, Booking.checked_out_at < cutoff
                )
            )
        ).all()
        for b in rows:
            await transition(session, b, BookingStatus.COMPLETED, None, "auto-complete")
            guest = await session.get(User, b.guest_user_id)
            if guest:
                points = b.amount_paid // 10000  # 1 point per Rs 100 paid
                guest.loyalty_points += points
                if points:
                    notify(
                        session,
                        guest.id,
                        "loyalty",
                        f"You earned {points} points",
                        f"Thanks for staying with us ({b.code}).",
                    )
        await session.commit()
    return len(rows)


async def review_requests(ctx: dict[str, Any]) -> int:
    async with _sm(ctx)() as session:
        rows = (
            await session.scalars(
                select(Booking).where(
                    Booking.status.in_([BookingStatus.CHECKED_OUT, BookingStatus.COMPLETED]),
                    Booking.review_requested.is_(False),
                )
            )
        ).all()
        for b in rows:
            hotel = await session.get(Hotel, b.hotel_id)
            name = hotel.name if hotel else "your hotel"
            url = f"{get_settings().app_base_url}/bookings/{b.code}/review"
            notify(
                session,
                b.guest_user_id,
                "review_request",
                f"How was {name}?",
                "Your review helps other travellers.",
                {"code": b.code},
            )
            if to := await _guest_email(session, b):
                await send_email(
                    to,
                    f"How was your stay at {name}?",
                    render(
                        f"How was {name}?",
                        ["Tell other travellers about your stay. It takes a minute."],
                        ("Write a review", url),
                    ),
                )
            b.review_requested = True
        await session.commit()
    return len(rows)


async def checkin_reminders(ctx: dict[str, Any]) -> int:
    tomorrow = date.today() + timedelta(days=1)
    async with _sm(ctx)() as session:
        rows = (
            await session.scalars(
                select(Booking).where(
                    Booking.status == BookingStatus.CONFIRMED,
                    Booking.check_in == tomorrow,
                    Booking.reminder_sent.is_(False),
                )
            )
        ).all()
        for b in rows:
            hotel = await session.get(Hotel, b.hotel_id)
            if hotel is None:
                continue
            notify(
                session,
                b.guest_user_id,
                "checkin_reminder",
                f"Check-in tomorrow at {hotel.name}",
                f"From {hotel.check_in_time:%H:%M}. Carry a photo ID.",
                {"code": b.code},
            )
            if to := await _guest_email(session, b):
                await send_email(
                    to,
                    f"See you tomorrow at {hotel.name}",
                    render(
                        "Your stay starts tomorrow",
                        [
                            f"{hotel.name}, {hotel.address_line}, {hotel.city}",
                            f"Check-in from {hotel.check_in_time:%H:%M}. Please carry a government photo ID.",
                        ],
                        ("View booking", f"{get_settings().app_base_url}/bookings/{b.code}"),
                    ),
                )
            b.reminder_sent = True
        await session.commit()
    return len(rows)


async def hotel_morning_summary(ctx: dict[str, Any]) -> int:
    today = date.today()
    async with _sm(ctx)() as session:
        hotels = (await session.scalars(select(Hotel).where(Hotel.status == "approved"))).all()
        sent = 0
        for hotel in hotels:
            arrivals = await session.scalar(
                select(func.count()).where(
                    Booking.hotel_id == hotel.id,
                    Booking.check_in == today,
                    Booking.status == BookingStatus.CONFIRMED,
                )
            )
            departures = await session.scalar(
                select(func.count()).where(
                    Booking.hotel_id == hotel.id,
                    Booking.check_out == today,
                    Booking.status == BookingStatus.CHECKED_IN,
                )
            )
            if not arrivals and not departures:
                continue
            notify(
                session,
                hotel.owner_user_id,
                "daily_summary",
                "Today at your property",
                f"{arrivals} arrival(s), {departures} departure(s)",
            )
            sent += 1
        await session.commit()
    return sent


async def reconcile_payments(ctx: dict[str, Any]) -> int:
    """Flag captured payments whose booking isn't confirmed, and confirm if possible."""
    async with _sm(ctx)() as session:
        rows = (
            await session.execute(
                select(Payment, Booking)
                .join(Booking, Booking.id == Payment.booking_id)
                .where(
                    Payment.status == PaymentStatus.CAPTURED,
                    Booking.status.in_([BookingStatus.PENDING_PAYMENT, BookingStatus.EXPIRED]),
                )
            )
        ).all()
        for _payment, booking in rows:
            await booking_service.confirm_booking(session, booking.id)
        if rows:
            await notify_admins(
                session,
                "reconciliation",
                f"{len(rows)} payment(s) reconciled",
                "Captured payments without a confirmed booking were processed.",
            )
            await session.commit()
    return len(rows)


async def notify_no_show_candidates(ctx: dict[str, Any]) -> int:
    """Tell hotels which arrivals from yesterday never checked in (they decide on no-show)."""
    yesterday = date.today() - timedelta(days=1)
    async with _sm(ctx)() as session:
        rows = (
            await session.scalars(
                select(Booking).where(
                    Booking.status == BookingStatus.CONFIRMED, Booking.check_in <= yesterday
                )
            )
        ).all()
        by_hotel: dict[uuid.UUID, int] = {}
        for b in rows:
            by_hotel[b.hotel_id] = by_hotel.get(b.hotel_id, 0) + 1
        for hotel_id, n in by_hotel.items():
            owner = await session.scalar(select(Hotel.owner_user_id).where(Hotel.id == hotel_id))
            if owner:
                notify(
                    session,
                    owner,
                    "no_show_candidates",
                    f"{n} guest(s) haven't checked in",
                    "Mark them as no-show or check them in from the bookings page.",
                )
        await session.commit()
    return len(rows)


async def admin_digest(ctx: dict[str, Any]) -> None:
    async with _sm(ctx)() as session:
        pending = await session.scalar(select(func.count()).where(Hotel.status == "pending"))
        if pending:
            admins = (await session.scalars(select(User).where(User.role == Role.ADMIN))).all()
            for a in admins:
                notify(session, a.id, "pending_hotels", f"{pending} hotel(s) awaiting approval")
            await session.commit()
