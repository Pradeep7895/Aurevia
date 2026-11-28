"""Unit tests for Google OIDC / OAuth PKCE validation logic."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from app.core.errors import AppError
from app.core.security import hash_token
from app.services import google_oauth


def _rsa_keypair() -> tuple[Any, dict[str, str]]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(RSAAlgorithm.to_jwk(priv.public_key()))
    pub_jwk["kid"] = "google-test-kid-1"
    pub_jwk["use"] = "sig"
    pub_jwk["alg"] = "RS256"
    return priv, pub_jwk


def _make_id_token(
    priv: object,
    *,
    kid: str = "google-test-kid-1",
    aud: str = "test-google-client-id.apps.googleusercontent.com",
    iss: str = "https://accounts.google.com",
    sub: str = "112233445566778899",
    email: str = "guest@gmail.com",
    email_verified: object = True,
    nonce: str = "nonce-abc",
    exp_delta: timedelta = timedelta(minutes=10),
) -> str:
    now = datetime.now(UTC)
    payload = {
        "iss": iss,
        "aud": aud,
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "name": "Priya Nair",
        "picture": "https://lh3.googleusercontent.com/a/avatar",
        "nonce": nonce,
        "iat": now,
        "exp": now + exp_delta,
    }
    return pyjwt.encode(payload, priv, algorithm="RS256", headers={"kid": kid})  # type: ignore[arg-type]


async def test_google_id_token_jwks_validation_and_rejections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    priv, pub_jwk = _rsa_keypair()
    other_priv, _ = _rsa_keypair()

    fake_settings = SimpleNamespace(
        google_enabled=True,
        google_client_id="test-google-client-id.apps.googleusercontent.com",
        google_client_secret="test-google-secret",
        resolved_google_redirect_uri="http://localhost:5173/auth/google/callback",
    )
    monkeypatch.setattr(google_oauth, "get_settings", lambda: fake_settings)
    monkeypatch.setattr(
        google_oauth,
        "_fetch_jwks",
        AsyncMock(return_value={"keys": [pub_jwk]}),
    )

    valid_jwt = _make_id_token(priv, nonce="expected-nonce")
    identity = await google_oauth.verify_google_id_token(valid_jwt, "expected-nonce")
    assert identity.sub == "112233445566778899"
    assert identity.email == "guest@gmail.com"
    assert identity.name == "Priya Nair"

    # Bad signature, expired, wrong audience, wrong issuer, wrong nonce, unverified email
    bad_cases = [
        (_make_id_token(other_priv, nonce="expected-nonce"), "expected-nonce", 401),
        (
            _make_id_token(priv, nonce="expected-nonce", exp_delta=timedelta(minutes=-5)),
            "expected-nonce",
            401,
        ),
        (_make_id_token(priv, aud="wrong-aud", nonce="expected-nonce"), "expected-nonce", 401),
        (
            _make_id_token(priv, iss="https://evil.example", nonce="expected-nonce"),
            "expected-nonce",
            401,
        ),
        (_make_id_token(priv, nonce="different-nonce"), "expected-nonce", 401),
        (_make_id_token(priv, email_verified=False, nonce="expected-nonce"), "expected-nonce", 403),
        (
            _make_id_token(priv, email_verified="true", nonce="expected-nonce"),
            "expected-nonce",
            403,
        ),
    ]
    for tok, nonce, status in bad_cases:
        with pytest.raises(AppError) as exc:
            await google_oauth.verify_google_id_token(tok, nonce)
        assert exc.value.status_code == status


async def test_pkce_authorization_and_state_cookie_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_settings = SimpleNamespace(
        google_enabled=True,
        google_client_id="cid-123",
        google_client_secret="sec-123",
        resolved_google_redirect_uri="http://localhost:5173/auth/google/callback",
    )
    monkeypatch.setattr(google_oauth, "get_settings", lambda: fake_settings)

    stored: dict[str, str] = {}

    class _FakeRedis:
        async def set(self, k: str, v: str, ex: int = 0) -> None:
            _ = ex
            stored[k] = v

        async def getdel(self, k: str) -> str | None:
            return stored.pop(k, None)

    redis = _FakeRedis()
    auth_url, state = await google_oauth.start_authorization(
        redis,  # type: ignore[arg-type]
        intent="login",
        next_path="/bookings?tab=upcoming",
    )
    parsed = urlparse(auth_url)
    qs = parse_qs(parsed.query)
    assert qs["client_id"] == ["cid-123"]
    assert qs["redirect_uri"] == ["http://localhost:5173/auth/google/callback"]
    assert qs["scope"] == ["openid email profile"]
    assert qs["code_challenge_method"] == ["S256"]
    assert qs["state"] == [state]

    saved = json.loads(stored[f"oauth:google:{state}"])
    verifier = saved["code_verifier"]
    expected_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert qs["code_challenge"] == [expected_challenge]

    # Missing or mismatched CSRF state cookie must reject before hitting Google
    with pytest.raises(AppError) as exc1:
        await google_oauth.consume_callback(
            redis,  # type: ignore[arg-type]
            code="auth-code",
            state=state,
            cookie_state_hash=hash_token("other-state"),
        )
    assert exc1.value.code == "INVALID_OAUTH_STATE"
