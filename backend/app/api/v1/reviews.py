"""Reviews: verified-stay reviews, helpful votes, reports, hotel replies."""

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, File, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.deps import CurrentHotel, GuestUser, SessionDep
from app.core.errors import AppError, NotFoundError
from app.models import (
    Booking,
    Hotel,
    Payment,
    Review,
    ReviewHelpful,
    ReviewPhoto,
    ReviewReply,
    ReviewReport,
    User,
)
from app.models.enums import BookingStatus, PaymentStatus, ReviewStatus, TravellerType
from app.services import payments, platform_settings, storage
from app.services.notifications import notify, notify_admins, notify_hotel
from app.services.ratings import recompute_hotel_rating
from app.services.tasks import enqueue

router = APIRouter(tags=["reviews"])

REVIEW_POINTS = 50  # small thank-you for reviewing (held reviews earn it once restored)
HELD_REASON = "Held for a check: this stay was paid only at the hotel, with no online payment."


def review_out(r: Review, author: str | None, helpful_by_me: bool = False) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "hotel_id": str(r.hotel_id),
        "author": (author or "Guest").split(" ")[0],
        "overall": r.overall,
        "cleanliness": r.cleanliness,
        "location": r.location,
        "staff": r.staff,
        "comfort": r.comfort,
        "value": r.value,
        "food": r.food,
        "title": r.title,
        "body": r.body,
        "traveller_type": r.traveller_type.value if r.traveller_type else None,
        "helpful_count": r.helpful_count,
        "helpful_by_me": helpful_by_me,
        "status": r.status.value,
        "photos": [p.url for p in r.photos],
        "reply": {"body": r.reply.body, "at": r.reply.updated_at.isoformat()} if r.reply else None,
        "created_at": r.created_at.isoformat(),
    }


