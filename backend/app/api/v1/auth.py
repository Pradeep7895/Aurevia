from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Cookie, Depends, Request, Response
from redis.asyncio import Redis
from sqlalchemy import select

from app.core import ratelimit
from app.core.config import get_settings
from app.core.deps import CurrentUser, OptionalUser, SessionDep, client_ip
from app.core.errors import AppError
from app.core.redis import get_redis
from app.core.security import hash_password, hash_token, verify_password
from app.models import User
from app.models.enums import Role
from app.schemas.auth import (
    AuthResponse,
    ChangePasswordRequest,
    EmailRequest,
    GoogleAuthorizeIn,
    GoogleAuthorizeOut,
    GoogleAuthOut,
    GoogleCallbackIn,
    GoogleLinkIn,
    GoogleStatusOut,
    LoginRequest,
    MeOut,
    RegisterGuest,
    RegisterHotel,
    ResetPasswordRequest,
    TokenRequest,
    UpdateMe,
)
from app.schemas.common import Message
from app.services import auth as auth_service
from app.services import google_oauth
from app.services.audit import audit, audit_isolated
from app.services.super_admin import notify_suspicious_super_admin_attempt

router = APIRouter(tags=["auth"])
RedisDep = Annotated[Redis, Depends(get_redis)]

REFRESH_COOKIE = "hms_refresh"
OAUTH_STATE_COOKIE = "hms_oauth_state"
COOKIE_PATH = "/api/v1/auth"


def _cookie_security() -> tuple[bool, Literal["lax", "strict", "none"]]:
    settings = get_settings()
    samesite = settings.cookie_samesite
    secure = settings.is_production or samesite == "none"
    return secure, samesite


def _set_cookie(response: Response, key: str, value: str, max_age: int) -> None:
    secure, samesite = _cookie_security()
    response.set_cookie(
        key,
        value,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path=COOKIE_PATH,
    )


def _delete_cookie(response: Response, key: str) -> None:
    secure, samesite = _cookie_security()
    response.delete_cookie(
        key,
        path=COOKIE_PATH,
        httponly=True,
        secure=secure,
        samesite=samesite,
    )


def _set_refresh_cookie(response: Response, raw: str) -> None:
    _set_cookie(response, REFRESH_COOKIE, raw, get_settings().refresh_token_days * 86400)


def _auth_response(access: str, me: dict[str, Any]) -> AuthResponse:
    return AuthResponse(
        access_token=access,
        expires_in=get_settings().access_token_minutes * 60,
        user=MeOut.model_validate(me),
    )


def _google_auth_response(
    access: str, me: dict[str, Any], *, next_path: str | None = None, linked: bool = False
) -> GoogleAuthOut:
    return GoogleAuthOut(
        access_token=access,
        expires_in=get_settings().access_token_minutes * 60,
        user=MeOut.model_validate(me),
        next_path=next_path,
        linked=linked,
    )


@router.post("/auth/register/guest", response_model=Message, status_code=201)
async def register_guest(
    data: RegisterGuest, session: SessionDep, redis: RedisDep, request: Request
) -> Message:
    await ratelimit.enforce(
        redis, f"register:{client_ip(request)}", 10, 900, "Too many registrations. Try again later."
    )
    user = await auth_service.register_guest(session, data)
    audit(session, user.id, "user.register", "user", user.id, ip=client_ip(request))
    await session.commit()
    await auth_service.send_verification_email(user)
    return Message(message="Account created. Check your email to verify your address.")


@router.post("/auth/register/hotel", response_model=Message, status_code=201)
async def register_hotel(
    data: RegisterHotel, session: SessionDep, redis: RedisDep, request: Request
) -> Message:
    await ratelimit.enforce(
        redis, f"register:{client_ip(request)}", 10, 900, "Too many registrations. Try again later."
    )
    user, hotel = await auth_service.register_hotel(session, data)
    audit(session, user.id, "hotel.register", "hotel", hotel.id, ip=client_ip(request))
    await session.commit()
    await auth_service.send_verification_email(user)
    return Message(
        message="Partner account created. Verify your email, then complete your hotel profile."
    )


