"""Exclusive Super Admin operational, finance, triage, and security audit tools."""

from __future__ import annotations

import contextlib
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.config import get_stream_writer
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context import AgentContext, get_ctx
from app.core.errors import AppError
from app.models import (
    AuditLog,
    Booking,
    Hotel,
    HotelCancelRequest,
    Payment,
    Refund,
    Review,
    ReviewReport,
    Room,
    User,
)
from app.models.enums import (
    BookingStatus,
    HotelStatus,
    PaymentStatus,
    RequestStatus,
    Role,
    UserStatus,
)
from app.services import booking_view
from app.services.super_admin import is_authorized_super_admin

Card = dict[str, Any] | None
IST = timedelta(hours=5, minutes=30)


def _rs(paise: int | None) -> str:
    return "n/a" if paise is None else f"₹{paise / 100:,.0f}"


def _clean(value: str | None, limit: int = 240) -> str:
    cleaned = " ".join((value or "").replace("<", "(").replace(">", ")").split())
    return cleaned[:limit]


def _status(text: str) -> None:
    with contextlib.suppress(Exception):
        get_stream_writer()({"type": "tool_status", "text": text})


def _today_ist() -> date:
    return (datetime.now(UTC) + IST).date()


async def _require_super_admin(ctx: AgentContext, session: AsyncSession) -> User:
    """Enforce exclusive Super Admin authorization from live database state."""
    if not ctx.signed_in or ctx.user_id is None or ctx.user_role != Role.ADMIN:
        raise AppError("FORBIDDEN", "Only the authorized Super Admin may run platform tools.", 403)
    user = await session.get(User, ctx.user_id)
    if user is None or not is_authorized_super_admin(user):
        raise AppError("FORBIDDEN", "Only the authorized Super Admin may run platform tools.", 403)
    return user


class OverviewArgs(BaseModel):
    days: int = Field(default=30, ge=1, le=366, description="Lookback window ending today.")
    start_date: str | None = Field(default=None, description="Optional YYYY-MM-DD start.")
    end_date: str | None = Field(default=None, description="Optional YYYY-MM-DD end.")


