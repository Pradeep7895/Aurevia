"""Public questions on a hotel page, answered by the hotel."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import select

from app.core import ratelimit
from app.core.deps import CurrentHotel, GuestUser, SessionDep
from app.core.errors import NotFoundError
from app.core.redis import get_redis
from app.models import HotelQuestion, User
from app.services.notifications import notify, notify_hotel
from app.services.quote import get_bookable_hotel

router = APIRouter(tags=["questions"])
RedisDep = Annotated[Redis, Depends(get_redis)]


class QuestionIn(BaseModel):
    question: str = Field(min_length=10, max_length=500)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=2, max_length=1000)


def question_out(q: HotelQuestion, asker: str | None) -> dict[str, Any]:
    return {
        "id": str(q.id),
        "question": q.question,
        "answer": q.answer,
        "asked_by": (asker or "Guest").split(" ")[0],
        "created_at": q.created_at.isoformat(),
        "answered_at": q.answered_at.isoformat() if q.answered_at else None,
        "is_hidden": q.is_hidden,
    }


@router.get("/hotels/{hotel_id}/questions")
async def public_questions(
    hotel_id: uuid.UUID, session: SessionDep, limit: int = Query(default=20, ge=1, le=50)
) -> list[dict[str, Any]]:
    rows = await session.execute(
        select(HotelQuestion, User.full_name)
        .join(User, User.id == HotelQuestion.user_id)
        .where(
            HotelQuestion.hotel_id == hotel_id,
            HotelQuestion.answer.is_not(None),
            HotelQuestion.is_hidden.is_(False),
        )
        .order_by(HotelQuestion.answered_at.desc())
        .limit(limit)
    )
    return [question_out(q, name) for q, name in rows]


@router.post("/hotels/{hotel_id}/questions", status_code=201)
async def ask_question(
    hotel_id: uuid.UUID, data: QuestionIn, user: GuestUser, session: SessionDep, redis: RedisDep
) -> dict[str, str]:
    await ratelimit.enforce(
        redis, f"question:{user.id}", 5, 3600, "You've asked a lot of questions. Try again later."
    )
    hotel = await get_bookable_hotel(session, hotel_id)
    q = HotelQuestion(hotel_id=hotel.id, user_id=user.id, question=data.question.strip())
    session.add(q)
    await session.flush()
    await notify_hotel(
        session,
        hotel.id,
        "new_question",
        "A guest asked a question",
        q.question[:200],
        {"question_id": str(q.id)},
    )
    await session.commit()
    return {"status": "submitted"}


@router.get("/hotel/questions")
async def hotel_questions(hotel: CurrentHotel, session: SessionDep) -> list[dict[str, Any]]:
    rows = await session.execute(
        select(HotelQuestion, User.full_name)
        .join(User, User.id == HotelQuestion.user_id)
        .where(HotelQuestion.hotel_id == hotel.id)
        .order_by(HotelQuestion.answer.is_not(None), HotelQuestion.created_at.desc())
        .limit(200)
    )
    return [question_out(q, name) for q, name in rows]


async def _own_question(session: SessionDep, hotel: CurrentHotel, qid: uuid.UUID) -> HotelQuestion:
    q = await session.get(HotelQuestion, qid)
    if q is None or q.hotel_id != hotel.id:
        raise NotFoundError("Question not found")
    return q


@router.put("/hotel/questions/{question_id}/answer")
async def answer_question(
    question_id: uuid.UUID, data: AnswerIn, hotel: CurrentHotel, session: SessionDep
) -> dict[str, Any]:
    q = await _own_question(session, hotel, question_id)
    first_answer = q.answer is None
    q.answer = data.answer.strip()
    q.answered_at = datetime.now(UTC)
    q.is_hidden = False
    if first_answer:
        notify(
            session,
            q.user_id,
            "question_answered",
            f"{hotel.name} answered your question",
            q.answer[:200],
            {"hotel_slug": hotel.slug},
        )
    await session.commit()
    return question_out(q, None)


@router.post("/hotel/questions/{question_id}/hide")
async def hide_question(
    question_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep
) -> dict[str, str]:
    q = await _own_question(session, hotel, question_id)
    q.is_hidden = True
    await session.commit()
    return {"status": "hidden"}