@router.post("/auth/login", response_model=AuthResponse)
async def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    redis: RedisDep,
) -> AuthResponse:
    ip = client_ip(request)
    sessionmaker = getattr(request.app.state, "sessionmaker", None)
    email_key = data.email.lower()
    ip_key = f"login:{ip}:{email_key}"
    acct_key = f"login_acct:{email_key}"
    if (
        await ratelimit.hit(redis, ip_key, 5, 900) > 5
        or await ratelimit.hit(redis, acct_key, 10, 900) > 10
    ):
        await audit_isolated(
            sessionmaker,
            None,
            "auth.login_rate_limited",
            "user",
            email_key[:64],
            after={"reason": "rate_limited"},
            ip=ip,
            outcome="denied",
        )
        raise AppError(
            "TOO_MANY_REQUESTS", "Too many sign-in attempts. Try again in 15 minutes.", 429
        )
    try:
        user = await auth_service.authenticate(session, data.email, data.password)
    except AppError as exc:
        action = (
            "auth.super_admin_login_denied"
            if exc.code in ("GOOGLE_AUTH_REQUIRED", "SUPER_ADMIN_EXCLUSIVE")
            else "auth.login_failed"
        )
        await audit_isolated(
            sessionmaker,
            None,
            action,
            "user",
            email_key[:64],
            after={"code": exc.code},
            ip=ip,
            outcome="denied",
        )
        if exc.code in ("GOOGLE_AUTH_REQUIRED", "SUPER_ADMIN_EXCLUSIVE"):
            await notify_suspicious_super_admin_attempt(
                sessionmaker,
                reason=f"Blocked password login ({exc.code})",
                ip=ip,
                attempted_email=email_key,
            )
        raise
    await ratelimit.reset(redis, ip_key)
    await ratelimit.reset(redis, acct_key)
    access, raw = await auth_service.issue_tokens(
        session,
        user,
        request.headers.get("user-agent"),
        auth_at=datetime.now(UTC),
        amr="local",
    )
    if user.role == Role.ADMIN or bool(getattr(user, "is_super_admin", False)):
        audit(session, user.id, "auth.super_admin_login_success", "user", user.id, ip=ip)
    me = await auth_service.load_me(session, user)
    await session.commit()
    _set_refresh_cookie(response, raw)
    return _auth_response(access, me)


@router.post("/auth/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    session: SessionDep,
    hms_refresh: Annotated[str | None, Cookie()] = None,
) -> AuthResponse:
    user, access, raw = await auth_service.rotate_refresh(
        session, hms_refresh, request.headers.get("user-agent")
    )
    me = await auth_service.load_me(session, user)
    await session.commit()
    _set_refresh_cookie(response, raw)
    return _auth_response(access, me)


@router.post("/auth/logout", response_model=Message)
async def logout(
    response: Response,
    session: SessionDep,
    hms_refresh: Annotated[str | None, Cookie()] = None,
) -> Message:
    await auth_service.revoke_refresh(session, hms_refresh)
    await session.commit()
    _delete_cookie(response, REFRESH_COOKIE)
    return Message(message="Signed out.")


@router.post("/auth/verify-email", response_model=Message)
async def verify_email(data: TokenRequest, session: SessionDep) -> Message:
    await auth_service.verify_email(session, data.token)
    await session.commit()
    return Message(message="Email verified. You can sign in now.")


@router.post("/auth/resend-verification", response_model=Message)
async def resend_verification(
    data: EmailRequest, request: Request, session: SessionDep, redis: RedisDep
) -> Message:
    await ratelimit.enforce(
        redis,
        f"verify_ip:{client_ip(request)}",
        10,
        900,
        "Please wait before requesting again.",
    )
    await ratelimit.enforce(
        redis, f"verify:{data.email.lower()}", 3, 900, "Please wait before requesting again."
    )
    user = await session.scalar(select(User).where(User.email == data.email.lower()))
    if user and not user.email_verified:
        await auth_service.send_verification_email(user)
    return Message(message="If that account needs verification, a new link is on its way.")


@router.post("/auth/forgot-password", response_model=Message)
async def forgot_password(
    data: EmailRequest, request: Request, session: SessionDep, redis: RedisDep
) -> Message:
    await ratelimit.enforce(
        redis,
        f"forgot_ip:{client_ip(request)}",
        10,
        900,
        "Please wait before requesting again.",
    )
    await ratelimit.enforce(
        redis, f"forgot:{data.email.lower()}", 3, 900, "Please wait before requesting again."
    )
    await auth_service.send_password_reset(session, data.email)
    return Message(message="If an account exists for that email, a reset link has been sent.")


@router.post("/auth/reset-password", response_model=Message)
async def reset_password(data: ResetPasswordRequest, session: SessionDep) -> Message:
    user = await auth_service.reset_password(session, data.token, data.password)
    audit(session, user.id, "user.reset_password", "user", user.id)
    await session.commit()
    return Message(message="Password updated. Please sign in with your new password.")


