"""Booking voucher and GST invoice PDFs (ReportLab), plus .ics calendar files."""

import hashlib
import hmac
import io
from datetime import UTC, datetime
from typing import Any

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.core.config import get_settings
from app.models import Booking, Hotel

TEAL = colors.HexColor("#173E37")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748b")
LINE = colors.HexColor("#e2e8f0")


def rupees(paise: int) -> str:
    """Indian digit grouping without relying on locale (PDF fonts lack the rupee glyph)."""
    neg = paise < 0
    value = f"{abs(paise) / 100:.2f}"
    whole, frac = value.split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{'-' if neg else ''}Rs. {whole}.{frac}"


def checkin_token(code: str) -> str:
    key = get_settings().checkin_signing_key.encode()
    sig = hmac.new(key, code.encode(), hashlib.sha256).hexdigest()
    return f"HMS:{code}:{sig[:16]}"


def verify_checkin_token(token: str) -> str | None:
    parts = token.strip().split(":")
    if len(parts) != 3 or parts[0] != "HMS":
        return None
    code = parts[1]
    return code if hmac.compare_digest(checkin_token(code), token.strip()) else None


def _header(c: canvas.Canvas, title: str, subtitle: str) -> float:
    width, height = (float(v) for v in A4)
    c.setFillColor(TEAL)
    c.rect(0, height - 32 * mm, width, 32 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(18 * mm, height - 16 * mm, "AUREVIA")
    c.setFont("Helvetica", 10)
    c.drawString(18 * mm, height - 23 * mm, subtitle)
    c.setFont("Helvetica-Bold", 14)
    c.drawRightString(width - 18 * mm, height - 18 * mm, title)
    return float(height - 44 * mm)


def _kv(c: canvas.Canvas, x: float, y: float, label: str, value: str, w: float = 80 * mm) -> None:
    c.setFont("Helvetica", 8)
    c.setFillColor(MUTED)
    c.drawString(x, y, label.upper())
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(SLATE)
    c.drawString(x, y - 5 * mm, value[:60])


def _qr(c: canvas.Canvas, data: str, x: float, y: float, size: float) -> None:
    widget = QrCodeWidget(data)
    b = widget.getBounds()
    d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0])
    d.add(widget)
    renderPDF.draw(d, c, x, y)