@router.get("/hotels/{hotel_id}/reviews")
async def list_reviews(
    hotel_id: uuid.UUID,
    session: SessionDep,
    traveller_type: TravellerType | None = None,
    rating: int | None = Query(default=None, ge=1, le=5),
    with_photos: bool = False,
    sort: str = Query(default="recent", pattern="^(recent|helpful|highest|lowest)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
) -> dict[str, Any]:
    stmt = (
        select(Review, User.full_name)
        .join(User, User.id == Review.user_id)
        .where(Review.hotel_id == hotel_id, Review.status == ReviewStatus.PUBLISHED)
    )
    if traveller_type:
        stmt = stmt.where(Review.traveller_type == traveller_type)
    if rating:
        stmt = stmt.where(Review.overall == rating)
    if with_photos:
        stmt = stmt.where(select(ReviewPhoto.id).where(ReviewPhoto.review_id == Review.id).exists())
    order: Any = {
        "recent": Review.created_at.desc(),
        "helpful": Review.helpful_count.desc(),
        "highest": Review.overall.desc(),
        "lowest": Review.overall.asc(),
    }[sort]
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.execute(stmt.order_by(order).offset((page - 1) * page_size).limit(page_size))
    ).all()
    distribution = dict(
        (
            await session.execute(
                select(Review.overall, func.count())
                .where(Review.hotel_id == hotel_id, Review.status == ReviewStatus.PUBLISHED)
                .group_by(Review.overall)
            )
        ).all()
    )
    return {
        "items": [review_out(r, name) for r, name in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "distribution": {str(k): int(distribution.get(k, 0)) for k in range(1, 6)},
    }


class ReviewIn(BaseModel):
    booking_code: str = Field(min_length=6, max_length=16)
    overall: int = Field(ge=1, le=5)
    cleanliness: int = Field(ge=1, le=5)
    location: int = Field(ge=1, le=5)
    staff: int = Field(ge=1, le=5)
    comfort: int = Field(ge=1, le=5)
    value: int = Field(ge=1, le=5)
    food: int | None = Field(default=None, ge=1, le=5)
    title: str = Field(min_length=3, max_length=150)
    body: str = Field(min_length=20, max_length=4000)


@router.post("/reviews", status_code=201)
async def create_review(data: ReviewIn, user: GuestUser, session: SessionDep) -> dict[str, Any]:
    booking = await session.scalar(
        select(Booking).where(
            Booking.code == data.booking_code.upper(), Booking.guest_user_id == user.id
        )
    )
    if booking is None:
        raise NotFoundError("Booking not found")
    if booking.status not in (BookingStatus.CHECKED_OUT, BookingStatus.COMPLETED):
        raise AppError("NOT_STAYED", "You can review a hotel after your stay.", 409)
    window = int(await platform_settings.get_setting(session, "review_window_days"))
    if booking.check_out < date.today() - timedelta(days=window):
        raise AppError(
            "REVIEW_WINDOW_CLOSED",
            f"Reviews must be written within {window} days of check-out.",
            409,
        )
    # The hotel itself checks guests in/out and records cash, so a stay with no online payment
    # could be staged by the owner. Such reviews wait in the admin moderation queue.
    paid_online = await session.scalar(
        select(Payment.id)
        .where(
            Payment.booking_id == booking.id,
            Payment.status == PaymentStatus.CAPTURED,
            ~Payment.razorpay_order_id.startswith(payments.OFFLINE_ORDER_PREFIX),
        )
        .limit(1)
    )
    held = paid_online is None
    review = Review(
        booking_id=booking.id,
        hotel_id=booking.hotel_id,
        user_id=user.id,
        traveller_type=booking.traveller_type,
        status=ReviewStatus.HIDDEN if held else ReviewStatus.PUBLISHED,
        **data.model_dump(exclude={"booking_code"}),
    )
    session.add(review)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("ALREADY_REVIEWED", "You've already reviewed this stay.", 409) from exc
    hotel = await session.get(Hotel, booking.hotel_id)
    assert hotel is not None
    if held:
        session.add(ReviewReport(review_id=review.id, user_id=user.id, reason=HELD_REASON))
        await notify_admins(
            session,
            "review_held",
            "A review is waiting for a check",
            HELD_REASON,
            {"review_id": str(review.id)},
        )
    else:
        await recompute_hotel_rating(session, hotel)
        await notify_hotel(
            session,
            hotel.id,
            "new_review",
            f"New {data.overall}★ review",
            data.title,
            {"review_id": str(review.id)},
        )
        user.loyalty_points += REVIEW_POINTS
    await session.commit()
    await enqueue("refresh_review_summaries", str(hotel.id))
    await session.refresh(review, ["photos", "reply"])
    return {**review_out(review, user.full_name), "held_for_review": held}


@router.post("/reviews/{review_id}/photos", status_code=201)
async def add_review_photo(
    review_id: uuid.UUID, user: GuestUser, session: SessionDep, file: UploadFile = File(...)
) -> dict[str, str]:
    review = await session.get(Review, review_id)
    if review is None or review.user_id != user.id:
        raise NotFoundError("Review not found")
    count = await session.scalar(select(func.count()).where(ReviewPhoto.review_id == review.id))
    if (count or 0) >= 5:
        raise AppError("TOO_MANY_PHOTOS", "Up to 5 photos per review.")
    data = await storage.read_upload(file)
    key = await storage.upload(f"reviews/{review.hotel_id}", file.content_type or "", data)
    photo = ReviewPhoto(review_id=review.id, url=storage.public_url(key))
    session.add(photo)
    await session.commit()
    return {"url": photo.url}


@router.post("/reviews/{review_id}/helpful")
async def toggle_helpful(
    review_id: uuid.UUID, user: GuestUser, session: SessionDep
) -> dict[str, Any]:
    review = await session.get(Review, review_id, with_for_update=True)
    if review is None:
        raise NotFoundError("Review not found")
    existing = await session.scalar(
        select(ReviewHelpful).where(
            ReviewHelpful.review_id == review_id, ReviewHelpful.user_id == user.id
        )
    )
    if existing:
        await session.delete(existing)
        review.helpful_count = max(0, review.helpful_count - 1)
        voted = False
    else:
        session.add(ReviewHelpful(review_id=review_id, user_id=user.id))
        review.helpful_count += 1
        voted = True
    await session.commit()
    return {"helpful_count": review.helpful_count, "helpful_by_me": voted}


class ReportIn(BaseModel):
    reason: str = Field(min_length=5, max_length=300)


@router.post("/reviews/{review_id}/report")
async def report_review(
    review_id: uuid.UUID, data: ReportIn, user: GuestUser, session: SessionDep
) -> dict[str, str]:
    if await session.get(Review, review_id) is None:
        raise NotFoundError("Review not found")
    session.add(ReviewReport(review_id=review_id, user_id=user.id, reason=data.reason))
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("ALREADY_REPORTED", "You've already reported this review.", 409) from exc
    await notify_admins(
        session,
        "review_reported",
        "A review was reported",
        data.reason,
        {"review_id": str(review_id)},
    )
    await session.commit()
    return {"status": "reported"}


# ------------------------------------------------------------------ hotel side


@router.get("/hotel/reviews")
async def hotel_reviews(
    hotel: CurrentHotel,
    session: SessionDep,
    unanswered: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    stmt = (
        select(Review, User.full_name)
        .join(User, User.id == Review.user_id)
        .where(Review.hotel_id == hotel.id)
    )
    if unanswered:
        stmt = stmt.where(
            ~select(ReviewReply.id).where(ReviewReply.review_id == Review.id).exists()
        )
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (
        await session.execute(
            stmt.order_by(Review.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    trend = [
        {"month": m.strftime("%Y-%m"), "avg": round(float(a), 2), "count": int(c)}
        for m, a, c in await session.execute(
            select(
                func.date_trunc("month", Review.created_at).label("m"),
                func.avg(Review.overall),
                func.count(),
            )
            .where(Review.hotel_id == hotel.id, Review.status == ReviewStatus.PUBLISHED)
            .group_by("m")
            .order_by("m")
        )
    ]
    return {
        "items": [review_out(r, name) for r, name in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "rating_avg": hotel.rating_avg,
        "rating_count": hotel.rating_count,
        "sub_ratings": hotel.sub_ratings,
        "trend": trend,
        "ai_summary": hotel.ai_review_summary,
    }


class ReplyIn(BaseModel):
    body: str = Field(min_length=5, max_length=2000)


@router.put("/hotel/reviews/{review_id}/reply")
async def reply_to_review(
    review_id: uuid.UUID, data: ReplyIn, hotel: CurrentHotel, session: SessionDep
) -> dict[str, Any]:
    review = await session.get(Review, review_id)
    if review is None or review.hotel_id != hotel.id:
        raise NotFoundError("Review not found")
    await session.refresh(review, ["reply"])
    if review.reply:
        review.reply.body = data.body
    else:
        session.add(ReviewReply(review_id=review.id, body=data.body))
        notify(
            session,
            review.user_id,
            "review_reply",
            f"{hotel.name} replied to your review",
            data.body[:140],
            {"hotel_slug": hotel.slug},
        )
    await session.commit()
    return {"status": "saved"}