@router.get("/me", response_model=MeOut)
async def get_me(user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    return await auth_service.load_me(session, user)


@router.patch("/me", response_model=MeOut)
async def update_me(data: UpdateMe, user: CurrentUser, session: SessionDep) -> dict[str, Any]:
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "preferences" and value is not None:
            user.preferences = {**(user.preferences or {}), **value}
        else:
            setattr(user, field, value)
    await session.commit()
    return await auth_service.load_me(session, user)


@router.post("/me/change-password", response_model=Message)
async def change_password(
    data: ChangePasswordRequest, user: CurrentUser, session: SessionDep
) -> Message:
    if not verify_password(data.current_password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Your current password is incorrect.", 400)
    user.password_hash = hash_password(data.new_password)
    await auth_service.revoke_all_refresh_tokens(session, user.id)
    audit(session, user.id, "user.change_password", "user", user.id)
    await session.commit()
    return Message(message="Password changed.")


@router.get("/auth/google/status", response_model=GoogleStatusOut)
async def google_status() -> GoogleStatusOut:
    return GoogleStatusOut(enabled=get_settings().google_enabled)


@router.post("/auth/google/authorize", response_model=GoogleAuthorizeOut)
async def google_authorize(
    data: GoogleAuthorizeIn,
    request: Request,
    response: Response,
    redis: RedisDep,
    user: OptionalUser,
) -> GoogleAuthorizeOut:
    await ratelimit.enforce(
        redis,
        f"google_start:{client_ip(request)}",
        20,
        300,
        "Too many Google sign-in attempts. Wait a moment.",
    )
    if data.intent == "link" and user is None:
        raise AppError("UNAUTHORIZED", "Please sign in first to link your Google account.", 401)
    url, state = await google_oauth.start_authorization(
        redis,
        intent=data.intent,
        link_user_id=user.id if data.intent == "link" and user is not None else None,
        next_path=data.next,
    )
    _set_cookie(
        response,
        OAUTH_STATE_COOKIE,
        hash_token(state),
        google_oauth.OAUTH_TTL_SECONDS,
    )
    return GoogleAuthorizeOut(authorization_url=url)


@router.post("/auth/google/callback", response_model=GoogleAuthOut)
async def google_callback(
    data: GoogleCallbackIn,
    request: Request,
    response: Response,
    session: SessionDep,
    redis: RedisDep,
    user: OptionalUser,
    hms_oauth_state: Annotated[str | None, Cookie()] = None,
    hms_refresh: Annotated[str | None, Cookie()] = None,
) -> GoogleAuthOut:
    ip = client_ip(request)
    sessionmaker = getattr(request.app.state, "sessionmaker", None)
    await ratelimit.enforce(
        redis,
        f"google_cb:{ip}",
        20,
        300,
        "Too many Google sign-in attempts. Wait a moment.",
    )
    try:
        identity, saved_state = await google_oauth.consume_callback(
            redis,
            code=data.code,
            state=data.state,
            cookie_state_hash=hms_oauth_state,
        )
    except AppError as exc:
        await audit_isolated(
            sessionmaker,
            None,
            "auth.google_failed",
            "user",
            None,
            after={"code": exc.code},
            ip=ip,
            outcome="denied",
        )
        raise
    auth_user, newly_linked = await google_oauth.resolve_google_user(
        session,
        redis,
        identity,
        saved_state,
        bearer_user=user,
        raw_refresh=hms_refresh,
        ip=ip,
        sessionmaker=sessionmaker,
    )
    access, raw = await auth_service.issue_tokens(
        session,
        auth_user,
        request.headers.get("user-agent"),
        auth_at=datetime.now(UTC),
        amr="google",
    )
    me = await auth_service.load_me(session, auth_user)
    await session.commit()
    _delete_cookie(response, OAUTH_STATE_COOKIE)
    _set_refresh_cookie(response, raw)
    return _google_auth_response(
        access, me, next_path=saved_state.get("next"), linked=newly_linked
    )


@router.post("/auth/google/link", response_model=GoogleAuthOut)
async def google_link(
    data: GoogleLinkIn,
    request: Request,
    response: Response,
    session: SessionDep,
    redis: RedisDep,
) -> GoogleAuthOut:
    ip = client_ip(request)
    sessionmaker = getattr(request.app.state, "sessionmaker", None)
    await ratelimit.enforce(
        redis,
        f"google_link_ip:{ip}",
        10,
        900,
        "Too many linking attempts. Try again later.",
    )
    await ratelimit.enforce(
        redis,
        f"google_link:{hash_token(data.link_token)}",
        5,
        300,
        "Too many password attempts for this linking request.",
    )
    auth_user, next_path = await google_oauth.complete_pending_link(
        session,
        redis,
        link_token=data.link_token,
        password=data.password,
        ip=ip,
        sessionmaker=sessionmaker,
    )
    access, raw = await auth_service.issue_tokens(
        session,
        auth_user,
        request.headers.get("user-agent"),
        auth_at=datetime.now(UTC),
        amr="google",
    )
    me = await auth_service.load_me(session, auth_user)
    await session.commit()
    _delete_cookie(response, OAUTH_STATE_COOKIE)
    _set_refresh_cookie(response, raw)
    return _google_auth_response(access, me, next_path=next_path, linked=True)
