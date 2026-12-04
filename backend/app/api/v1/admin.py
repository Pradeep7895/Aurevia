"""Admin: platform analytics, users, bookings, payments, reviews, coupons, settings, audit."""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, or_, select

from app.api.v1.reviews import HELD_REASON, REVIEW_POINTS
from app.core.deps import AdminUser, RecentSuperAdmin, SessionDep, client_ip
from app.core.errors import AppError, NotFoundError
from app.models import (
    Amenity,
    AuditLog,
    Booking,
    CancellationPolicy,
    Coupon,
    Hotel,
    HotelCancelRequest,
    Landmark,
    LedgerEntry,
    Payment,
    Refund,
    Review,
    ReviewReport,
    User,
)
from app.models.enums import (
    BookingStatus,
    DiscountType,
    HotelStatus,
    PaymentStatus,
    RefundStatus,
    RequestStatus,
    ReviewStatus,
    Role,
    UserStatus,
)
from app.services import auth as auth_service
from app.services import booking as booking_service
from app.services import booking_view, payments, platform_settings
from app.services.audit import audit, audit_isolated
from app.services.geo import point
from app.services.notifications import notify
from app.services.ratings import recompute_hotel_rating
from app.services.tasks import enqueue

router = APIRouter(prefix="/admin", tags=["admin"])
PAID = [
    BookingStatus.CONFIRMED,
    BookingStatus.CHECKED_IN,
    BookingStatus.CHECKED_OUT,
    BookingStatus.COMPLETED,
]


# ------------------------------------------------------------------ stats


@router.get("/stats")
async def stats(
    session: SessionDep, _: AdminUser, start: date | None = None, end: date | None = None
) -> dict[str, Any]:
    end = end or date.today()
    start = start or end - timedelta(days=29)
    in_range = (func.date(Booking.created_at) >= start, func.date(Booking.created_at) <= end)
    bookings = (await session.scalars(select(Booking).where(*in_range))).all()
    paid = [b for b in bookings if b.status in PAID]
    cancelled = [
        b
        for b in bookings
        if b.status in (BookingStatus.CANCELLED_BY_GUEST, BookingStatus.CANCELLED_BY_HOTEL)
    ]
    commission = int(
        await session.scalar(
            select(func.coalesce(func.sum(LedgerEntry.commission), 0)).where(
                func.date(LedgerEntry.created_at) >= start, func.date(LedgerEntry.created_at) <= end
            )
        )
        or 0
    )
    series: dict[str, dict[str, int]] = defaultdict(lambda: {"bookings": 0, "gmv": 0})
    for b in paid:
        key = b.created_at.date().isoformat()
        series[key]["bookings"] += 1
        series[key]["gmv"] += b.total
    days = []
    d = start
    while d <= end:
        days.append({"date": d.isoformat(), **series.get(d.isoformat(), {"bookings": 0, "gmv": 0})})
        d += timedelta(days=1)
    hotel_ids = {b.hotel_id for b in paid}
    hotels = {
        h.id: h for h in (await session.scalars(select(Hotel).where(Hotel.id.in_(hotel_ids)))).all()
    }
    by_hotel: dict[uuid.UUID, int] = defaultdict(int)
    by_city: dict[str, int] = defaultdict(int)
    for b in paid:
        by_hotel[b.hotel_id] += b.total
        if b.hotel_id in hotels:
            by_city[hotels[b.hotel_id].city] += b.total
    status_counts = dict(
        (
            await session.execute(
                select(Booking.status, func.count()).where(*in_range).group_by(Booking.status)
            )
        ).all()
    )
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "totals": {
            "bookings": len(paid),
            "gmv": sum(b.total for b in paid),
            "commission": commission,
            "cancellation_rate": round(
                len(cancelled) * 100 / max(1, len(paid) + len(cancelled)), 1
            ),
            "active_hotels": int(
                await session.scalar(
                    select(func.count()).where(Hotel.status == HotelStatus.APPROVED)
                )
                or 0
            ),
            "pending_hotels": int(
                await session.scalar(
                    select(func.count()).where(Hotel.status == HotelStatus.PENDING)
                )
                or 0
            ),
            "new_users": int(
                await session.scalar(
                    select(func.count()).where(
                        func.date(User.created_at) >= start, func.date(User.created_at) <= end
                    )
                )
                or 0
            ),
            "chatbot_bookings": sum(1 for b in paid if b.source.value == "chatbot"),
            "pending_cancel_requests": int(
                await session.scalar(
                    select(func.count()).where(HotelCancelRequest.status == RequestStatus.PENDING)
                )
                or 0
            ),
            "reported_reviews": int(
                await session.scalar(
                    select(func.count()).where(ReviewReport.status == RequestStatus.PENDING)
                )
                or 0
            ),
        },
        "series": days,
        "top_hotels": [
            {"hotel_id": str(hid), "name": hotels[hid].name, "city": hotels[hid].city, "gmv": v}
            for hid, v in sorted(by_hotel.items(), key=lambda x: -x[1])[:5]
            if hid in hotels
        ],
        "top_cities": [
            {"city": c, "gmv": v} for c, v in sorted(by_city.items(), key=lambda x: -x[1])[:5]
        ],
        "status_breakdown": {s.value: int(n) for s, n in status_counts.items()},
    }


