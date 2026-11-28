"""Payment verification (client callback), mock payments for development, Razorpay webhooks."""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Header, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.core.deps import CurrentUser, SessionDep
from app.core.errors import AppError, ForbiddenError, NotFoundError
from app.models import Booking, Payment, Refund, WebhookEvent
from app.models.enums import PaymentStatus, RefundStatus, Role
from app.schemas.booking import VerifyPaymentRequest
from app.services import booking as booking_service
from app.services import payments

router = APIRouter(tags=["payments"])
logger = logging.getLogger(__name__)


async def _capture_and_confirm(
    session: SessionDep, order_id: str, payment_id: str, details: dict[str, Any]
) -> Booking:
    payment = await payments.payment_by_order(session, order_id)
    if payment is None:
        raise NotFoundError("Payment not found")
    await payments.mark_captured(session, payment, payment_id, details)
    await session.commit()
    return await booking_service.confirm_booking(session, payment.booking_id)


async def _check_owner(session: SessionDep, order_id: str, user: CurrentUser) -> Payment:
    payment = await session.scalar(select(Payment).where(Payment.razorpay_order_id == order_id))
    if payment is None:
        raise NotFoundError("Payment not found")
    booking = await session.get(Booking, payment.booking_id)
    if booking is None or (user.role != Role.ADMIN and booking.guest_user_id != user.id):
        raise ForbiddenError()
    return payment


@router.post("/payments/verify")
async def verify(
    data: VerifyPaymentRequest, user: CurrentUser, session: SessionDep
) -> dict[str, Any]:
    payment = await _check_owner(session, data.razorpay_order_id, user)
    if not payments.verify_signature(
        data.razorpay_order_id, data.razorpay_payment_id, data.razorpay_signature
    ):
        raise AppError("INVALID_SIGNATURE", "Payment verification failed.", 400)
    details = await payments.fetch_payment(data.razorpay_payment_id, payment)
    payments.verify_payment_details(payment, details)
    if details.get("status") == "authorized":
        details = await payments.capture_payment(payment, data.razorpay_payment_id)
    if details.get("status") != "captured":
        raise AppError("PAYMENT_NOT_CAPTURED", "Payment hasn't completed yet.", 409)
    booking = await _capture_and_confirm(
        session, data.razorpay_order_id, data.razorpay_payment_id, details
    )
    return {"booking_code": booking.code, "status": booking.status.value}


class MockPayIn(BaseModel):
    order_id: str
    outcome: str = "success"  # success | failure


@router.post("/payments/mock/complete")
async def mock_complete(data: MockPayIn, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    """Development-only stand-in for Razorpay Checkout (enabled when no Razorpay keys are set)."""
    if not payments.is_mock():
        raise NotFoundError()
    payment = await _check_owner(session, data.order_id, user)
    if data.outcome != "success":
        payment.status = PaymentStatus.FAILED
        payment.error = "Mock payment declined"
        await session.commit()
        raise AppError("PAYMENT_FAILED", "Payment was declined. You can try again.", 402)
    payment_id = payments.mock_payment_id()
    return {
        "razorpay_order_id": data.order_id,
        "razorpay_payment_id": payment_id,
        "razorpay_signature": payments.sign(data.order_id, payment_id),
    }


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    session: SessionDep,
    x_razorpay_signature: str | None = Header(default=None),
    x_razorpay_event_id: str | None = Header(default=None),
) -> dict[str, str]:
    body = await request.body()
    if not payments.verify_webhook(body, x_razorpay_signature):
        raise AppError("INVALID_SIGNATURE", "Invalid webhook signature.", 400)
    try:
        event = json.loads(body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise AppError("INVALID_PAYLOAD", "Malformed webhook JSON payload.", 400) from exc
    if not isinstance(event, dict):
        raise AppError("INVALID_PAYLOAD", "Webhook payload must be a JSON object.", 400)
    event_id = x_razorpay_event_id or f"{event.get('event')}:{event.get('created_at')}"
    if await session.scalar(select(WebhookEvent.id).where(WebhookEvent.event_id == event_id)):
        return {"status": "duplicate"}
    record = WebhookEvent(event_id=event_id, event_type=event.get("event", ""), payload=event)
    session.add(record)
    await session.commit()

    kind = event.get("event")
    payload = event.get("payload", {})
    try:
        if kind in ("payment.captured", "order.paid"):
            entity = payload.get("payment", {}).get("entity", {})
            if entity.get("order_id") and entity.get("id"):
                await _capture_and_confirm(session, entity["order_id"], entity["id"], entity)
        elif kind == "payment.failed":
            entity = payload.get("payment", {}).get("entity", {})
            payment = await payments.payment_by_order(session, entity.get("order_id", ""))
            if payment and payment.status == PaymentStatus.CREATED:
                payment.status = PaymentStatus.FAILED
                payment.error = (entity.get("error_description") or "")[:500]
        elif kind in ("refund.processed", "refund.failed"):
            entity = payload.get("refund", {}).get("entity", {})
            refund = await session.scalar(
                select(Refund).where(Refund.razorpay_refund_id == entity.get("id"))
            )
            if refund:
                refund.status = (
                    RefundStatus.PROCESSED if kind == "refund.processed" else RefundStatus.FAILED
                )
        record.processed_at = datetime.now(UTC)
        await session.commit()
    except Exception:
        logger.exception("Webhook %s failed", event_id)
        raise
    return {"status": "ok"}