def voucher_pdf(booking: Booking, hotel: Hotel, rooms: list[dict[str, Any]]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, _ = A4
    y = _header(c, "Booking voucher", "Stays near you, booked in minutes")
    c.setFillColor(SLATE)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(18 * mm, y, hotel.name)
    c.setFont("Helvetica", 10)
    c.setFillColor(MUTED)
    c.drawString(
        18 * mm, y - 6 * mm, f"{hotel.address_line}, {hotel.city} {hotel.pincode}".strip(", ")
    )
    if hotel.contact_phone:
        c.drawString(18 * mm, y - 11 * mm, f"Phone: {hotel.contact_phone}")
    _qr(c, checkin_token(booking.code), width - 52 * mm, y - 30 * mm, 34 * mm)
    c.setFont("Helvetica", 8)
    c.drawCentredString(width - 35 * mm, y - 34 * mm, "Show at check-in")

    y -= 26 * mm
    _kv(c, 18 * mm, y, "Booking ID", booking.code)
    _kv(c, 70 * mm, y, "Status", booking.status.value.replace("_", " ").title())
    y -= 16 * mm
    _kv(
        c,
        18 * mm,
        y,
        "Check-in",
        f"{booking.check_in:%a, %d %b %Y} from {hotel.check_in_time:%H:%M}",
    )
    _kv(
        c,
        100 * mm,
        y,
        "Check-out",
        f"{booking.check_out:%a, %d %b %Y} by {hotel.check_out_time:%H:%M}",
    )
    y -= 16 * mm
    guests = f"{booking.adults} adult(s)"
    if booking.children_ages:
        guests += f", {len(booking.children_ages)} child(ren)"
    _kv(c, 18 * mm, y, "Guest", booking.guest_details.get("name", ""))
    _kv(c, 100 * mm, y, "Guests / nights", f"{guests} · {booking.nights} night(s)")

    y -= 16 * mm
    c.setStrokeColor(LINE)
    c.line(18 * mm, y, width - 18 * mm, y)
    y -= 8 * mm
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(SLATE)
    c.drawString(18 * mm, y, "Rooms")
    for r in rooms:
        y -= 7 * mm
        c.setFont("Helvetica", 10)
        line = f"{r['room_type']} · {r['plan']}"
        if r.get("room_number"):
            line += f" · Room {r['room_number']} (floor {r['floor']})"
        elif r.get("floor_band"):
            line += f" · {r['floor_band']}"
        c.drawString(20 * mm, y, line[:95])
    if booking.addons:
        y -= 10 * mm
        c.setFont("Helvetica-Bold", 11)
        c.drawString(18 * mm, y, "Add-ons")
        for a in booking.addons:
            y -= 7 * mm
            c.setFont("Helvetica", 10)
            c.drawString(20 * mm, y, f"{a.name} x{a.quantity}")
    if booking.special_requests:
        y -= 10 * mm
        c.setFont("Helvetica-Bold", 11)
        c.drawString(18 * mm, y, "Special requests")
        y -= 7 * mm
        c.setFont("Helvetica", 10)
        c.drawString(20 * mm, y, booking.special_requests[:110])

    y -= 14 * mm
    c.line(18 * mm, y, width - 18 * mm, y)
    y -= 9 * mm
    rows = [
        ("Total", rupees(booking.total)),
        ("Paid", rupees(booking.amount_paid)),
        (
            "Due at hotel",
            rupees(max(0, booking.total - booking.amount_paid + booking.amount_refunded)),
        ),
    ]
    for label, value in rows:
        c.setFont("Helvetica", 10)
        c.setFillColor(MUTED)
        c.drawString(18 * mm, y, label)
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(SLATE)
        c.drawRightString(width - 18 * mm, y, value)
        y -= 6 * mm
    y -= 6 * mm
    c.setFont("Helvetica", 8)
    c.setFillColor(MUTED)
    policy = booking.cancellation_policy or {}
    c.drawString(
        18 * mm,
        y,
        f"Cancellation: {policy.get('name', '')} - {policy.get('description', '')}"[:120],
    )
    y -= 5 * mm
    c.drawString(
        18 * mm,
        y,
        (hotel.policies or {}).get("id_proof", "Carry a government photo ID for every adult.")[
            :120
        ],
    )
    c.showPage()
    c.save()
    return buf.getvalue()


def invoice_pdf(booking: Booking, hotel: Hotel) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, _ = A4
    y = _header(
        c, "Tax invoice", f"Invoice no. INV-{booking.code[4:]} · {datetime.now(UTC):%d %b %Y}"
    )
    c.setFillColor(SLATE)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * mm, y, "Service provider")
    c.drawString(110 * mm, y, "Billed to")
    c.setFont("Helvetica", 10)
    c.setFillColor(MUTED)
    left = [
        hotel.name,
        hotel.address_line,
        f"{hotel.city} {hotel.pincode}",
        f"GSTIN: {hotel.gstin or 'N/A'}",
    ]
    gst = booking.gst_details or {}
    right = [
        gst.get("company_name") or booking.guest_details.get("name", ""),
        gst.get("address") or booking.guest_details.get("email", ""),
        f"GSTIN: {gst['gstin']}" if gst.get("gstin") else "",
    ]
    for i, (lv, rv) in enumerate(zip(left, right + [""] * (len(left) - len(right)), strict=False)):
        c.drawString(18 * mm, y - (6 + i * 5) * mm, (lv or "")[:50])
        c.drawString(110 * mm, y - (6 + i * 5) * mm, (rv or "")[:50])
    y -= 34 * mm
    c.setFillColor(SLATE)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(
        18 * mm,
        y,
        f"Booking {booking.code} · {booking.check_in:%d %b %Y} - {booking.check_out:%d %b %Y}",
    )
    y -= 8 * mm
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(18 * mm, y - 2 * mm, width - 36 * mm, 8 * mm, stroke=0, fill=1)
    c.setFillColor(SLATE)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(20 * mm, y + 1 * mm, "Description")
    c.drawString(120 * mm, y + 1 * mm, "SAC")
    c.drawRightString(width - 20 * mm, y + 1 * mm, "Amount")
    c.setFont("Helvetica", 9)
    lines: list[tuple[str, str, int]] = []
    breakdown = booking.price_breakdown or {}
    for r in breakdown.get("rooms", []):
        lines.append(
            (
                f"{r['room_type_name']} - {r['rate_plan_name']} ({len(r['nights'])} night(s))",
                "996311",
                r["subtotal"],
            )
        )
    for a in breakdown.get("addons", []):
        lines.append((f"{a['name']} x{a['quantity']}", "998552", a["total"]))
    for desc, sac, amount in lines:
        y -= 7 * mm
        c.drawString(20 * mm, y, desc[:70])
        c.drawString(120 * mm, y, sac)
        c.drawRightString(width - 20 * mm, y, rupees(amount))
    y -= 10 * mm
    c.setStrokeColor(LINE)
    c.line(110 * mm, y + 4 * mm, width - 18 * mm, y + 4 * mm)
    totals = [
        ("Subtotal", booking.subtotal),
        ("Discount", -booking.discount),
        ("GST (CGST + SGST)", booking.tax),
        ("Total", booking.total),
        ("Extra charges at hotel", booking.extra_charges),
        ("Amount paid", booking.amount_paid),
        ("Refunded", -booking.amount_refunded),
    ]
    for label, amount in totals:
        if label in ("Discount", "Extra charges at hotel", "Refunded") and not amount:
            continue
        c.setFont("Helvetica-Bold" if label == "Total" else "Helvetica", 10)
        c.drawString(112 * mm, y, label)
        c.drawRightString(width - 20 * mm, y, rupees(amount))
        y -= 6 * mm
    c.setFont("Helvetica", 8)
    c.setFillColor(MUTED)
    c.drawString(
        18 * mm,
        18 * mm,
        "This is a computer-generated invoice. GST split equally between CGST and SGST for intra-state supply.",
    )
    c.showPage()
    c.save()
    return buf.getvalue()


def _ics_text(value: str | None) -> str:
    cleaned = " ".join((value or "").splitlines())
    return cleaned.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")


def calendar_ics(booking: Booking, hotel: Hotel) -> str:
    def fmt(d: Any) -> str:
        return f"{d:%Y%m%d}"

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    code = _ics_text(booking.code)
    hotel_name = _ics_text(hotel.name)
    location = f"{_ics_text(hotel.address_line)}\\, {_ics_text(hotel.city)}"
    return "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//AUREVIA//Booking//EN",
            "BEGIN:VEVENT",
            f"UID:{code}@hms",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{fmt(booking.check_in)}",
            f"DTEND;VALUE=DATE:{fmt(booking.check_out)}",
            f"SUMMARY:Stay at {hotel_name}",
            f"LOCATION:{location}",
            f"DESCRIPTION:Booking {code}. Check-in from {hotel.check_in_time:%H:%M}.",
            "END:VEVENT",
            "END:VCALENDAR",
            "",
        ]
    )
