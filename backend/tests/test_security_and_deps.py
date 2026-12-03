"""Unit tests for security tokens, auth dependencies, headers, and rate limits."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.deps import _user_from_token, client_ip, current_hotel, current_user, require_role
from app.core.errors import AppError, ForbiddenError
from app.core.logging import RequestIdMiddleware, SecurityHeadersMiddleware
from app.core.ratelimit import enforce, hit, reset
from app.core.security import (
    ALGORITHM,
    create_access_token,
    create_purpose_token,
    decode_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.models.enums import Role, UserStatus


def test_password_hash_and_verify() -> None:
    pw = "Super$ecret123!"
    hashed = hash_password(pw)
    assert hashed != pw
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong-password", hashed) is False
    assert verify_password(pw, None) is False
    assert verify_password(pw, "not-an-argon2-hash") is False


def test_access_and_purpose_tokens() -> None:
    uid = uuid.uuid4()
    access = create_access_token(uid, "guest")
    payload = decode_token(access, "access")
    assert payload is not None
    assert payload["sub"] == str(uid)
    assert payload["role"] == "guest"
    assert decode_token(access, "reset") is None

    purpose = create_purpose_token(uid, "verify_email", 15)
    p_payload = decode_token(purpose, "verify_email")
    assert p_payload is not None
    assert p_payload["sub"] == str(uid)
    assert "jti" in p_payload
    assert decode_token(purpose, "access") is None


def test_expired_or_tampered_jwt_rejected() -> None:
    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "type": "access",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        settings.jwt_secret,
        algorithm=ALGORITHM,
    )
    assert decode_token(expired, "access") is None
    bad_sig = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "access", "exp": datetime.now(UTC) + timedelta(hours=1)},
        "completely-wrong-secret-key-at-least-32-bytes",
        algorithm=ALGORITHM,
    )
    assert decode_token(bad_sig, "access") is None
    assert decode_token("not.a.jwt", "access") is None


def test_refresh_token_generation_and_hashing() -> None:
    raw, hashed = new_refresh_token()
    assert len(raw) >= 40
    assert len(hashed) == 64
    assert hashed == hash_token(raw)
    assert hashed != raw


async def test_user_from_token_validation() -> None:
    uid = uuid.uuid4()
    token = create_access_token(uid, "guest")

    active_user = SimpleNamespace(id=uid, role=Role.GUEST, status=UserStatus.ACTIVE)
    session = MagicMock()
    session.get = AsyncMock(return_value=active_user)
    assert await _user_from_token(session, token) is active_user  # type: ignore[comparison-overlap]
    assert await _user_from_token(session, None) is None
    assert await _user_from_token(session, "bad-token") is None

    suspended_user = SimpleNamespace(id=uid, role=Role.GUEST, status=UserStatus.SUSPENDED)
    session.get = AsyncMock(return_value=suspended_user)
    assert await _user_from_token(session, token) is None

    session.get = AsyncMock(return_value=None)
    assert await _user_from_token(session, token) is None

    # Invalid UUID inside sub claim
    bad_sub = jwt.encode(
        {"sub": "not-a-uuid", "type": "access", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        get_settings().jwt_secret,
        algorithm=ALGORITHM,
    )
    assert await _user_from_token(session, bad_sub) is None


async def test_current_user_and_role_guards() -> None:
    session = MagicMock()
    session.get = AsyncMock(return_value=None)
    with pytest.raises(AppError) as exc:
        await current_user(session, None)
    assert exc.value.status_code == 401

    guest = SimpleNamespace(id=uuid.uuid4(), role=Role.GUEST, status=UserStatus.ACTIVE)
    checker = require_role(Role.HOTEL, Role.ADMIN)
    with pytest.raises(ForbiddenError):
        await checker(guest)  # type: ignore[arg-type]

    hotel_user = SimpleNamespace(id=uuid.uuid4(), role=Role.HOTEL, status=UserStatus.ACTIVE)
    assert await checker(hotel_user) is hotel_user  # type: ignore[arg-type,comparison-overlap]


async def test_current_hotel_dependency() -> None:
    user = SimpleNamespace(id=uuid.uuid4(), role=Role.HOTEL)
    session = MagicMock()
    session.scalar = AsyncMock(return_value=None)
    with pytest.raises(ForbiddenError):
        await current_hotel(user, session)  # type: ignore[arg-type]

    hotel = SimpleNamespace(id=uuid.uuid4(), owner_user_id=user.id)
    session.scalar = AsyncMock(return_value=hotel)
    assert await current_hotel(user, session) is hotel  # type: ignore[arg-type,comparison-overlap]


def test_client_ip_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import deps

    # Default: no trusted proxies configured -> X-Forwarded-For is ignored cleanly
    monkeypatch.setattr(
        deps,
        "get_settings",
        lambda: SimpleNamespace(trusted_proxy_networks=()),
    )
    req_forwarded = SimpleNamespace(
        headers={"x-forwarded-for": "203.0.113.10, 10.0.0.1"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert client_ip(req_forwarded) == "127.0.0.1"  # type: ignore[arg-type]

    # When behind configured trusted proxies, pick the rightmost untrusted hop
    from ipaddress import ip_network

    monkeypatch.setattr(
        deps,
        "get_settings",
        lambda: SimpleNamespace(
            trusted_proxy_networks=(ip_network("127.0.0.1/32"), ip_network("10.0.0.0/8"))
        ),
    )
    req_spoofed_chain = SimpleNamespace(
        headers={"x-forwarded-for": "198.51.100.99, 203.0.113.10, 10.0.0.1"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert client_ip(req_spoofed_chain) == "203.0.113.10"  # type: ignore[arg-type]

    # Malformed X-Forwarded-For falls back to peer IP
    req_malformed = SimpleNamespace(
        headers={"x-forwarded-for": "not-an-ip, 10.0.0.1"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert client_ip(req_malformed) == "127.0.0.1"  # type: ignore[arg-type]

    req_direct = SimpleNamespace(headers={}, client=SimpleNamespace(host="198.51.100.7"))
    assert client_ip(req_direct) == "198.51.100.7"  # type: ignore[arg-type]

    req_none = SimpleNamespace(headers={}, client=None)
    assert client_ip(req_none) == "unknown"  # type: ignore[arg-type]


def test_security_headers_and_request_id_middleware() -> None:
    mini = FastAPI()
    mini.add_middleware(SecurityHeadersMiddleware)
    mini.add_middleware(RequestIdMiddleware)

    @mini.get("/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    tc = TestClient(mini)
    r1 = tc.get("/ping", headers={"X-Request-ID": "trace-abc-123"})
    assert r1.status_code == 200
    assert r1.headers["X-Request-ID"] == "trace-abc-123"
    assert r1.headers["X-Content-Type-Options"] == "nosniff"
    assert r1.headers["X-Frame-Options"] == "DENY"
    assert r1.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Permissions-Policy" in r1.headers
    assert "default-src 'none'" in r1.headers["Content-Security-Policy"]
    assert "Strict-Transport-Security" not in r1.headers

    r_https = TestClient(mini, base_url="https://testserver").get("/ping")
    assert r_https.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"
    assert len(r_https.headers["X-Request-ID"]) == 16


async def test_ratelimit_hit_enforce_and_reset() -> None:
    redis = MagicMock()
    redis.incr = AsyncMock(side_effect=[1, 2, 3, 1])
    redis.expire = AsyncMock()
    redis.ttl = AsyncMock(return_value=42)
    redis.delete = AsyncMock()

    await enforce(redis, "login:1.2.3.4", limit=2, window_seconds=60, message="Slow down")
    redis.expire.assert_awaited_once_with("rl:login:1.2.3.4", 60)

    await enforce(redis, "login:1.2.3.4", limit=2, window_seconds=60, message="Slow down")
    assert redis.expire.await_count == 1

    with pytest.raises(AppError) as exc:
        await enforce(redis, "login:1.2.3.4", limit=2, window_seconds=60, message="Slow down")
    assert exc.value.status_code == 429
    assert exc.value.code == "TOO_MANY_REQUESTS"
    assert exc.value.details == {"retry_after_seconds": 42}

    assert await hit(redis, "otp:a@b.com", limit=5, window_seconds=300) == 1
    assert redis.expire.await_count == 2
    await reset(redis, "login:1.2.3.4")
    redis.delete.assert_awaited_once_with("rl:login:1.2.3.4")


def test_production_secret_guard_and_key_separation_aur004(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydantic import ValidationError

    from app.services import documents

    for env in ("production", "staging"):
        for weak in ("change-me", "change-me-to-a-long-random-string", "short-key", "secret"):
            with pytest.raises(ValidationError):
                Settings(app_env=env, jwt_secret=weak)

    strong = "k" * 40
    sa = "owner@aurevia.example"
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret=strong,
            jwt_purpose_secret=strong,
            aurevia_super_admin_email=sa,
        )

    prod = Settings(app_env="production", jwt_secret=strong, aurevia_super_admin_email=sa)
    assert prod.purpose_token_key != prod.jwt_secret
    assert prod.checkin_signing_key != prod.jwt_secret
    assert prod.purpose_token_key != prod.checkin_signing_key

    # Purpose tokens and access tokens use distinct signing keys (cross-signing rejected)
    uid = uuid.uuid4()
    s = get_settings()
    forged_purpose = jwt.encode(
        {
            "sub": str(uid),
            "type": "verify_email",
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        },
        s.jwt_secret,
        algorithm=ALGORITHM,
    )
    assert decode_token(forged_purpose, "verify_email") is None

    forged_access = jwt.encode(
        {
            "sub": str(uid),
            "role": "admin",
            "type": "access",
            "exp": datetime.now(UTC) + timedelta(minutes=10),
        },
        s.purpose_token_key,
        algorithm=ALGORITHM,
    )
    assert decode_token(forged_access, "access") is None

    # Check-in HMAC respects isolated checkin_signing_key
    t1 = documents.checkin_token("HMS-KEY111")
    monkeypatch.setattr(s, "checkin_hmac_secret", "m" * 40)
    t2 = documents.checkin_token("HMS-KEY111")
    assert t1 != t2
    assert documents.verify_checkin_token(t2) == "HMS-KEY111"
    assert documents.verify_checkin_token(t1) is None


def test_email_render_escapes_html_paragraphs_aur007() -> None:
    from app.services import email

    html_out = email.render(
        "Subject <script>alert(1)</script>",
        [
            'Special request: <a href="https://evil.example">Verify ID</a>',
            "",
            "Plain & clean <img src=x onerror=alert(1)>",
        ],
        ('Open <b id="x">Now</b>', 'https://aurevia.example/?a=1&b="2"'),
    )
    assert "<script>" not in html_out
    assert '<a href="https://evil.example">' not in html_out
    assert "<img " not in html_out
    assert "&lt;script&gt;" in html_out
    assert "&lt;a href=&quot;https://evil.example&quot;&gt;Verify ID&lt;/a&gt;" in html_out
    assert "Plain &amp; clean &lt;img" in html_out
    # 2 non-empty body paragraphs + 2 CTA paragraphs + 1 footer paragraph = 5
    assert html_out.count("<p ") == 5


def test_production_disables_openapi_and_docs_aur010() -> None:
    from app.main import create_app

    prod_app = create_app(
        Settings(
            app_env="production",
            jwt_secret="p" * 40,
            aurevia_super_admin_email="owner@aurevia.example",
        )
    )
    assert prod_app.docs_url is None
    assert prod_app.openapi_url is None


async def test_storage_upload_hardening_aur009(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from PIL import Image

    from app.services import storage

    # 1. Non-WEBP RIFF (e.g. WAV) disguised as image/webp must be rejected
    with pytest.raises(AppError) as wav_exc:
        storage._check("image/webp", b"RIFF\x24\x00\x00\x00WAVEfmt ", storage.IMAGE_TYPES, 1024)
    assert wav_exc.value.code == "UNSUPPORTED_FILE"

    # 2. Corrupt image bytes with valid JPEG header must fail decoding cleanly
    with pytest.raises(AppError) as bad_jpg:
        storage._sanitize_image("jpg", b"\xff\xd8\xff\xe0corrupt")
    assert bad_jpg.value.code == "UNSUPPORTED_FILE"

    # 3. Valid JPEG with EXIF metadata is re-encoded without EXIF tags
    img = Image.new("RGB", (8, 8), color=(12, 34, 56))
    exif = img.getexif()
    exif[0x010E] = "Sensitive GPS / Camera Tag"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    assert b"Sensitive GPS" in buf.getvalue()

    sanitized = storage._sanitize_image("jpg", buf.getvalue())
    assert b"Sensitive GPS" not in sanitized
    with Image.open(io.BytesIO(sanitized)) as cleaned:
        assert len(cleaned.getexif()) == 0

    # 4. read_upload checks MIME before reading and aborts above size cap
    bad_mime = SimpleNamespace(content_type="text/html", read=AsyncMock())
    with pytest.raises(AppError) as mime_exc:
        await storage.read_upload(bad_mime)  # type: ignore[arg-type]
    assert mime_exc.value.code == "UNSUPPORTED_FILE"
    bad_mime.read.assert_not_awaited()

    big = SimpleNamespace(
        content_type="image/png",
        read=AsyncMock(side_effect=[b"x" * (storage.MAX_IMAGE_BYTES + 1), b""]),
    )
    with pytest.raises(AppError) as size_exc:
        await storage.read_upload(big)  # type: ignore[arg-type]
    assert size_exc.value.status_code == 413

    # 5. Private signed_url enforces attachment disposition
    seen_params: dict[str, object] = {}

    class _FakeS3:
        def generate_presigned_url(
            self, _op: str, Params: dict[str, object], ExpiresIn: int
        ) -> str:
            seen_params.update(Params)
            return f"https://s3.test/signed?exp={ExpiresIn}"

    monkeypatch.setattr(storage, "_client", lambda _url: _FakeS3())
    url = storage.signed_url("documents/h1/gst.pdf")
    assert url.startswith("https://s3.test/signed")
    assert seen_params["ResponseContentDisposition"] == "attachment"


def test_password_hardening_and_non_root_dockerfiles_aur015() -> None:
    from pathlib import Path

    from pydantic import ValidationError

    from app.schemas.auth import RegisterGuest

    for bad_pw in ("password123", "aaaaaaaa1", "a1" * 101):
        with pytest.raises(ValidationError):
            RegisterGuest(
                full_name="Test User",
                email="test@example.com",
                password=bad_pw,
            )

    ok_guest = RegisterGuest(
        full_name="Test User",
        email="test@example.com",
        password="Passw0rd!",
    )
    assert ok_guest.password == "Passw0rd!"

    root = Path(__file__).resolve().parents[2]
    backend_df = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    frontend_df = (root / "frontend" / "Dockerfile").read_text(encoding="utf-8")
    assert "USER appuser" in backend_df
    assert "USER node" in frontend_df


def test_render_blueprint_trusts_its_load_balancer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Behind Render every request comes from a private LB address; visitors must stay distinct."""
    from pathlib import Path

    import yaml  # type: ignore[import-untyped]

    from app.core import deps

    blueprint = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "render.yaml").read_text(encoding="utf-8")
    )
    env = {e["key"]: e.get("value") for e in blueprint["services"][0]["envVars"]}
    nets = Settings(app_env="test", trusted_proxies=env["TRUSTED_PROXIES"]).trusted_proxy_networks
    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(trusted_proxy_networks=nets))

    def via_lb(xff: str) -> str:
        req = SimpleNamespace(
            headers={"x-forwarded-for": xff}, client=SimpleNamespace(host="10.204.7.12")
        )
        return client_ip(req)  # type: ignore[arg-type]

    assert via_lb("203.0.113.10") == "203.0.113.10"
    assert via_lb("198.51.100.20") == "198.51.100.20"
    # A spoofed left-most hop is ignored: the LB appends the real peer on the right.
    assert via_lb("1.1.1.1, 203.0.113.10") == "203.0.113.10"


def test_hsts_sent_in_production_behind_tls_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import logging as app_logging

    mini = FastAPI()
    mini.add_middleware(SecurityHeadersMiddleware)

    @mini.get("/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    monkeypatch.setattr(app_logging, "get_settings", lambda: SimpleNamespace(is_production=True))
    r = TestClient(mini).get("/ping")  # proxy forwards plain http
    assert r.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"


def test_production_requires_configured_super_admin() -> None:
    from pydantic import ValidationError

    strong = "k" * 40
    for env in ("production", "staging"):
        with pytest.raises(ValidationError, match="AUREVIA_SUPER_ADMIN"):
            Settings(app_env=env, jwt_secret=strong)
        assert Settings(
            app_env=env, jwt_secret=strong, aurevia_super_admin_google_sub="1234567890"
        ).super_admin_configured


def test_seed_refuses_production_and_staging(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import seed

    for env in ("production", "staging"):
        monkeypatch.setattr(seed, "get_settings", lambda env=env: SimpleNamespace(app_env=env))
        with pytest.raises(SystemExit):
            seed._refuse_outside_dev()
    monkeypatch.setattr(seed, "get_settings", lambda: SimpleNamespace(app_env="development"))
    seed._refuse_outside_dev()
