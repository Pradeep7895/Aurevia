"""Razorpay integration: orders, signature checks, webhooks and refunds.

Mock mode: when RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are empty and APP_ENV isn't production,
orders are simulated locally so the full booking flow works before test keys are configured.
"""

import asyncio
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

import razorpay
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Booking, Payment, Refund
from app.models.enums import PaymentPurpose, PaymentStatus, RefundStatus

logger = logging.getLogger(__name__)
MOCK_SECRET = "hms-mock-razorpay-secret"
# Payments the hotel records at the front desk (no gateway involved) use this order-id prefix.
OFFLINE_ORDER_PREFIX = "offline_"


def is_mock() -> bool:
    s = get_settings()
    return not (s.razorpay_key_id and s.razorpay_key_secret) and not s.is_production


def _client() -> razorpay.Client:
    s = get_settings()
    if not (s.razorpay_key_id and s.razorpay_key_secret):
        raise AppError("PAYMENTS_UNAVAILABLE", "Payments are not configured.", 503)
    return razorpay.Client(auth=(s.razorpay_key_id, s.razorpay_key_secret))


def public_key_id() -> str:
    return "rzp_mock" if is_mock() else get_settings().razorpay_key_id


def _secret() -> str:
    return MOCK_SECRET if is_mock() else get_settings().razorpay_key_secret


def sign(order_id: str, payment_id: str) -> str:
    return hmac.new(
        _secret().encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256
    ).hexdigest()


def verify_signature(order_id: str, payment_id: str, signature: str) -> bool:
    return hmac.compare_digest(sign(order_id, payment_id), signature)


def verify_webhook(body: bytes, signature: str | None) -> bool:
    secret = get_settings().razorpay_webhook_secret
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


async def create_order(
    session: AsyncSession,
    booking: Booking,
    amount: int,
    purpose: PaymentPurpose = PaymentPurpose.BOOKING,
) -> Payment:
    if amount < 100:
        raise AppError("INVALID_AMOUNT", "Amount is too small to pay online.")
    if is_mock():
        order_id = f"order_mock_{secrets.token_hex(7)}"
        raw: dict[str, Any] = {"mock": True}
    else:
        try:
            order = await asyncio.to_thread(
                _client().order.create,
                {
                    "amount": amount,
                    "currency": "INR",
                    "receipt": f"{booking.code}-{purpose.value[:3]}",
                    "notes": {"booking_id": str(booking.id), "booking_code": booking.code},
                    "payment_capture": 1,
                },
            )
        except Exception as exc:
            logger.exception("Razorpay order creation failed")
            raise AppError(
                "PAYMENT_GATEWAY_ERROR", "Couldn't start the payment. Please try again.", 502
            ) from exc
        order_id = order["id"]
        raw = order
    payment = Payment(
        booking_id=booking.id, purpose=purpose, razorpay_order_id=order_id, amount=amount, raw=raw
    )
    session.add(payment)
    await session.flush()
    return payment


async def fetch_payment(payment_id: str, payment: Payment | None = None) -> dict[str, Any]:
    if is_mock():
        return {
            "id": payment_id,
            "order_id": payment.razorpay_order_id if payment else None,
            "amount": payment.amount if payment else 0,
            "currency": "INR",
            "status": "captured",
            "method": "mock",
        }
    result: dict[str, Any] = await asyncio.to_thread(_client().payment.fetch, payment_id)
    return result


def verify_payment_details(payment: Payment, details: dict[str, Any]) -> None:
    """Ensure gateway payment order_id, currency, and amount match the local payment record."""
    gateway_order_id = details.get("order_id")
    currency = str(details.get("currency") or "").upper()
    raw_amount = details.get("amount")
    if isinstance(raw_amount, bool):
        paid_amount = -1
    else:
        try:
            paid_amount = int(raw_amount)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            paid_amount = -1

    if (
        gateway_order_id != payment.razorpay_order_id
        or currency != "INR"
        or paid_amount < payment.amount
    ):
        logger.error(
            "Payment mismatch for booking %s: expected(order=%s, amount=%s, currency=INR) "
            "got(order=%s, amount=%s, currency=%s)",
            payment.booking_id,
            payment.razorpay_order_id,
            payment.amount,
            gateway_order_id,
            raw_amount,
            currency,
        )
        raise AppError("PAYMENT_MISMATCH", "Payment details do not match this order.", 409)


