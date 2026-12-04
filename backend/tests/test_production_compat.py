"""Unit tests for cloud/free-tier production compatibility helpers."""

from __future__ import annotations

import ssl
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.db import asyncpg_url_and_args, psycopg_dsn
from app.services import storage
from app.services.email import _send_sync


def test_asyncpg_url_and_args_normalizes_neon_and_supabase_dsns() -> None:
    url, args = asyncpg_url_and_args(
        "postgresql://user:pass@ep-cool-host.neon.tech/neondb"
        "?sslmode=require&channel_binding=require&application_name=aurevia"
    )
    assert url == (
        "postgresql+asyncpg://user:pass@ep-cool-host.neon.tech/neondb?application_name=aurevia"
    )
    assert args == {"ssl": "require"}

    url2, args2 = asyncpg_url_and_args(
        "postgres://u:p@db.supabase.co:5432/postgres?sslmode=verify-full"
    )
    assert url2 == "postgresql+asyncpg://u:p@db.supabase.co:5432/postgres"
    assert isinstance(args2["ssl"], ssl.SSLContext)

    assert (
        psycopg_dsn("postgresql+asyncpg://u:p@host/db?sslmode=require")
        == "postgresql://u:p@host/db?sslmode=require"
    )


def test_storage_url_and_presign_endpoint_modes(monkeypatch: pytest.MonkeyPatch) -> None:
    storage._client.cache_clear()
    s_supa = Settings(
        app_env="test",
        s3_endpoint="https://ref.storage.supabase.co/storage/v1/s3",
        s3_public_url="https://ref.supabase.co/storage/v1/object/public",
        s3_presign_endpoint="https://ref.storage.supabase.co/storage/v1/s3",
        s3_public_bucket_prefix=True,
        s3_bucket="hms",
    )
    monkeypatch.setattr(storage, "get_settings", lambda: s_supa)
    url = storage.public_url("hotels/abc.jpg")
    assert url == "https://ref.supabase.co/storage/v1/object/public/hms/hotels/abc.jpg"
    assert storage.key_from_url(url) == "hotels/abc.jpg"

    s_r2 = Settings(
        app_env="test",
        s3_public_url="https://pub-123.r2.dev",
        s3_public_bucket_prefix=False,
        s3_bucket="hms",
    )
    monkeypatch.setattr(storage, "get_settings", lambda: s_r2)
    url_r2 = storage.public_url("hotels/abc.jpg")
    assert url_r2 == "https://pub-123.r2.dev/hotels/abc.jpg"
    assert storage.key_from_url(url_r2) == "hotels/abc.jpg"


def test_smtp_tls_and_auth_login(monkeypatch: pytest.MonkeyPatch) -> None:
    smtp_inst = MagicMock()
    smtp_cm = MagicMock()
    smtp_cm.__enter__.return_value = smtp_inst
    smtp_factory = MagicMock(return_value=smtp_cm)

    monkeypatch.setattr(
        "app.services.email.get_settings",
        lambda: SimpleNamespace(
            smtp_host="smtp-relay.brevo.com",
            smtp_port=587,
            smtp_username="relay-user",
            smtp_password="relay-password",
            smtp_use_tls=True,
            smtp_use_ssl=False,
            smtp_from="AUREVIA <no-reply@aurevia.app>",
        ),
    )
    monkeypatch.setattr("app.services.email.smtplib.SMTP", smtp_factory)

    _send_sync("guest@example.com", "Hello", "<p>Hi</p>", None)
    smtp_factory.assert_called_once_with("smtp-relay.brevo.com", 587, timeout=10)
    smtp_inst.starttls.assert_called_once()
    smtp_inst.login.assert_called_once_with("relay-user", "relay-password")
    smtp_inst.send_message.assert_called_once()


def test_cron_tick_endpoint_disabled_without_secret_and_blocks_bad_secret(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api.v1 import internal as internal_api

    monkeypatch.setattr(
        internal_api,
        "get_settings",
        lambda: Settings(app_env="test", cron_secret=""),
    )
    assert client.post("/api/v1/internal/cron/tick").status_code == 404

    monkeypatch.setattr(
        internal_api,
        "get_settings",
        lambda: Settings(app_env="test", cron_secret="super-secret-cron-token-1234567890"),
    )
    res_bad = client.post("/api/v1/internal/cron/tick", headers={"X-Cron-Secret": "wrong-secret"})
    assert res_bad.status_code == 403


async def test_inline_worker_runs_review_summary_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    """On free-tier hosts jobs run inline; the summary job lives outside workers/jobs.py."""
    from app.agent import summaries
    from app.services import tasks

    calls: list[tuple[object, ...]] = []

    async def fake_refresh(ctx: dict[str, object], hotel_id: str | None = None) -> int:
        calls.append((ctx["sessionmaker"], hotel_id))
        return 1

    sessionmaker = MagicMock()
    monkeypatch.setattr(summaries, "refresh_review_summaries", fake_refresh)
    monkeypatch.setattr(tasks, "_sessionmaker", sessionmaker)
    await tasks._run_inline("refresh_review_summaries", ("hotel-1",), None)
    assert calls == [(sessionmaker, "hotel-1")]


async def test_brevo_https_api_sends_sender_and_base64_attachment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from unittest.mock import AsyncMock

    import httpx

    from app.services import email as email_service

    captured: dict[str, object] = {}

    class _Resp:
        def raise_for_status(self) -> None:
            return None

    async def _fake_post(
        url: str, *, headers: dict[str, str], json: dict[str, object]
    ) -> _Resp:
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _Resp()

    fake_client = MagicMock()
    fake_client.post = AsyncMock(side_effect=_fake_post)
    fake_cm = MagicMock()
    fake_cm.__aenter__ = AsyncMock(return_value=fake_client)
    fake_cm.__aexit__ = AsyncMock(return_value=None)

    monkeypatch.setattr(
        email_service,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="production",
            brevo_api_key="xkeysib-test-123",
            smtp_from="AUREVIA <pradeepchaudhary789591@gmail.com>",
        ),
    )
    monkeypatch.setattr(httpx, "AsyncClient", lambda timeout=15.0: fake_cm)

    ok = await email_service.send_email(
        "guest@example.com",
        "Booking confirmed\nHMS-123",
        "<p>Voucher</p>",
        [("HMS-123-voucher.pdf", b"%PDF-test", "application/pdf")],
    )
    assert ok is True
    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["headers"] == {
        "api-key": "xkeysib-test-123",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    body = captured["json"]
    assert isinstance(body, dict)
    assert body["sender"] == {
        "email": "pradeepchaudhary789591@gmail.com",
        "name": "AUREVIA",
    }
    assert body["to"] == [{"email": "guest@example.com"}]
    assert body["subject"] == "Booking confirmed HMS-123"
    assert body["attachment"] == [
        {"name": "HMS-123-voucher.pdf", "content": "JVBERi10ZXN0"}
    ]
