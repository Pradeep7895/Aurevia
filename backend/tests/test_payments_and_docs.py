"""Unit tests for payments, codes, documents, geo helpers, and pricing cancellation rules."""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import date, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.errors import AppError
from app.models.enums import PaymentPurpose, PaymentStatus, RefundStatus
from app.services import codes, documents, geo, payments, pricing


def test_codes_booking_code_and_slugify() -> None:
    generated = {codes.booking_code() for _ in range(25)}
    for code in generated:
        assert code.startswith("HMS-")
        assert len(code) == 10
        for ch in ("0", "O", "1", "I"):
            assert ch not in code[4:]

    assert codes.slugify("Aurevia Grand Palace & Spa") == "aurevia-grand-palace-spa"
    assert codes.slugify("Café Crème — Goa!") == "cafe-creme-goa"
    assert codes.slugify("!!!") == "hotel"


def test_documents_rupees_checkin_token_and_ics() -> None:
    assert documents.rupees(0) == "Rs. 0.00"
    assert documents.rupees(550000) == "Rs. 5,500.00"
    assert documents.rupees(123456789) == "Rs. 12,34,567.89"
    assert documents.rupees(-25050) == "-Rs. 250.50"

    token = documents.checkin_token("HMS-AB23CD")
    assert token.startswith("HMS:HMS-AB23CD:")
    assert documents.verify_checkin_token(token) == "HMS-AB23CD"
    assert documents.verify_checkin_token(f"  {token}  ") == "HMS-AB23CD"
    assert documents.verify_checkin_token("HMS:HMS-AB23CD:deadbeefdeadbeef") is None
    assert documents.verify_checkin_token("INVALID") is None

    booking = SimpleNamespace(
        code="HMS-XY89ZT",
        check_in=date(2026, 12, 10),
        check_out=date(2026, 12, 12),
    )
    hotel = SimpleNamespace(
        name="The Imperial Court",
        address_line="1 Janpath",
        city="New Delhi",
        check_in_time=time(14, 0),
    )
    ics = documents.calendar_ics(booking, hotel)  # type: ignore[arg-type]
    assert "BEGIN:VCALENDAR\r\n" in ics
    assert "PRODID:-//AUREVIA//Booking//EN\r\n" in ics
    assert "DTSTART;VALUE=DATE:20261210\r\n" in ics
    assert "DTEND;VALUE=DATE:20261212\r\n" in ics
    assert "SUMMARY:Stay at The Imperial Court\r\n" in ics
    assert "END:VCALENDAR\r\n" in ics

    # AUR-013: CRLF/newline & delimiter injection in .ics fields is escaped
    injected_hotel = SimpleNamespace(
        name="Grand\r\nBEGIN:VALARM\r\nACTION:DISPLAY",
        address_line="1, Main; Street\\North",
        city="Jaipur\nEND:VALARM",
        check_in_time=time(14, 0),
    )
    safe_ics = documents.calendar_ics(booking, injected_hotel)  # type: ignore[arg-type]
    assert "\r\nBEGIN:VALARM" not in safe_ics
    assert "\nEND:VALARM" not in safe_ics
    assert "SUMMARY:Stay at Grand BEGIN:VALARM ACTION:DISPLAY\r\n" in safe_ics
    assert "LOCATION:1\\, Main\\; Street\\\\North\\, Jaipur END:VALARM\r\n" in safe_ics


async def test_geo_point_and_coords() -> None:
    wkt = geo.point(28.6139, 77.209)
    assert str(wkt) == "POINT(77.209 28.6139)"
    assert wkt.srid == 4326

    session = MagicMock()
    session.execute = AsyncMock(return_value=[])
    assert await geo.hotel_coords(session, []) == {}
    session.execute.assert_not_awaited()

    hid = uuid.uuid4()
    session.execute = AsyncMock(return_value=[(hid, 28.6139, 77.209)])
    assert await geo.hotel_coords(session, [hid]) == {hid: (28.6139, 77.209)}