async def capture_payment(payment: Payment, payment_id: str) -> dict[str, Any]:
    """Capture an authorized Razorpay payment for the exact expected order amount."""
    if is_mock():
        return {
            "id": payment_id,
            "order_id": payment.razorpay_order_id,
            "amount": payment.amount,
            "currency": "INR",
            "status": "captured",
            "method": "mock",
        }
    try:
        captured: dict[str, Any] = await asyncio.to_thread(
            _client().payment.capture,
            payment_id,
            payment.amount,
            {"currency": "INR"},
        )
        return captured
    except Exception as exc:
        logger.exception("Razorpay capture failed for payment %s", payment_id)
        raise AppError(
            "PAYMENT_NOT_CAPTURED", "Payment capture could not be completed.", 409
        ) from exc


async def mark_captured(
    session: AsyncSession, payment: Payment, payment_id: str, details: dict[str, Any]
) -> bool:
    """Returns True if this call moved the payment to captured (False if it already was)."""
    if payment.status == PaymentStatus.CAPTURED:
        return False
    verify_payment_details(payment, details)
    if details.get("status") != "captured":
        raise AppError("PAYMENT_NOT_CAPTURED", "Payment hasn't been captured yet.", 409)
    payment.status = PaymentStatus.CAPTURED
    payment.razorpay_payment_id = payment_id
    payment.method = details.get("method")
    payment.raw = {**(payment.raw or {}), "payment": details}
    return True


async def payment_by_order(session: AsyncSession, order_id: str) -> Payment | None:
    return await session.scalar(
        select(Payment).where(Payment.razorpay_order_id == order_id).with_for_update()
    )


async def refund(
    session: AsyncSession,
    booking: Booking,
    amount: int,
    reason: str,
    actor_id: uuid.UUID | None,
) -> list[Refund]:
    """Refund `amount` across the booking's captured payments (newest first)."""
    if amount <= 0:
        return []
    payments = (
        await session.scalars(
            select(Payment)
            .where(Payment.booking_id == booking.id, Payment.status == PaymentStatus.CAPTURED)
            .order_by(Payment.created_at.desc())
        )
    ).all()
    already = {
        p.id: sum(
            r.amount
            for r in (await session.scalars(select(Refund).where(Refund.payment_id == p.id))).all()
            if r.status != RefundStatus.FAILED
        )
        for p in payments
    }
    remaining = amount
    created: list[Refund] = []
    for p in payments:
        refundable = p.amount - already[p.id]
        if refundable <= 0 or remaining <= 0:
            continue
        part = min(refundable, remaining)
        record = Refund(
            payment_id=p.id,
            booking_id=booking.id,
            amount=part,
            reason=reason[:200],
            initiated_by=actor_id,
        )
        if is_mock():
            record.razorpay_refund_id = f"rfnd_mock_{secrets.token_hex(7)}"
            record.status = RefundStatus.PROCESSED
        else:
            try:
                res = await asyncio.to_thread(
                    _client().payment.refund,
                    p.razorpay_payment_id,
                    {
                        "amount": part,
                        "notes": {"booking_code": booking.code, "reason": reason[:100]},
                    },
                )
                record.razorpay_refund_id = res.get("id")
                record.status = (
                    RefundStatus.PROCESSED
                    if res.get("status") == "processed"
                    else RefundStatus.PENDING
                )
            except Exception as exc:
                logger.exception("Razorpay refund failed for %s", booking.code)
                record.status = RefundStatus.FAILED
                record.error = str(exc)[:500]
        session.add(record)
        created.append(record)
        if record.status != RefundStatus.FAILED:
            remaining -= part
    booking.amount_refunded += amount - remaining
    return created


def mock_payment_id() -> str:
    return f"pay_mock_{secrets.token_hex(7)}"


def now() -> datetime:
    return datetime.now(UTC)