async def get_platform_overview(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Return platform GMV, commission, bookings, active/pending hotels, and queues."""
    args = OverviewArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Loading platform overview & KPIs…")
    from app.api.v1 import admin as admin_api

    try:
        end = date.fromisoformat(args.end_date) if args.end_date else _today_ist()
        start = (
            date.fromisoformat(args.start_date)
            if args.start_date
            else end - timedelta(days=args.days - 1)
        )
    except ValueError as exc:
        raise AppError("INVALID_DATES", "Dates must use YYYY-MM-DD format.") from exc
    if end < start or (end - start).days > 366:
        raise AppError("INVALID_RANGE", "Choose a valid date range up to 366 days.")

    async with ctx.sessionmaker() as session:
        admin_user = await _require_super_admin(ctx, session)
        data = await admin_api.stats(session, admin_user, start=start, end=end)

    t = data["totals"]
    text = (
        f"Platform overview ({data['start']} to {data['end']}): "
        f"GMV {_rs(t['gmv'])}, Commission {_rs(t['commission'])}, "
        f"{t['bookings']} paid bookings (chatbot: {t['chatbot_bookings']}), "
        f"cancellation rate {t['cancellation_rate']}%. "
        f"Hotels: {t['active_hotels']} active, {t['pending_hotels']} pending approval. "
        f"New users: {t['new_users']}. "
        f"Action queues: {t['pending_cancel_requests']} cancel requests, "
        f"{t['reported_reviews']} reported reviews."
    )
    return text, {
        "card": "admin_overview",
        "data": {
            "start": data["start"],
            "end": data["end"],
            "totals": t,
            "top_hotels": data["top_hotels"][:4],
            "top_cities": data["top_cities"][:4],
        },
    }


class EmptyArgs(BaseModel):
    pass


async def get_admin_action_queues(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Return pending hotel onboarding approvals, cancel requests, and reported reviews."""
    _ = EmptyArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Checking pending admin queues…")

    async with ctx.sessionmaker() as session:
        await _require_super_admin(ctx, session)
        pending_hotels_rows = (
            await session.execute(
                select(Hotel, User.email)
                .join(User, User.id == Hotel.owner_user_id)
                .where(Hotel.status == HotelStatus.PENDING)
                .order_by(Hotel.created_at.asc())
                .limit(10)
            )
        ).all()
        cancel_rows = (
            await session.execute(
                select(HotelCancelRequest, Booking.code, Hotel.name)
                .join(Booking, Booking.id == HotelCancelRequest.booking_id)
                .join(Hotel, Hotel.id == HotelCancelRequest.hotel_id)
                .where(HotelCancelRequest.status == RequestStatus.PENDING)
                .order_by(HotelCancelRequest.created_at.asc())
                .limit(10)
            )
        ).all()
        report_rows = (
            await session.execute(
                select(ReviewReport, Review, Hotel.name)
                .join(Review, Review.id == ReviewReport.review_id)
                .join(Hotel, Hotel.id == Review.hotel_id)
                .where(ReviewReport.status == RequestStatus.PENDING)
                .order_by(ReviewReport.created_at.asc())
                .limit(10)
            )
        ).all()

    pending_hotels = [
        {
            "id": str(h.id),
            "name": _clean(h.name, 100),
            "city": _clean(h.city, 60),
            "star_category": h.star_category,
            "owner_email": owner_email,
        }
        for h, owner_email in pending_hotels_rows
    ]
    cancel_requests = [
        {
            "id": str(req.id),
            "booking_code": code,
            "hotel": _clean(hotel_name, 100),
            "reason": _clean(req.reason, 150),
        }
        for req, code, hotel_name in cancel_rows
    ]
    reported_reviews = [
        {
            "report_id": str(rep.id),
            "review_id": str(rev.id),
            "hotel": _clean(hotel_name, 100),
            "overall": rev.overall,
            "title": _clean(rev.title, 80),
            "reason": _clean(rep.reason, 120),
        }
        for rep, rev, hotel_name in report_rows
    ]
    text = (
        f"Pending queues: {len(pending_hotels)} hotel approval(s), "
        f"{len(cancel_requests)} hotel cancel request(s), "
        f"{len(reported_reviews)} reported review(s)."
    )
    return text, {
        "card": "admin_queues",
        "data": {
            "pending_hotels": pending_hotels,
            "cancel_requests": cancel_requests,
            "reported_reviews": reported_reviews,
        },
    }


class PlatformHotelsArgs(BaseModel):
    status: Literal["all", "pending", "approved", "rejected", "suspended", "draft"] = "all"
    query: str | None = Field(default=None, max_length=80, description="Hotel name, city or email.")
    limit: int = Field(default=10, ge=1, le=20)


async def list_platform_hotels(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """List or search partner hotels across the platform."""
    args = PlatformHotelsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Searching platform hotels…")

    async with ctx.sessionmaker() as session:
        await _require_super_admin(ctx, session)
        rooms_sq = (
            select(Room.hotel_id, func.count(Room.id).label("rooms"))
            .group_by(Room.hotel_id)
            .subquery()
        )
        stmt = (
            select(Hotel, User.email, func.coalesce(rooms_sq.c.rooms, 0))
            .join(User, User.id == Hotel.owner_user_id)
            .outerjoin(rooms_sq, rooms_sq.c.hotel_id == Hotel.id)
        )
        if args.status != "all":
            stmt = stmt.where(Hotel.status == HotelStatus(args.status))
        if args.query:
            like = f"%{args.query.strip()}%"
            stmt = stmt.where(
                or_(Hotel.name.ilike(like), Hotel.city.ilike(like), User.email.ilike(like))
            )
        rows = (
            await session.execute(stmt.order_by(Hotel.created_at.desc()).limit(args.limit))
        ).all()

    items = [
        {
            "id": str(h.id),
            "name": _clean(h.name, 100),
            "city": _clean(h.city, 60),
            "star_category": h.star_category,
            "status": h.status.value,
            "owner_email": owner_email,
            "rooms": int(rooms),
            "rating_avg": h.rating_avg,
            "featured": h.featured,
            "commission_pct": float(h.commission_pct) if h.commission_pct is not None else None,
        }
        for h, owner_email, rooms in rows
    ]
    lines = [
        f"- <untrusted_data>{i['name']}</untrusted_data> ({i['city']}, {i['star_category']}★) "
        f"| {i['status']} | {i['rooms']} rms | owner {i['owner_email']}"
        for i in items
    ]
    text = f"Found {len(items)} hotel(s):\n" + ("\n".join(lines) if lines else "No hotels found.")
    return text, {"card": "admin_hotels", "data": {"items": items}}


class PlatformBookingsArgs(BaseModel):
    status: Literal[
        "all",
        "pending_payment",
        "confirmed",
        "checked_in",
        "checked_out",
        "completed",
        "cancelled",
        "no_show",
    ] = "all"
    query: str | None = Field(
        default=None,
        max_length=80,
        description="Search by booking code, hotel name, guest name, or guest email.",
    )
    limit: int = Field(default=10, ge=1, le=20)


async def list_platform_bookings(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Search or list recent bookings across all hotels on AUREVIA."""
    args = PlatformBookingsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Searching platform bookings…")

    async with ctx.sessionmaker() as session:
        await _require_super_admin(ctx, session)
        stmt = select(Booking).join(Hotel, Hotel.id == Booking.hotel_id)
        if args.status == "cancelled":
            stmt = stmt.where(
                Booking.status.in_(
                    [BookingStatus.CANCELLED_BY_GUEST, BookingStatus.CANCELLED_BY_HOTEL]
                )
            )
        elif args.status != "all":
            stmt = stmt.where(Booking.status == BookingStatus(args.status))
        if args.query:
            like = f"%{args.query.strip()}%"
            stmt = stmt.where(
                or_(
                    Booking.code.ilike(like),
                    Hotel.name.ilike(like),
                    Booking.guest_details["name"].astext.ilike(like),
                    Booking.guest_details["email"].astext.ilike(like),
                )
            )
        rows = (
            await session.scalars(stmt.order_by(Booking.created_at.desc()).limit(args.limit))
        ).all()
        summaries = await booking_view.summaries(session, list(rows)) if rows else []

    items = [
        {
            "code": s["code"],
            "status": s["status"],
            "hotel_name": _clean(s["hotel_name"], 100),
            "guest_name": _clean(s.get("guest_name") or "Guest", 80),
            "check_in": s["check_in"],
            "check_out": s["check_out"],
            "total": s["total"],
            "amount_paid": s["amount_paid"],
        }
        for s in summaries
    ]
    lines = [
        f"- {i['code']} | <untrusted_data>{i['hotel_name']}</untrusted_data> | "
        f"<untrusted_data>{i['guest_name']}</untrusted_data> | "
        f"{i['check_in']}->{i['check_out']} | {i['status']} | {_rs(i['total'])}"
        for i in items
    ]
    text = f"Found {len(items)} booking(s):\n" + (
        "\n".join(lines) if lines else "No bookings found."
    )
    return text, {"card": "admin_bookings", "data": {"items": items}}


class PlatformUsersArgs(BaseModel):
    role: Literal["all", "guest", "hotel", "admin"] = "all"
    status: Literal["all", "active", "suspended"] = "all"
    query: str | None = Field(default=None, max_length=80, description="Name, email or phone.")
    limit: int = Field(default=12, ge=1, le=20)


async def list_platform_users(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Search platform users (never exposes password hashes or raw Google sub)."""
    args = PlatformUsersArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Looking up platform users…")

    async with ctx.sessionmaker() as session:
        await _require_super_admin(ctx, session)
        stmt = select(User)
        if args.role != "all":
            stmt = stmt.where(User.role == Role(args.role))
        if args.status != "all":
            stmt = stmt.where(User.status == UserStatus(args.status))
        if args.query:
            like = f"%{args.query.strip()}%"
            stmt = stmt.where(
                or_(User.email.ilike(like), User.full_name.ilike(like), User.phone.ilike(like))
            )
        rows = (
            await session.scalars(stmt.order_by(User.created_at.desc()).limit(args.limit))
        ).all()

    items = [
        {
            "id": str(u.id),
            "email": u.email,
            "full_name": _clean(u.full_name, 80),
            "role": u.role.value,
            "is_super_admin": u.is_super_admin,
            "status": u.status.value,
            "email_verified": u.email_verified,
            "auth_provider": u.auth_provider,
            "google_linked": u.google_linked,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        }
        for u in rows
    ]
    lines = [
        f"- <untrusted_data>{i['full_name']}</untrusted_data> ({i['email']}) | "
        f"{i['role']}{'/super' if i['is_super_admin'] else ''} | {i['status']} | "
        f"provider={i['auth_provider']}"
        for i in items
    ]
    text = f"Found {len(items)} user(s):\n" + ("\n".join(lines) if lines else "No users found.")
    return text, {"card": "admin_users", "data": {"items": items}}


class PlatformPaymentsArgs(BaseModel):
    status: Literal["all", "captured", "created", "failed"] = "all"
    limit: int = Field(default=10, ge=1, le=20)


async def get_platform_payments_summary(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Inspect recent Razorpay payments, failed transactions, and recent refunds."""
    args = PlatformPaymentsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Loading platform payments & refunds…")

    async with ctx.sessionmaker() as session:
        await _require_super_admin(ctx, session)
        stmt = select(Payment, Booking.code).join(Booking, Booking.id == Payment.booking_id)
        if args.status != "all":
            stmt = stmt.where(Payment.status == PaymentStatus(args.status))
        payment_rows = (
            await session.execute(stmt.order_by(Payment.created_at.desc()).limit(args.limit))
        ).all()
        refund_rows = (
            await session.execute(
                select(Refund, Booking.code)
                .join(Booking, Booking.id == Refund.booking_id)
                .order_by(Refund.created_at.desc())
                .limit(8)
            )
        ).all()

    payments = [
        {
            "id": str(p.id),
            "booking_code": code,
            "amount": p.amount,
            "status": p.status.value,
            "purpose": p.purpose.value,
            "method": p.method,
            "error": _clean(p.error, 120) if p.error else None,
            "created_at": p.created_at.isoformat(),
        }
        for p, code in payment_rows
    ]
    refunds = [
        {
            "id": str(r.id),
            "booking_code": code,
            "amount": r.amount,
            "status": r.status.value,
            "reason": _clean(r.reason, 120),
            "error": _clean(r.error, 120) if r.error else None,
            "created_at": r.created_at.isoformat(),
        }
        for r, code in refund_rows
    ]
    failed_count = sum(1 for p in payments if p["status"] == "failed")
    text = (
        f"Loaded {len(payments)} payment(s) ({failed_count} failed in result) "
        f"and {len(refunds)} recent refund(s)."
    )
    return text, {
        "card": "admin_payments",
        "data": {"payments": payments, "refunds": refunds},
    }


class AuditLogsArgs(BaseModel):
    action: str | None = Field(
        default=None,
        max_length=60,
        description="Filter by action substring e.g. 'super_admin', 'auth.', 'hotel.', 'refund'.",
    )
    outcome: Literal["all", "success", "denied"] = "all"
    limit: int = Field(default=15, ge=1, le=30)


async def search_security_audit_logs(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Query immutable audit_logs for security events, denied logins, and admin changes."""
    args = AuditLogsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Inspecting security & audit logs…")

    async with ctx.sessionmaker() as session:
        await _require_super_admin(ctx, session)
        stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.actor_user_id)
        if args.action:
            stmt = stmt.where(AuditLog.action.ilike(f"%{args.action.strip()}%"))
        if args.outcome != "all":
            stmt = stmt.where(AuditLog.outcome == args.outcome)
        rows = (
            await session.execute(stmt.order_by(AuditLog.created_at.desc()).limit(args.limit))
        ).all()

    items = [
        {
            "id": str(a.id),
            "actor": email or "system",
            "action": a.action,
            "entity": a.entity,
            "entity_id": a.entity_id,
            "outcome": a.outcome,
            "request_id": a.request_id,
            "ip": a.ip,
            "at": a.created_at.isoformat(),
        }
        for a, email in rows
    ]
    lines = [
        f"- [{i['outcome']}] {i['action']} ({i['entity']}) by {i['actor']} "
        f"from {i['ip'] or 'n/a'} at {i['at']}"
        for i in items
    ]
    text = f"Found {len(items)} audit log entry(ies):\n" + (
        "\n".join(lines) if lines else "No matching audit entries."
    )
    return text, {"card": "admin_audit_logs", "data": {"items": items}}


class PayoutsArgs(BaseModel):
    days: int = Field(default=30, ge=1, le=366)
    start_date: str | None = Field(default=None, description="Optional YYYY-MM-DD start.")
    end_date: str | None = Field(default=None, description="Optional YYYY-MM-DD end.")
    limit: int = Field(default=10, ge=1, le=20)


async def get_platform_payouts_summary(config: RunnableConfig, **kwargs: Any) -> tuple[str, Card]:
    """Return gross, commission, and net payable breakdown per hotel."""
    args = PayoutsArgs(**kwargs)
    ctx = get_ctx(config)
    _status("Calculating platform payouts breakdown…")
    from app.api.v1 import admin as admin_api

    try:
        end = date.fromisoformat(args.end_date) if args.end_date else _today_ist()
        start = (
            date.fromisoformat(args.start_date)
            if args.start_date
            else end - timedelta(days=args.days - 1)
        )
    except ValueError as exc:
        raise AppError("INVALID_DATES", "Dates must use YYYY-MM-DD format.") from exc
    if end < start or (end - start).days > 366:
        raise AppError("INVALID_RANGE", "Choose a valid date range up to 366 days.")

    async with ctx.sessionmaker() as session:
        admin_user = await _require_super_admin(ctx, session)
        rows = await admin_api.payout_report(session, admin_user, start=start, end=end)

    trimmed = rows[: args.limit]
    total_gross = sum(int(r["gross"]) for r in rows)
    total_comm = sum(int(r["commission"]) for r in rows)
    total_net = sum(int(r["net_payable"]) for r in rows)
    text = (
        f"Payouts ({start.isoformat()} to {end.isoformat()}) across {len(rows)} hotel(s): "
        f"Gross {_rs(total_gross)}, Commission {_rs(total_comm)}, Net payable {_rs(total_net)}."
    )
    return text, {
        "card": "admin_payouts",
        "data": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "total_gross": total_gross,
            "total_commission": total_comm,
            "total_net": total_net,
            "items": trimmed,
        },
    }


def _tool(fn: Any, schema: type[BaseModel], description: str) -> BaseTool:
    return StructuredTool.from_function(
        coroutine=fn,
        name=fn.__name__,
        description=description,
        args_schema=schema,
        response_format="content_and_artifact",
    )


ADMIN_TOOLS: list[BaseTool] = [
    _tool(
        get_platform_overview,
        OverviewArgs,
        "Platform KPIs (GMV, commission, bookings, cancellation rate, active/pending hotels, "
        "new users, top hotels and cities).",
    ),
    _tool(
        get_admin_action_queues,
        EmptyArgs,
        "Pending hotel onboarding approvals, pending hotel cancel requests, and reported reviews.",
    ),
    _tool(
        list_platform_hotels,
        PlatformHotelsArgs,
        "Search or list partner hotels across the platform by status, name, city or owner email.",
    ),
    _tool(
        list_platform_bookings,
        PlatformBookingsArgs,
        "Search bookings across all hotels by code, hotel name, guest name/email or status.",
    ),
    _tool(
        list_platform_users,
        PlatformUsersArgs,
        "Search platform users (guests, hotel managers, admin) by role, status, email or name.",
    ),
    _tool(
        get_platform_payments_summary,
        PlatformPaymentsArgs,
        "Inspect recent Razorpay payments, failed payment errors, and recent refunds.",
    ),
    _tool(
        search_security_audit_logs,
        AuditLogsArgs,
        "Query security and administrative audit logs (logins, denials, approvals, refunds, "
        "settings updates).",
    ),
    _tool(
        get_platform_payouts_summary,
        PayoutsArgs,
        "Per-hotel gross revenue, commission, and net payable breakdown for a date range.",
    ),
]