# ------------------------------------------------------------------ users


def _user_row(u: User) -> dict[str, Any]:
    return {
        "id": str(u.id),
        "email": u.email,
        "full_name": u.full_name,
        "phone": u.phone,
        "role": u.role.value,
        "status": u.status.value,
        "email_verified": u.email_verified,
        "created_at": u.created_at.isoformat(),
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
    }


@router.get("/users")
async def list_users(
    session: SessionDep,
    _: AdminUser,
    q: str | None = Query(default=None, max_length=100),
    role: Role | None = None,
    status: UserStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    stmt = select(User)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(User.email.ilike(like), User.full_name.ilike(like), User.phone.ilike(like))
        )
    if role:
        stmt = stmt.where(User.role == role)
    if status:
        stmt = stmt.where(User.status == status)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.scalars(
            stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    return {
        "items": [_user_row(u) for u in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/users/{user_id}")
async def user_detail(user_id: uuid.UUID, session: SessionDep, _: AdminUser) -> dict[str, Any]:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    bookings = (
        await session.scalars(
            select(Booking)
            .where(Booking.guest_user_id == user.id)
            .order_by(Booking.created_at.desc())
            .limit(50)
        )
    ).all()
    hotel = await session.scalar(select(Hotel).where(Hotel.owner_user_id == user.id))
    return {
        **_user_row(user),
        "loyalty_points": user.loyalty_points,
        "bookings": await booking_view.summaries(session, list(bookings), with_risk=True),
        "hotel": {"id": str(hotel.id), "name": hotel.name, "status": hotel.status.value}
        if hotel
        else None,
    }


class UserUpdate(BaseModel):
    status: UserStatus | None = None
    email_verified: bool | None = None


@router.patch("/users/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    data: UserUpdate,
    session: SessionDep,
    admin: RecentSuperAdmin,
    request: Request,
) -> dict[str, Any]:
    user = await session.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")
    if (user.id == admin.id or user.is_super_admin) and data.status == UserStatus.SUSPENDED:
        raise AppError("SELF_SUSPEND", "You can't suspend the Super Admin account.")
    before = {"status": user.status.value, "email_verified": user.email_verified}
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(user, k, v)
    if user.status != UserStatus.ACTIVE:
        await auth_service.revoke_all_refresh_tokens(session, user.id)
    audit(
        session,
        admin.id,
        "user.update",
        "user",
        user.id,
        before,
        data.model_dump(mode="json", exclude_unset=True),
        client_ip(request),
    )
    await session.commit()
    return _user_row(user)


class AdminCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)


@router.post("/users", status_code=201)
async def create_admin(
    data: AdminCreate, session: SessionDep, admin: RecentSuperAdmin, request: Request
) -> dict[str, Any]:
    _ = (data, session)
    await audit_isolated(
        getattr(request.app.state, "sessionmaker", None),
        admin.id,
        "user.create_admin_denied",
        "user",
        None,
        after={"email": data.email.lower(), "reason": "super_admin_exclusive"},
        ip=client_ip(request),
        outcome="denied",
    )
    raise AppError(
        "SUPER_ADMIN_EXCLUSIVE",
        "Additional Super Admin accounts cannot be created; only the configured "
        "Super Admin Google identity is permitted.",
        403,
    )


# ------------------------------------------------------------------ bookings


@router.get("/bookings")
async def list_bookings(
    session: SessionDep,
    _: AdminUser,
    status: BookingStatus | None = None,
    q: str | None = Query(default=None, max_length=100),
    hotel_id: uuid.UUID | None = None,
    start: date | None = None,
    end: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    stmt = select(Booking).join(Hotel, Hotel.id == Booking.hotel_id)
    if status:
        stmt = stmt.where(Booking.status == status)
    if hotel_id:
        stmt = stmt.where(Booking.hotel_id == hotel_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Booking.code.ilike(like),
                Hotel.name.ilike(like),
                Booking.guest_details["name"].astext.ilike(like),
                Booking.guest_details["email"].astext.ilike(like),
            )
        )
    if start:
        stmt = stmt.where(func.date(Booking.created_at) >= start)
    if end:
        stmt = stmt.where(func.date(Booking.created_at) <= end)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.scalars(
            stmt.order_by(Booking.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    return {
        "items": await booking_view.summaries(session, list(rows), with_risk=True),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


class AdminCancelIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    full_refund: bool = True


async def _booking(session: SessionDep, code: str) -> Booking:
    booking = await session.scalar(select(Booking).where(Booking.code == code.upper()))
    if booking is None:
        raise NotFoundError("Booking not found")
    return booking


@router.post("/bookings/{code}/cancel")
async def admin_cancel(
    code: str, data: AdminCancelIn, session: SessionDep, admin: RecentSuperAdmin, request: Request
) -> dict[str, Any]:
    booking = await _booking(session, code)
    if booking.status not in (BookingStatus.CONFIRMED, BookingStatus.PENDING_PAYMENT):
        raise AppError("INVALID_STATUS", "Only upcoming bookings can be cancelled.", 409)
    audit(
        session,
        admin.id,
        "booking.admin_cancel",
        "booking",
        booking.id,
        None,
        data.model_dump(),
        client_ip(request),
    )
    return await booking_service.cancel_booking(
        session,
        booking,
        admin.id,
        f"Cancelled by support: {data.reason}",
        by_hotel=data.full_refund,
    )


class RefundIn(BaseModel):
    amount: int = Field(gt=0)
    reason: str = Field(min_length=5, max_length=200)


@router.post("/bookings/{code}/refund")
async def admin_refund(
    code: str, data: RefundIn, session: SessionDep, admin: RecentSuperAdmin, request: Request
) -> dict[str, Any]:
    booking = await _booking(session, code)
    refundable = booking.amount_paid - booking.amount_refunded
    if data.amount > refundable:
        raise AppError("REFUND_TOO_LARGE", f"At most ₹{refundable / 100:,.0f} can be refunded.")
    refunds = await payments.refund(session, booking, data.amount, data.reason, admin.id)
    audit(
        session,
        admin.id,
        "booking.refund",
        "booking",
        booking.id,
        None,
        data.model_dump(),
        client_ip(request),
    )
    notify(
        session,
        booking.guest_user_id,
        "refund",
        f"Refund for {booking.code}",
        f"₹{data.amount / 100:,.0f} is on its way.",
        {"code": booking.code},
    )
    await session.commit()
    return {
        "refunded": sum(r.amount for r in refunds if r.status != RefundStatus.FAILED),
        "count": len(refunds),
    }


@router.get("/cancel-requests")
async def cancel_requests(
    session: SessionDep, _: AdminUser, status: RequestStatus = RequestStatus.PENDING
) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(HotelCancelRequest, Booking, Hotel)
            .join(Booking, Booking.id == HotelCancelRequest.booking_id)
            .join(Hotel, Hotel.id == HotelCancelRequest.hotel_id)
            .where(HotelCancelRequest.status == status)
            .order_by(HotelCancelRequest.created_at.desc())
        )
    ).all()
    return [
        {
            "id": str(r.id),
            "booking_code": b.code,
            "hotel": h.name,
            "guest": (b.guest_details or {}).get("name"),
            "check_in": b.check_in.isoformat(),
            "reason": r.reason,
            "status": r.status.value,
            "created_at": r.created_at.isoformat(),
        }
        for r, b, h in rows
    ]


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=500)


@router.post("/cancel-requests/{request_id}")
async def decide_cancel_request(
    request_id: uuid.UUID, data: DecisionIn, session: SessionDep, admin: RecentSuperAdmin
) -> dict[str, Any]:
    req = await session.get(HotelCancelRequest, request_id)
    if req is None or req.status != RequestStatus.PENDING:
        raise NotFoundError("Request not found")
    req.status = RequestStatus.APPROVED if data.approve else RequestStatus.REJECTED
    req.decided_by = admin.id
    req.decided_at = datetime.now(UTC)
    booking = await session.get(Booking, req.booking_id)
    assert booking is not None
    owner = await session.scalar(select(Hotel.owner_user_id).where(Hotel.id == req.hotel_id))
    if owner:
        notify(
            session,
            owner,
            "cancel_request_decided",
            f"Cancellation request {'approved' if data.approve else 'rejected'} ({booking.code})",
            data.note or "",
        )
    audit(
        session,
        admin.id,
        "booking.cancel_request_decision",
        "booking",
        booking.id,
        None,
        {"approve": data.approve, "note": data.note},
    )
    if data.approve and booking.status == BookingStatus.CONFIRMED:
        return await booking_service.cancel_booking(
            session, booking, admin.id, f"Hotel cancelled: {req.reason}", by_hotel=True
        )
    await session.commit()
    return {"status": req.status.value}


# ------------------------------------------------------------------ payments


@router.get("/payments")
async def list_payments(
    session: SessionDep,
    _: AdminUser,
    status: PaymentStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    stmt = select(Payment, Booking.code).join(Booking, Booking.id == Payment.booking_id)
    if status:
        stmt = stmt.where(Payment.status == status)
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.execute(
            stmt.order_by(Payment.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    refunds = (
        await session.execute(
            select(Refund, Booking.code)
            .join(Booking, Booking.id == Refund.booking_id)
            .order_by(Refund.created_at.desc())
            .limit(50)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(p.id),
                "booking_code": code,
                "amount": p.amount,
                "status": p.status.value,
                "purpose": p.purpose.value,
                "method": p.method,
                "order_id": p.razorpay_order_id,
                "payment_id": p.razorpay_payment_id,
                "error": p.error,
                "created_at": p.created_at.isoformat(),
            }
            for p, code in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "refunds": [
            {
                "id": str(r.id),
                "booking_code": code,
                "amount": r.amount,
                "status": r.status.value,
                "reason": r.reason,
                "error": r.error,
                "created_at": r.created_at.isoformat(),
            }
            for r, code in refunds
        ],
    }


# ------------------------------------------------------------------ reviews


@router.get("/reviews/reported")
async def reported_reviews(session: SessionDep, _: AdminUser) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(ReviewReport, Review, Hotel.name)
            .join(Review, Review.id == ReviewReport.review_id)
            .join(Hotel, Hotel.id == Review.hotel_id)
            .where(ReviewReport.status == RequestStatus.PENDING)
            .order_by(ReviewReport.created_at.desc())
        )
    ).all()
    return [
        {
            "report_id": str(rep.id),
            "review_id": str(rev.id),
            "hotel": hotel,
            "reason": rep.reason,
            "title": rev.title,
            "body": rev.body,
            "overall": rev.overall,
            "status": rev.status.value,
            "created_at": rep.created_at.isoformat(),
        }
        for rep, rev, hotel in rows
    ]


class ModerateIn(BaseModel):
    action: str = Field(pattern="^(hide|restore|dismiss)$")


@router.post("/reviews/{review_id}/moderate")
async def moderate_review(
    review_id: uuid.UUID, data: ModerateIn, session: SessionDep, admin: AdminUser
) -> dict[str, str]:
    review = await session.get(Review, review_id)
    if review is None:
        raise NotFoundError("Review not found")
    if data.action == "hide":
        review.status = ReviewStatus.HIDDEN
    elif data.action == "restore":
        review.status = ReviewStatus.PUBLISHED
    reports = (
        await session.scalars(
            select(ReviewReport).where(
                ReviewReport.review_id == review_id, ReviewReport.status == RequestStatus.PENDING
            )
        )
    ).all()
    for r in reports:
        r.status = RequestStatus.APPROVED if data.action == "hide" else RequestStatus.REJECTED
    if data.action == "restore" and any(r.reason == HELD_REASON for r in reports):
        author = await session.get(User, review.user_id)
        if author:
            author.loyalty_points += REVIEW_POINTS  # held at submission, earned now
    hotel = await session.get(Hotel, review.hotel_id)
    if hotel:
        await session.flush()
        await recompute_hotel_rating(session, hotel)
    audit(session, admin.id, f"review.{data.action}", "review", review.id)
    await session.commit()
    if data.action != "dismiss":
        await enqueue("refresh_review_summaries", str(review.hotel_id))
    return {"status": review.status.value}


# ------------------------------------------------------------------ coupons


class CouponIn(BaseModel):
    code: str = Field(min_length=3, max_length=30, pattern=r"^[A-Za-z0-9_-]+$")
    description: str = Field(default="", max_length=200)
    discount_type: DiscountType
    value: int = Field(gt=0)
    max_discount: int | None = Field(default=None, gt=0)
    min_amount: int = Field(default=0, ge=0)
    valid_from: date | None = None
    valid_to: date | None = None
    usage_limit: int | None = Field(default=None, gt=0)
    per_user_limit: int = Field(default=1, ge=1)
    hotel_id: uuid.UUID | None = None
    is_active: bool = True


def _coupon_out(c: Coupon) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "code": c.code,
        "description": c.description,
        "discount_type": c.discount_type.value,
        "value": c.value,
        "max_discount": c.max_discount,
        "min_amount": c.min_amount,
        "valid_from": c.valid_from.isoformat() if c.valid_from else None,
        "valid_to": c.valid_to.isoformat() if c.valid_to else None,
        "usage_limit": c.usage_limit,
        "per_user_limit": c.per_user_limit,
        "used_count": c.used_count,
        "hotel_id": str(c.hotel_id) if c.hotel_id else None,
        "is_active": c.is_active,
    }


@router.get("/coupons")
async def list_coupons(session: SessionDep, _: AdminUser) -> list[dict[str, Any]]:
    return [
        _coupon_out(c)
        for c in (await session.scalars(select(Coupon).order_by(Coupon.created_at.desc()))).all()
    ]


@router.post("/coupons", status_code=201)
async def create_coupon(data: CouponIn, session: SessionDep, admin: AdminUser) -> dict[str, Any]:
    if data.discount_type == DiscountType.PERCENT and data.value > 90:
        raise AppError("INVALID_COUPON", "Percentage discounts can be at most 90%.")
    if await session.scalar(select(Coupon.id).where(func.upper(Coupon.code) == data.code.upper())):
        raise AppError("COUPON_EXISTS", "A coupon with this code exists.", 409)
    coupon = Coupon(**{**data.model_dump(), "code": data.code.upper()})
    session.add(coupon)
    await session.flush()
    audit(
        session, admin.id, "coupon.create", "coupon", coupon.id, None, data.model_dump(mode="json")
    )
    await session.commit()
    return _coupon_out(coupon)


@router.put("/coupons/{coupon_id}")
async def update_coupon(
    coupon_id: uuid.UUID, data: CouponIn, session: SessionDep, admin: AdminUser
) -> dict[str, Any]:
    coupon = await session.get(Coupon, coupon_id)
    if coupon is None:
        raise NotFoundError("Coupon not found")
    for k, v in data.model_dump().items():
        setattr(coupon, k, v.upper() if k == "code" else v)
    audit(
        session, admin.id, "coupon.update", "coupon", coupon.id, None, data.model_dump(mode="json")
    )
    await session.commit()
    return _coupon_out(coupon)


# ------------------------------------------------------------------ settings & reference data


@router.get("/settings")
async def get_settings_(session: SessionDep, _: AdminUser) -> dict[str, Any]:
    return await platform_settings.get_all(session)


@router.put("/settings")
async def update_settings(
    data: dict[str, Any], session: SessionDep, admin: RecentSuperAdmin, request: Request
) -> dict[str, Any]:
    unknown = set(data) - set(platform_settings.DEFAULTS)
    if unknown:
        raise AppError("UNKNOWN_SETTING", f"Unknown settings: {', '.join(sorted(unknown))}")
    before = await platform_settings.get_all(session)
    for key, value in data.items():
        default = platform_settings.DEFAULTS[key]
        if (isinstance(value, bool) and not isinstance(default, bool)) or (
            not isinstance(value, type(default))
            and not (isinstance(value, int | float) and isinstance(default, int | float))
        ):
            raise AppError("INVALID_SETTING", f"{key} has the wrong type.")
        await platform_settings.set_setting(session, key, value)
    audit(
        session,
        admin.id,
        "settings.update",
        "settings",
        None,
        {k: before[k] for k in data},
        data,
        client_ip(request),
    )
    await session.commit()
    return await platform_settings.get_all(session)


class AmenityIn(BaseModel):
    code: str = Field(min_length=2, max_length=50, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=2, max_length=80)
    category: str = Field(min_length=2, max_length=40)
    icon: str | None = Field(default=None, max_length=40)


@router.post("/amenities", status_code=201)
async def create_amenity(data: AmenityIn, session: SessionDep, admin: AdminUser) -> dict[str, str]:
    if await session.scalar(select(Amenity.id).where(Amenity.code == data.code)):
        raise AppError("AMENITY_EXISTS", "This amenity code exists.", 409)
    a = Amenity(**data.model_dump())
    session.add(a)
    audit(session, admin.id, "amenity.create", "amenity", data.code)
    await session.commit()
    return {"id": str(a.id)}


class PolicyIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=500)
    rules: list[dict[str, int]] = Field(min_length=1, max_length=6)
    is_refundable: bool = True


@router.post("/cancellation-policies", status_code=201)
async def create_policy(data: PolicyIn, session: SessionDep, admin: AdminUser) -> dict[str, str]:
    for r in data.rules:
        if "hours_before" not in r or not ({"refund_pct", "charge_nights"} & set(r)):
            raise AppError(
                "INVALID_RULES", "Each rule needs hours_before and refund_pct or charge_nights."
            )
    if await session.scalar(
        select(CancellationPolicy.id).where(CancellationPolicy.code == data.code)
    ):
        raise AppError("POLICY_EXISTS", "A policy with this code exists.", 409)
    p = CancellationPolicy(**data.model_dump())
    session.add(p)
    audit(
        session,
        admin.id,
        "policy.create",
        "cancellation_policy",
        data.code,
        None,
        data.model_dump(),
    )
    await session.commit()
    return {"id": str(p.id)}


class LandmarkIn(BaseModel):
    city: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=150)
    kind: str = Field(min_length=2, max_length=40)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


