"""Transactional email. Brevo HTTPS API (cloud) or SMTP (Mailpit in dev). Failures are logged, never raised."""

import asyncio
import base64
import html
import logging
import smtplib
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

BRAND = "AUREVIA"
ACCENT = "#173E37"
GOLD = "#D8BC83"


def render(title: str, paragraphs: list[str], cta: tuple[str, str] | None = None) -> str:
    body = "".join(
        f'<p style="margin:0 0 14px;line-height:1.6;color:#334155">{html.escape(p)}</p>'
        for p in paragraphs
        if p
    )
    button = ""
    if cta:
        label, url = cta
        button = (
            f'<p style="margin:24px 0"><a href="{html.escape(url)}" '
            f'style="background:{ACCENT};color:#F0E8D7;padding:12px 20px;border-radius:8px;'
            f'text-decoration:none;font-weight:600">{html.escape(label)}</a></p>'
            f'<p style="font-size:12px;color:#64748b">Or open this link: {html.escape(url)}</p>'
        )
    return (
        '<div style="font-family:Segoe UI,Helvetica,Arial,sans-serif;background:#f1f5f9;padding:24px">'
        '<div style="max-width:560px;margin:auto;background:#fff;border-radius:12px;padding:28px">'
        f'<div style="font-weight:800;font-size:20px;letter-spacing:0.12em;color:{ACCENT};'
        f'border-bottom:2px solid {GOLD};padding-bottom:12px;margin-bottom:18px">{BRAND}</div>'
        f'<h1 style="font-size:20px;margin:0 0 16px;color:#0f172a">{html.escape(title)}</h1>'
        f"{body}{button}"
        '<p style="font-size:12px;color:#94a3b8;margin-top:28px">You received this email because '
        f"of activity on your {BRAND} account.</p></div></div>"
    )


def _send_sync(
    to: str, subject: str, html_body: str, attachments: list[tuple[str, bytes, str]] | None
) -> None:
    settings = get_settings()
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = " ".join(subject.splitlines())
    msg.set_content("This email needs an HTML-capable client.")
    msg.add_alternative(html_body, subtype="html")
    for filename, data, mime in attachments or []:
        maintype, subtype = mime.split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
    smtp_cls = smtplib.SMTP_SSL if settings.smtp_use_ssl else smtplib.SMTP
    with smtp_cls(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_use_tls and not settings.smtp_use_ssl:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
        if settings.smtp_username and settings.smtp_password:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(msg)


async def _send_brevo_api(
    to: str, subject: str, html_body: str, attachments: list[tuple[str, bytes, str]] | None
) -> None:
    settings = get_settings()
    sender_name, sender_email = parseaddr(settings.smtp_from)
    sender: dict[str, str] = {"email": sender_email or settings.smtp_from}
    if sender_name:
        sender["name"] = sender_name
    payload: dict[str, Any] = {
        "sender": sender,
        "to": [{"email": to}],
        "subject": " ".join(subject.splitlines()),
        "htmlContent": html_body,
    }
    if attachments:
        payload["attachment"] = [
            {"name": filename, "content": base64.b64encode(data).decode("ascii")}
            for filename, data, _mime in attachments
        ]
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": settings.brevo_api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
        )
        resp.raise_for_status()


async def send_email(
    to: str,
    subject: str,
    html_body: str,
    attachments: list[tuple[str, bytes, str]] | None = None,
) -> bool:
    settings = get_settings()
    if settings.app_env == "test":
        return True
    try:
        if settings.brevo_api_key:
            await _send_brevo_api(to, subject, html_body, attachments)
        else:
            await asyncio.to_thread(_send_sync, to, subject, html_body, attachments)
        return True
    except Exception as exc:  # noqa: BLE001 - email must never break a request
        logger.warning("Email to %s failed: %s", to, exc)
        return False
