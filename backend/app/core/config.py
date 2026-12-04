"""Application settings, loaded from environment variables / .env files."""

import hashlib
import hmac
from functools import lru_cache
from ipaddress import IPv4Network, IPv6Network, ip_network
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_SECRET_WORDS = frozenset({"", "secret", "default", "dev-secret", "password"})
_WEAK_SECRET_PREFIXES = ("change-me", "changeme", "replace-me")


def _is_weak_secret(value: str) -> bool:
    normalized = value.strip().lower()
    return (
        len(value) < 32
        or normalized in _WEAK_SECRET_WORDS
        or normalized.startswith(_WEAK_SECRET_PREFIXES)
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # backend/.env first, then the repo-root .env used by docker compose
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "AUREVIA API"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173"
    trusted_proxies: str = ""
    log_level: str = "INFO"

    # Database / cache
    database_url: str = "postgresql+asyncpg://hms:hms@localhost:5432/hms"
    redis_url: str = "redis://localhost:6379/0"

    # Auth
    jwt_secret: str = "change-me"
    jwt_purpose_secret: str = ""
    checkin_hmac_secret: str = ""
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    aurevia_super_admin_email: str = ""
    aurevia_super_admin_google_sub: str = ""
    super_admin_reauth_minutes: int = Field(default=15, ge=1, le=120)

    # Razorpay
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # Groq / AI
    groq_api_key: str = ""
    groq_model: str = ""
    groq_fallback_model: str = ""
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # Storage
    s3_endpoint: str = "http://localhost:8333"
    # Base URL browsers use to fetch public files (differs from s3_endpoint inside Docker)
    s3_public_url: str = "http://localhost:8333"
    s3_presign_endpoint: str = ""
    s3_public_bucket_prefix: bool = True
    s3_region: str = "us-east-1"
    s3_bucket: str = "hms"
    s3_access_key: str = ""
    s3_secret_key: str = ""

    # Email / SMS
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    smtp_use_ssl: bool = False
    smtp_from: str = "AUREVIA <no-reply@aurevia.local>"
    brevo_api_key: str = ""
    sms_provider: str = "none"
    sms_api_key: str = ""

    # Free-tier worker / cron fallback (when no separate ARQ worker container is running)
    enable_inline_worker: bool = False
    cron_secret: str = ""

    # Business defaults (overridable later via admin settings)
    hold_minutes: int = Field(default=10, ge=1)
    default_commission_pct: float = Field(default=15, ge=0, le=100)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def trusted_proxy_networks(self) -> tuple[IPv4Network | IPv6Network, ...]:
        nets: list[IPv4Network | IPv6Network] = []
        for entry in self.trusted_proxies.split(","):
            cidr = entry.strip()
            if cidr:
                nets.append(ip_network(cidr, strict=False))
        return tuple(nets)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    @property
    def resolved_google_redirect_uri(self) -> str:
        return (
            self.google_redirect_uri.strip()
            or f"{self.app_base_url.rstrip('/')}/auth/google/callback"
        )

    @property
    def normalized_super_admin_email(self) -> str:
        return self.aurevia_super_admin_email.strip().lower()

    @property
    def normalized_super_admin_sub(self) -> str:
        return self.aurevia_super_admin_google_sub.strip()

    @property
    def super_admin_configured(self) -> bool:
        return bool(self.normalized_super_admin_email or self.normalized_super_admin_sub)

    def _derived_secret(self, domain: bytes) -> str:
        return hmac.new(self.jwt_secret.encode(), domain, hashlib.sha256).hexdigest()

    @property
    def purpose_token_key(self) -> str:
        return self.jwt_purpose_secret or self._derived_secret(b"aurevia:purpose-token:v1")

    @property
    def checkin_signing_key(self) -> str:
        return self.checkin_hmac_secret or self._derived_secret(b"aurevia:checkin-qr:v1")

    @model_validator(mode="after")
    def _validate_secrets(self) -> "Settings":
        sa_email = self.aurevia_super_admin_email.strip()
        if sa_email and ("@" not in sa_email or any(c.isspace() for c in sa_email)):
            raise ValueError("AUREVIA_SUPER_ADMIN_EMAIL must be a valid email address.")
        if self.app_env in ("production", "staging"):
            if _is_weak_secret(self.jwt_secret):
                raise ValueError(
                    "JWT_SECRET must be >= 32 non-placeholder characters in staging/production."
                )
            for name, val in (
                ("JWT_PURPOSE_SECRET", self.jwt_purpose_secret),
                ("CHECKIN_HMAC_SECRET", self.checkin_hmac_secret),
                ("CRON_SECRET", self.cron_secret),
            ):
                if val:
                    if _is_weak_secret(val):
                        raise ValueError(
                            f"{name} must be >= 32 non-placeholder chars in staging/production."
                        )
                    if val == self.jwt_secret:
                        raise ValueError(f"{name} must differ from JWT_SECRET.")
            if not self.super_admin_configured:
                # Unconfigured, every active ADMIN row counts as Super Admin (see super_admin.py).
                raise ValueError(
                    "Set AUREVIA_SUPER_ADMIN_EMAIL and/or AUREVIA_SUPER_ADMIN_GOOGLE_SUB "
                    "in staging/production."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