@router.post("/landmarks", status_code=201)
async def create_landmark(
    data: LandmarkIn, session: SessionDep, admin: AdminUser
) -> dict[str, str]:
    lm = Landmark(
        city=data.city, name=data.name, kind=data.kind, location=point(data.lat, data.lng)
    )
    session.add(lm)
    audit(session, admin.id, "landmark.create", "landmark", data.name)
    await session.commit()
    return {"id": str(lm.id)}


# ------------------------------------------------------------------ audit & payouts


@router.get("/audit-logs")
async def audit_logs(
    session: SessionDep,
    _: AdminUser,
    action: str | None = Query(default=None, max_length=80),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.actor_user_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action}%"))
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.execute(
            stmt.order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return {
        "items": [
            {
                "id": str(a.id),
                "actor": email,
                "action": a.action,
                "entity": a.entity,
                "entity_id": a.entity_id,
                "before": a.before,
                "after": a.after,
                "outcome": a.outcome,
                "request_id": a.request_id,
                "ip": a.ip,
                "at": a.created_at.isoformat(),
            }
            for a, email in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/payouts/report")
async def payout_report(
    session: SessionDep, _: AdminUser, start: date | None = None, end: date | None = None
) -> list[dict[str, Any]]:
    end = end or date.today()
    start = start or end.replace(day=1)
    rows = await session.execute(
        select(
            Hotel.id,
            Hotel.name,
            Hotel.city,
            func.sum(LedgerEntry.gross),
            func.sum(LedgerEntry.commission),
            func.sum(LedgerEntry.net_to_hotel),
            func.count(LedgerEntry.id),
        )
        .join(LedgerEntry, LedgerEntry.hotel_id == Hotel.id)
        .where(func.date(LedgerEntry.created_at) >= start, func.date(LedgerEntry.created_at) <= end)
        .group_by(Hotel.id)
        .order_by(func.sum(LedgerEntry.net_to_hotel).desc())
    )
    return [
        {
            "hotel_id": str(hid),
            "hotel": name,
            "city": city,
            "gross": int(gross or 0),
            "commission": int(comm or 0),
            "net_payable": int(net or 0),
            "entries": int(n),
            "bank_details_on_file": False,
        }
        for hid, name, city, gross, comm, net, n in rows
    ]