def test_payments_mock_signatures_and_webhooks(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_settings = SimpleNamespace(
        razorpay_key_id="",
        razorpay_key_secret="",
        razorpay_webhook_secret="whsec_test_123",
        is_production=False,
    )
    monkeypatch.setattr(payments, "get_settings", lambda: fake_settings)

    assert payments.is_mock() is True
    assert payments.public_key_id() == "rzp_mock"

    sig = payments.sign("order_mock_1", "pay_mock_1")
    assert payments.verify_signature("order_mock_1", "pay_mock_1", sig) is True
    assert payments.verify_signature("order_mock_1", "pay_mock_1", "wrong") is False

    body = b'{"event":"payment.captured"}'
    wh_sig = hmac.new(b"whsec_test_123", body, hashlib.sha256).hexdigest()
    assert payments.verify_webhook(body, wh_sig) is True
    assert payments.verify_webhook(body, "tampered") is False
    assert payments.verify_webhook(body, None) is False


async def test_payments_create_order_mark_captured_and_refund(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_settings = SimpleNamespace(
        razorpay_key_id="",
        razorpay_key_secret="",
        razorpay_webhook_secret="",
        is_production=False,
    )
    monkeypatch.setattr(payments, "get_settings", lambda: fake_settings)

    session = MagicMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    booking = SimpleNamespace(id=uuid.uuid4(), code="HMS-PAY001", amount_refunded=0)

    with pytest.raises(AppError) as exc:
        await payments.create_order(session, booking, 99)  # type: ignore[arg-type]
    assert exc.value.code == "INVALID_AMOUNT"

    created = await payments.create_order(
        session,
        booking,  # type: ignore[arg-type]
        150_000,
        PaymentPurpose.BOOKING,
    )
    assert created.razorpay_order_id.startswith("order_mock_")
    assert created.amount == 150_000
    assert created.raw == {"mock": True}

    created.status = PaymentStatus.CREATED
    # Reject mismatched order_id, currency, underpayment, bool amount, or non-captured status
    bad_cases = [
        (
            {"order_id": "other", "amount": 150_000, "currency": "INR", "status": "captured"},
            "PAYMENT_MISMATCH",
        ),
        (
            {
                "order_id": created.razorpay_order_id,
                "amount": 150_000,
                "currency": "USD",
                "status": "captured",
            },
            "PAYMENT_MISMATCH",
        ),
        (
            {
                "order_id": created.razorpay_order_id,
                "amount": 149_999,
                "currency": "INR",
                "status": "captured",
            },
            "PAYMENT_MISMATCH",
        ),
        (
            {
                "order_id": created.razorpay_order_id,
                "amount": True,
                "currency": "INR",
                "status": "captured",
            },
            "PAYMENT_MISMATCH",
        ),
        (
            {
                "order_id": created.razorpay_order_id,
                "amount": 150_000,
                "currency": "INR",
                "status": "authorized",
            },
            "PAYMENT_NOT_CAPTURED",
        ),
    ]
    for bad_details, expected_code in bad_cases:
        with pytest.raises(AppError) as mismatch_exc:
            await payments.mark_captured(session, created, "pay_mock_abc", bad_details)
        assert mismatch_exc.value.code == expected_code
        assert created.status == PaymentStatus.CREATED

    fetched = await payments.fetch_payment("pay_mock_abc", created)
    assert fetched["order_id"] == created.razorpay_order_id
    assert fetched["amount"] == 150_000
    assert fetched["currency"] == "INR"
    assert fetched["status"] == "captured"

    assert (
        await payments.mark_captured(
            session,
            created,
            "pay_mock_abc",
            {
                "order_id": created.razorpay_order_id,
                "amount": 150_000,
                "currency": "INR",
                "status": "captured",
                "method": "upi",
            },
        )
        is True
    )
    assert created.status == PaymentStatus.CAPTURED
    assert created.method == "upi"
    assert await payments.mark_captured(session, created, "pay_mock_abc", {}) is False

    # Refund splits cleanly across captured payments
    p1 = SimpleNamespace(id=uuid.uuid4(), amount=100_000)
    p2 = SimpleNamespace(id=uuid.uuid4(), amount=80_000)
    existing_refund = SimpleNamespace(amount=20_000, status=RefundStatus.PROCESSED)
    session.scalars = AsyncMock(
        side_effect=[
            SimpleNamespace(all=lambda: [p1, p2]),
            SimpleNamespace(all=lambda: [existing_refund]),
            SimpleNamespace(all=lambda: []),
        ]
    )
    refunds = await payments.refund(
        session,
        booking,  # type: ignore[arg-type]
        120_000,
        "Guest cancelled",
        uuid.uuid4(),
    )
    assert len(refunds) == 2
    assert refunds[0].amount == 80_000
    assert refunds[1].amount == 40_000
    assert all(r.status == RefundStatus.PROCESSED for r in refunds)
    assert booking.amount_refunded == 120_000


def test_pricing_totals_payable_and_cancellation() -> None:
    slabs = [
        {"max_tariff": 750_000, "rate_pct": 12},
        {"max_tariff": None, "rate_pct": 18},
    ]
    rooms = [
        pricing.room_line(
            [(date(2026, 12, 10), 200_000), (date(2026, 12, 11), 200_000)],
            slabs,  # type: ignore[arg-type]
        )
    ]
    assert rooms[0].subtotal == 400_000
    assert rooms[0].tax == 48_000
    res = pricing.totals(rooms, addons_total=50_000, addon_gst_pct=18, discount=45_000)
    # subtotal = 450,000; tax before discount = 48,000 + 9,000 = 57,000
    # discounted tax = 57,000 * 405,000 // 450,000 = 51,300
    assert res.subtotal == 450_000
    assert res.tax == 51_300
    assert res.total == 456_300

    assert pricing.payable_now(100_000, "pay_at_hotel", 25) == 0
    assert pricing.payable_now(100_000, "part", 25) == 25_000
    assert pricing.payable_now(100_000, "full", 25) == 100_000

    rules = [
        {"hours_before": 48, "refund_pct": 100},
        {"hours_before": 24, "charge_nights": 1},
        {"hours_before": 0, "refund_pct": 0},
    ]
    cutoff = pricing.free_cancellation_until(date(2026, 12, 10), time(14, 0), rules)
    assert cutoff is not None
    # 14:00 IST (08:30 UTC) minus 48h = 2026-12-08 08:30 UTC
    assert (cutoff.day, cutoff.hour, cutoff.minute) == (8, 8, 30)
    no_free_rules = [{"hours_before": 0, "refund_pct": 0}]
    assert pricing.free_cancellation_until(date(2026, 12, 10), time(14, 0), no_free_rules) is None

    amt_full, _ = pricing.refund_amount(
        amount_paid=400_000,
        total=400_000,
        first_night=200_000,
        hours_before_check_in=72,
        rules=rules,
    )
    assert amt_full == 400_000

    amt_night, _ = pricing.refund_amount(
        amount_paid=400_000,
        total=400_000,
        first_night=150_000,
        hours_before_check_in=30,
        rules=rules,
    )
    assert amt_night == 250_000

    amt_none, _ = pricing.refund_amount(
        amount_paid=400_000,
        total=400_000,
        first_night=150_000,
        hours_before_check_in=6,
        rules=rules,
    )
    assert amt_none == 0
