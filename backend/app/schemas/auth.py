import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import HotelStatus, Role, UserStatus
from app.schemas.common import ORMModel

PHONE_RE = re.compile(r"^\+?[0-9]{10,15}$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z0-9]{13}$")
_WEAK_PASSWORDS = frozenset(
    {
        "password1",
        "password12",
        "password123",
        "qwerty123",
        "welcome1",
        "welcome123",
        "letmein1",
        "admin123",
        "admin1234",
        "12345678a",
        "abc12345",
        "test1234",
    }
)


def _check_password(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters")
    if len(v) > 200:
        raise ValueError("Password must be 200 characters or fewer")
    if not re.search(r"[A-Za-z]", v) or not re.search(r"[0-9]", v):
        raise ValueError("Password must contain letters and numbers")
    if v.strip().lower() in _WEAK_PASSWORDS or len(set(v)) < 4:
        raise ValueError("Choose a less predictable password")
    return v


def _check_phone(v: str | None) -> str | None:
    if v is None or v == "":
        return None
    cleaned = re.sub(r"[\s-]", "", v)
    if not PHONE_RE.match(cleaned):
        raise ValueError("Enter a valid phone number")
    return cleaned


class RegisterGuest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = None
    password: str

    _pw = field_validator("password")(_check_password)
    _ph = field_validator("phone")(_check_phone)


class RegisterHotel(RegisterGuest):
    phone: str
    hotel_name: str = Field(min_length=2, max_length=150)
    city: str = Field(min_length=2, max_length=80)
    address_line: str = Field(default="", max_length=300)
    gstin: str | None = None
    registration_number: str | None = Field(default=None, max_length=60)

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, v: str | None) -> str | None:
        if not v:
            return None
        v = v.strip().upper()
        if not GSTIN_RE.match(v):
            raise ValueError("Enter a valid 15-character GSTIN")
        return v


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class EmailRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class TokenRequest(BaseModel):
    token: str


class ResetPasswordRequest(BaseModel):
    token: str
    password: str

    _pw = field_validator("password")(_check_password)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

    _pw = field_validator("new_password")(_check_password)


class HotelSummary(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    status: HotelStatus
    rejection_reason: str | None = None


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    status: UserStatus
    email_verified: bool
    auth_provider: str = "local"
    has_password: bool = True
    google_linked: bool = False
    avatar_url: str | None
    preferences: dict[str, Any]
    loyalty_points: int
    created_at: datetime


class MeOut(UserOut):
    hotel: HotelSummary | None = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: MeOut


class GoogleStatusOut(BaseModel):
    enabled: bool


class GoogleAuthorizeIn(BaseModel):
    intent: str = Field(default="login", pattern="^(login|link)$")
    next: str | None = Field(default=None, max_length=500)


class GoogleAuthorizeOut(BaseModel):
    authorization_url: str


class GoogleCallbackIn(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    state: str = Field(min_length=16, max_length=256)


class GoogleAuthOut(AuthResponse):
    next_path: str | None = None
    linked: bool = False


class GoogleLinkIn(BaseModel):
    link_token: str = Field(min_length=16, max_length=256)
    password: str = Field(min_length=1, max_length=200)


class UpdateMe(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = None
    avatar_url: str | None = Field(default=None, max_length=500)
    preferences: dict[str, Any] | None = None

    _ph = field_validator("phone")(_check_phone)
