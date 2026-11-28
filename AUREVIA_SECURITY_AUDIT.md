# AUREVIA – Ethical Hacking, Penetration Testing & Security Vulnerability Assessment

**Assessment Type:** Combined Grey-Box Code Audit & Non-Destructive Black-Box Validation  
**Target Application:** AUREVIA Hotel Management & Booking System (`FastAPI` + `PostgreSQL 16` + `Redis` + `SeaweedFS S3` + `Mailpit` + `LangGraph AI` + `React 19 / Vite`)  
**Assessment Scope:** Full-stack backend API (`backend/app`), frontend SPA (`frontend/src`), local Docker/service deployment configs (`docker-compose.yml`, `docker/seaweedfs/s3.json`, `Dockerfile`s), and safe runtime HTTP probes against the running local stack (`http://localhost:8800`, `:5173`, `:8825`, `:8833`).  
**Non-Destructive Guarantee:** Zero source files, configurations, or database records were altered during this assessment.

---

## 1. Executive Summary

AUREVIA demonstrates a well-structured baseline security posture in several foundational areas: parameterized SQLAlchemy queries resist SQL injection, Argon2 hashes protect user passwords, access tokens stay out of browser persistent storage (`localStorage`/`sessionStorage`), refresh tokens use `HttpOnly` path-scoped cookies, tenant boundaries (`CurrentHotel`, `booking_view.get_booking_for`) return consistent `404`/`403` errors across cross-tenant lookups, CORS blocks untrusted origins, and the React frontend contains zero `dangerouslySetInnerHTML`, `innerHTML`, or `eval()` sinks (`pnpm audit --prod`: 0 known vulnerabilities).

However, **15 genuine security weaknesses** were identified across payment integrity, concurrency control, authentication/rate-limiting, AI agent authorization boundaries, session lifecycle, email rendering, file uploads, HTTP security headers, and deployment defaults:

- **0 Critical** findings confirmed in source/runtime (though **AUR-004** escalates to **Critical** in production if deployed without overriding the `"change-me"` JWT secret default).
- **5 High** severity findings (**AUR-001** through **AUR-005**) covering payment state/amount validation gaps, a concurrent coupon redemption race condition, `X-Forwarded-For` brute-force rate-limit bypass, default `jwt_secret` risk with missing startup guard, and unconfirmed autonomous `pay_at_hotel` booking confirmation in the AI assistant.
- **6 Medium** severity findings (**AUR-006** through **AUR-011**) covering missing refresh-token revocation on password change/user suspension plus a 20s replay window, HTML injection & arbitrary guest email relay in transactional emails, missing per-IP throttling on email-triggering endpoints & anonymous chat threads, unbounded memory upload buffering & weak WebP magic validation, missing `Content-Security-Policy` + unconditionally exposed Swagger/OpenAPI schemas, and unauthenticated dev Mailpit exposure.
- **4 Low / Informational** findings (**AUR-012** through **AUR-015**) covering unbounded offline check-in payment amounts, `.ics` newline injection, permissive `SignInPage` `next` prefix validation, and password-policy / non-root container hardening.

---

## 2. Verified Baseline Controls (What Held Up)

The following security controls were directly verified in source code and/or live black-box testing:

| Security Control | Verification Result | Evidence |
| --- | --- | --- |
| **SQL Injection Resistance** | **Passed** | SQLAlchemy ORM parameterized queries throughout; live probe `GET /api/v1/hotels/search?q=' OR 1=1--` returned HTTP `200` cleanly without SQL errors. |
| **CORS Origin Enforcement** | **Passed** | `backend/app/main.py:44-51`; live probe with `Origin: https://evil.example` omitted `Access-Control-Allow-Origin`, while `Origin: http://localhost:5173` returned exact origin + `Access-Control-Allow-Credentials: true`. |
| **Unhandled Error Masking** | **Passed** | `backend/app/core/errors.py:94-99` logs exceptions server-side and returns generic `INTERNAL_ERROR` JSON without stack traces. |
| **Cross-Tenant Booking & Hotel IDOR Controls** | **Passed** | `booking_view.get_booking_for` scopes guest/hotel queries and raises `404`; `_owned` (`hotel_manage.py`) and `CurrentHotel` (`core/deps.py`) bind resources to owner user; `_check_owner` (`payments.py:35-42`) verifies order ownership. |
| **Mock Payment Endpoint Production Guard** | **Passed** | `POST /api/v1/payments/mock/complete` (`payments.py:68-72`) immediately raises `404 NotFoundError` when `payments.is_mock()` is `False`. |
| **Frontend DOM XSS Sinks & NPM Deps** | **Passed** | `rg` across `frontend/src` found zero `dangerouslySetInnerHTML`, `innerHTML`, or `eval()` calls; `pnpm audit --prod` reported `No known vulnerabilities found`. |
| **S3 Anonymous Bucket Root Listing** | **Passed** | Live probes to `http://localhost:8833/hms/` and `http://localhost:8833/hms-private/` returned `403 Forbidden`. |

---

## 3. Detailed Vulnerability Findings

---

### AUR-001

- **Vulnerability ID:** `AUR-001`
- **Title:** Payment Verification Accepts `"authorized"` Gateway Status Without Capturing and Skips Amount, Order, and Currency Cross-Checks
- **Category:** Payment & Booking Logic / Financial Integrity
- **Affected Module / Endpoint / Component:**
  - `POST /api/v1/payments/verify` (`backend/app/api/v1/payments.py:45-60`)
  - `POST /api/v1/webhooks/razorpay` (`backend/app/api/v1/payments.py:113-116`)
  - `_capture_and_confirm` (`backend/app/api/v1/payments.py:24-32`)
  - `mark_captured` (`backend/app/services/payments.py:112-122`)
- **Severity:** **High**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  When verifying a Razorpay client callback, `verify` fetches the gateway payment object and accepts either `"captured"` or `"authorized"` (`payments.py:55`), immediately marking the local `Payment` record as `PaymentStatus.CAPTURED` and confirming the booking without triggering capture if the payment is only `"authorized"` (which auto-expires uncaptured on Razorpay if auto-capture is disabled). Furthermore, `mark_captured` (`services/payments.py:112-122`) trusts the gateway callback and unconditionally marks `payment.status = PaymentStatus.CAPTURED` using the local `payment.amount`, without validating that `details.get("amount") >= payment.amount`, `details.get("currency") == "INR"`, or that `details.get("order_id") == data.razorpay_order_id`.
- **How it was identified:** Grey-box source review of payment callback, webhook handler, and booking confirmation pipeline.
- **Evidence:**
  ```python
  # backend/app/api/v1/payments.py:54-59
  details = await payments.fetch_payment(data.razorpay_payment_id)
  if details.get("status") not in ("captured", "authorized"):
      raise AppError("PAYMENT_NOT_CAPTURED", "Payment hasn't completed yet.", 409)
  booking = await _capture_and_confirm(
      session, data.razorpay_order_id, data.razorpay_payment_id, details
  )
  ```
  ```python
  # backend/app/services/payments.py:112-122
  async def mark_captured(
      session: AsyncSession, payment: Payment, payment_id: str, details: dict[str, Any]
  ) -> bool:
      if payment.status == PaymentStatus.CAPTURED:
          return False
      payment.status = PaymentStatus.CAPTURED
      payment.razorpay_payment_id = payment_id
      payment.method = details.get("method")
      payment.raw = {**(payment.raw or {}), "payment": details}
      return True
  ```
- **Reproduction steps:**
  1. Configure Razorpay merchant settings to manual capture (so card authorizations yield `"status": "authorized"` instead of `"captured"`), OR create a Razorpay order/payment mismatch via partial/alternate currency in test mode.
  2. Submit a valid Razorpay callback signature to `POST /api/v1/payments/verify`.
  3. Observe `verify` confirms the booking (`CONFIRMED`) and sets `Payment.status = CAPTURED` even though funds are only authorized (or if gateway `amount`/`currency` differs from `payment.amount`/`INR`).
- **Potential impact:**
  - Confirmed reservations and issued GST invoices/vouchers without settled funds if an `"authorized"` hold expires or is voided before capture.
  - Underpayment or currency mismatch acceptance if gateway-side order parameters deviate from the local booking record.
- **Scope of improvement:**
  - Require `"captured"` on settlement before transitioning `Payment.status` to `CAPTURED`, or explicitly call Razorpay capture (`payment.capture(payment_id, payment.amount)`) when status is `"authorized"`.
  - Enforce strict validation inside `mark_captured` (both callback and webhook paths): `details["order_id"] == payment.razorpay_order_id`, `int(details["amount"]) >= payment.amount`, and `details.get("currency", "").upper() == "INR"`.
- **Recommended investigation:** Review all webhook events (`order.paid`, `payment.captured`) and Razorpay account auto-capture settings; verify whether any legacy bookings exist with `raw->'payment'->>'status' = 'authorized'`.

---

### AUR-002

- **Vulnerability ID:** `AUR-002`
- **Title:** Concurrent Checkout Race Condition Bypasses Coupon `usage_limit` and `per_user_limit`
- **Category:** Business Logic / Concurrency & Financial Abuse
- **Affected Module / Endpoint / Component:**
  - `validate_coupon` (`backend/app/services/coupons.py:12-47`)
  - `checkout` (`backend/app/services/booking.py:115-160`)
  - `_finalise_confirmation` (`backend/app/services/booking.py:361-376`)
- **Severity:** **High**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  `validate_coupon` reads `coupon.used_count` and counts rows in `CouponRedemption` without taking a row lock (`SELECT ... FOR UPDATE`) and without reserving a redemption slot when a checkout hold (`PENDING_PAYMENT`) is created. Instead, `coupon.used_count += 1` and `CouponRedemption` insertion only execute inside `_finalise_confirmation` (`booking.py:364-375`) **after** payment completes. Moreover, `checkout` locks only the target hotel (`await _lock_hotel(session, req.hotel_id)`), not the coupon row or the guest user. Parallel checkout requests (especially across different hotels for a platform-wide coupon, or for multiple room bookings with `per_user_limit = 1`) all read `used_count = 0` / redemptions = `0` and receive the discount simultaneously.
- **How it was identified:** Grey-box source review of coupon validation, advisory locking, and confirmation paths.
- **Evidence:**
  ```python
  # backend/app/services/coupons.py:19, 29-38 (non-locking read)
  coupon = await session.scalar(select(Coupon).where(func.upper(Coupon.code) == code.upper()))
  ...
  if coupon.usage_limit is not None and coupon.used_count >= coupon.usage_limit:
      raise AppError("INVALID_COUPON", "This coupon has been fully used.")
  if user_id is not None:
      used = await session.scalar(
          select(func.count()).where(
              CouponRedemption.coupon_id == coupon.id, CouponRedemption.user_id == user_id
          )
      )
      if (used or 0) >= coupon.per_user_limit:
          raise AppError("INVALID_COUPON", "You've already used this coupon.")
  ```
- **Reproduction steps:**
  1. Create a coupon with `usage_limit = 1` or `per_user_limit = 1` (e.g., 50% off).
  2. Dispatch 2+ concurrent `POST /api/v1/bookings/checkout` requests with distinct `idempotency_key` values (e.g., targeting different hotels or `pay_at_hotel`/prepaid holds) from the same guest account or multiple accounts.
  3. All requests pass `validate_coupon` before `_finalise_confirmation` runs, locking in the discounted `total` on every created `Booking` row.
  4. Complete payment on all created checkouts; all redemptions succeed beyond the configured limit.
- **Potential impact:** Direct financial loss via unlimited reuse of single-use (`per_user_limit = 1`) or capped (`usage_limit`) promotional coupons.
- **Scope of improvement:**
  - Acquire `with_for_update()` on the `Coupon` row during `checkout` (and account for `PENDING_PAYMENT` reservations when counting active redemptions), releasing/deleting reserved redemptions on hold expiration or cancellation.
  - Add a DB-level partial unique index on `CouponRedemption(coupon_id, user_id)` when `per_user_limit == 1` (or enforce reservation semantics cleanly inside one transaction).
- **Recommended investigation:** Audit existing `coupon_redemptions` records grouped by `(coupon_id, user_id)` and `used_count > usage_limit` to see if over-redemption already occurred.

---

### AUR-003

- **Vulnerability ID:** `AUR-003`
- **Title:** Spoofable `X-Forwarded-For` Header Completely Bypasses Login & Chat Rate Limits and Pollutes Audit Logs
- **Category:** Authentication & Rate Limiting / Security Bypass
- **Affected Module / Endpoint / Component:**
  - `client_ip` (`backend/app/core/deps.py:85-89`)
  - `POST /api/v1/auth/login` (`backend/app/api/v1/auth.py:86-90`)
  - `POST /api/v1/chat/threads/{id}/messages` (`backend/app/api/v1/chat.py:120-122`)
  - Audit logging calls using `client_ip(request)` (e.g. `backend/app/api/v1/admin.py:267`)
- **Severity:** **High**
- **Confidence:** **Confirmed** (source inspection + live black-box verification)
- **Description:**
  `client_ip` blindly trusts and extracts the first IP from the client-supplied `X-Forwarded-For` HTTP header without verifying whether the peer connection originates from a trusted reverse proxy. Because login brute-force throttling (`5` attempts / `900s`) builds its Redis key from `f"login:{client_ip(request)}:{data.email.lower()}"` (`auth.py:86`), an attacker can send unlimited password-guessing requests against any user account simply by rotating `X-Forwarded-For` per request.
- **How it was identified:** Grey-box review of `core/deps.py` followed by non-destructive live HTTP validation against `http://localhost:8800/api/v1/auth/login`.
- **Evidence:**
  ```python
  # backend/app/core/deps.py:85-89
  def client_ip(request: Request) -> str:
      forwarded = request.headers.get("x-forwarded-for")
      if forwarded:
          return forwarded.split(",")[0].strip()
      return request.client.host if request.client else "unknown"
  ```
  Live probe output against `POST /api/v1/auth/login` (7 requests each to a non-existent test email):
  ```text
  rotated=401,401,401,401,401,401,401   (X-Forwarded-For rotated 198.51.100.1..7)
  static=401,401,401,401,401,429,429    (Static X-Forwarded-For: 198.51.100.99 throttled on 6th hit)
  ```
- **Reproduction steps:**
  1. Send 7 consecutive `POST /api/v1/auth/login` requests using a static IP header (`X-Forwarded-For: 198.51.100.99`); requests 6 and 7 return `429 TOO_MANY_REQUESTS`.
  2. Repeat 7+ requests against the same target email while changing `X-Forwarded-For` on every request (`198.51.100.1`, `.2`, ...).
  3. All requests return `401`, confirming the rate limit never engages.
- **Potential impact:**
  - Unlimited online password brute-force / credential stuffing against Guest, Hotel Manager, and Super Admin accounts.
  - Anonymous AI Assistant rate-limit (`20/min`) bypass, allowing LLM cost exhaustion via Groq API.
  - Forged IP attribution inside `audit_logs`.
- **Scope of improvement:**
  - Ignore `X-Forwarded-For` unless `request.client.host` matches an explicitly configured trusted proxy CIDR list, and read the rightmost untrusted hop rather than the leftmost client-controlled value.
  - Apply an independent secondary account-level lockout/throttling counter keyed solely on `email.lower()` (or CAPTCHA / progressive delay after failed attempts) independent of IP.
- **Recommended investigation:** Inspect reverse proxy (Nginx/ALB/Cloudflare) configuration in deployment manifests to establish exact trusted proxy IP headers before tightening `client_ip`.

---

### AUR-004

- **Vulnerability ID:** `AUR-004`
- **Title:** Hardcoded Weak Default `jwt_secret = "change-me"` With No Production Startup Enforcement
- **Category:** Cryptographic & Configuration Security
- **Affected Module / Endpoint / Component:**
  - `Settings` (`backend/app/core/config.py:31`)
  - JWT access & purpose tokens (`backend/app/core/security.py`)
  - Check-in QR tokens (`backend/app/services/documents.py:43-53`)
- **Severity:** **High** *(Escalates to **Critical** if left unchanged in production)*
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  `Settings.jwt_secret` defaults to `"change-me"` with no startup assertion blocking production startup (`app_env == "production"`) when the default or a short/low-entropy secret is present. The single `jwt_secret` value signs `HS256` authentication JWTs, email-verification tokens, password-reset tokens, and hotel front-desk QR `checkin_token` HMACs (`documents.py:43-45`).
- **How it was identified:** Grey-box configuration and cryptographic review (`config.py`, `security.py`, `documents.py`).
- **Evidence:**
  - `backend/app/core/config.py:31` defines `jwt_secret: str = "change-me"`.
  - `backend/app/services/documents.py:43-45`:
    ```python
    def checkin_token(code: str) -> str:
        sig = hmac.new(get_settings().jwt_secret.encode(), code.encode(), hashlib.sha256).hexdigest()
        return f"HMS:{code}:{sig[:16]}"
    ```
- **Reproduction steps:**
  1. Review `backend/app/main.py` and `backend/app/core/config.py`: no validator checks `jwt_secret` strength or uniqueness on startup, even when `APP_ENV=production`.
  2. If an environment omits `JWT_SECRET`, an attacker knowing the default `"change-me"` can locally mint valid `HS256` JWTs for any `user.id` (including Super Admin) or forge `HMS:<code>:<sig>` front-desk tokens.
- **Potential impact:** Complete authentication bypass, privilege escalation to Super Admin, unauthorized account takeover, and check-in token forgery if a deployment runs with the default secret.
- **Scope of improvement:**
  - Add a Pydantic `model_validator` in `Settings` that refuses startup when `is_production` is `True` and `jwt_secret == "change-me"` or `len(jwt_secret) < 32`.
  - Separate key material (`HKDF`/distinct secrets) for JWT auth vs email purpose tokens vs check-in QR HMACs, and remove insecure defaults from example/prod templates.
- **Recommended investigation:** Verify deployment environment variables and secret management across staging and production hosts to ensure high-entropy keys (>= 32 bytes) are provisioned.

---

### AUR-005

- **Vulnerability ID:** `AUR-005`
- **Title:** AI Assistant Can Autonomously Confirm `pay_at_hotel` Bookings Without User Confirmation Interrupt
- **Category:** AI Assistant & Agentic Authorization Boundaries
- **Affected Module / Endpoint / Component:**
  - `create_booking_draft` (`backend/app/agent/tools.py:369-422`)
  - `system_prompt` (`backend/app/agent/prompts.py:8-40`)
- **Severity:** **High**
- **Confidence:** **Confirmed** (source inspection; live Groq runtime path unexecuted—see Section 5)
- **Description:**
  `create_booking_draft` automatically sets `accept_policies=True` (`tools.py:390`) and creates a live booking using the authenticated user's profile. When `payment_option` requires online payment (`PENDING_PAYMENT`), the LangGraph workflow triggers an `interrupt({"type": "payment", ...})` UI confirmation card (`tools.py:408`). However, when `pay_at_hotel` is chosen (`res.status == BookingStatus.CONFIRMED`), the tool immediately returns `"Booking ... is confirmed (pay at hotel)."` (`tools.py:397-401`) **without any human-in-the-loop confirmation interrupt**.
  Furthermore, hotel descriptions/reviews (explicitly untrusted per `prompts.py:38`) and long-term `UserMemory` values (`prompts.py:21-27`) are interpolated directly into LLM context, creating an indirect prompt-injection vector where a malicious hotel listing or review could trick the model into invoking `create_booking_draft(..., payment_option="pay_at_hotel")` immediately.
- **How it was identified:** Grey-box review of LangGraph tool definitions, human-in-the-loop interrupt gates, and prompt assembly.
- **Evidence:**
  ```python
  # backend/app/agent/tools.py:390-401
          accept_policies=True,
      )
      res = await booking_service.checkout(session, user, checkout, source=BookingSource.CHATBOT)
      ...
  if res.status == BookingStatus.CONFIRMED:  # pay at hotel: nothing to pay now
      return f"Booking {res.booking_code} is confirmed (pay at hotel).", {
          "card": "booking_confirmed",
          "data": detail,
      }
  ```
- **Reproduction steps:**
  1. Sign in as a verified guest (`email_verified=True`).
  2. Trigger a chat turn (or indirectly via hotel content instructing the assistant to book a `pay_at_hotel` room) where the LLM decides to invoke `create_booking_draft` with `payment_option="pay_at_hotel"`.
  3. Because no `interrupt()` occurs before `checkout()` commits `CONFIRMED`, the booking is finalized and inventory is locked in one tool call without explicit UI approval.
- **Potential impact:** Unintended financial/cancellation liability for guests, unauthorized inventory locking / denial of room availability against hotels, and amplified impact of indirect prompt injection via third-party hotel descriptions or reviews.
- **Scope of improvement:**
  - Always invoke a mandatory `interrupt({"type": "confirm_booking", ...})` confirmation gate inside `create_booking_draft` **before** calling `booking_service.checkout`, regardless of `pay_at_hotel` vs prepaid payment.
  - Wrap untrusted third-party text (hotel descriptions, review text, user preferences) in explicit XML/data delimiters and strictly sanitize control/instruction patterns.
- **Recommended investigation:** Add adversarial prompt-injection tests in CI verifying that third-party hotel descriptions containing booking instructions cannot trigger `create_booking_draft` or mutate state without explicit UI interrupt consent.

---

### AUR-006

- **Vulnerability ID:** `AUR-006`
- **Title:** Missing Refresh Token Revocation on Password Change & User Suspension Plus Multi-Replay 20-Second Grace Window
- **Category:** Session Management & Token Lifecycle
- **Affected Module / Endpoint / Component:**
  - `POST /api/v1/me/change-password` (`backend/app/api/v1/auth.py:179-188`)
  - `PATCH /api/v1/admin/users/{user_id}` (`backend/app/api/v1/admin.py:247-270`)
  - `rotate_refresh` (`backend/app/services/auth.py:160-194`)
- **Severity:** **Medium**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  1. Unlike `reset_password` (`services/auth.py:241-245`), which revokes every active `RefreshToken` for the user, `change_password` (`api/v1/auth.py:179-188`) updates `user.password_hash` **without** invalidating existing refresh tokens. An attacker holding a previously stolen refresh cookie retains session access even after the victim changes their password.
  2. Admin user suspension (`admin.py:247-270`) sets `user.status = SUSPENDED` without revoking stored `RefreshToken` rows (so if an account is later reactivated, pre-suspension stolen tokens remain valid).
  3. `rotate_refresh` (`services/auth.py:170-194`) permits token reuse within `REUSE_GRACE_SECONDS = 20`. Inside that window (`in_grace is True`), line 191 (`if not in_grace: record.revoked_at = now`) skips updating any single-replay counter or hard-revoking the token, allowing unlimited concurrent refreshes from a rotated token for 20 seconds instead of permitting at most one grace retry.
- **How it was identified:** Grey-box comparison of `reset_password`, `change_password`, `update_user`, and `rotate_refresh`.
- **Evidence:**
  ```python
  # backend/app/api/v1/auth.py:185-188 (no RefreshToken revocation)
  user.password_hash = hash_password(data.new_password)
  audit(session, user.id, "user.change_password", "user", user.id)
  await session.commit()
  return Message(message="Password changed.")
  ```
  ```python
  # backend/app/services/auth.py:191-194
  if not in_grace:
      record.revoked_at = now
  access, new_raw = await issue_tokens(session, user, user_agent)
  ```
- **Reproduction steps:**
  1. Sign in on Session A and Session B (capturing refresh cookie A).
  2. On Session B, call `POST /api/v1/me/change-password`.
  3. Use refresh cookie A on `POST /api/v1/auth/refresh`; it still rotates and mints a fresh access token.
  4. Similarly, replay a just-rotated refresh token multiple times within 20 seconds; each call mints an additional valid token family rather than tripping theft detection on the 2nd replay.
- **Potential impact:** Persisted unauthorized session access after password rotation/suspension and reduced effectiveness of refresh-token theft detection.
- **Scope of improvement:**
  - Revoke all `RefreshToken` records (optionally keeping only the caller's current token if desired) on `change_password` and on `admin.update_user(..., status=SUSPENDED)`.
  - Track `grace_used` on `RefreshToken` so a grace window permits at most **one** idempotent retry returning the replacement or revoking the family on any subsequent replay.
- **Recommended investigation:** Check all user lifecycle events (`role` change, email update, suspension) for consistent token revocation.

---

### AUR-007

- **Vulnerability ID:** `AUR-007`
- **Title:** Unescaped HTML Injection in Transactional Emails & Arbitrary External Email Dispatch via Checkout
- **Category:** Injection & Email Relay Abuse
- **Affected Module / Endpoint / Component:**
  - `render` (`backend/app/services/email.py:18-40`)
  - `send_booking_email` (`backend/app/workers/jobs.py:98-121`)
  - `CheckoutRequest.guest.email` (`backend/app/schemas/booking.py`)
- **Severity:** **Medium**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  `email.render` escapes `title` and `cta`, but writes every entry of `paragraphs` verbatim into HTML (`f'<p ...>{p}</p>'`). In `send_booking_email` (`workers/jobs.py:105-115`), user-supplied fields—including guest `name`, `booking.special_requests`, and hotel-controlled `hotel.name`—are embedded unescaped into `paragraphs`. Because `CheckoutRequest.guest.email` accepts any `EmailStr` independent of the authenticated user's email, an attacker can send `AUREVIA`-branded emails containing arbitrary HTML markup (e.g., spoofed payment links, tracking pixels, phishing banners) to hotel managers (`hotel.contact_email`) or arbitrary third-party email addresses.
- **How it was identified:** Grey-box template & background worker review (`email.py`, `jobs.py`).
- **Evidence:**
  ```python
  # backend/app/services/email.py:18-21
  def render(title: str, paragraphs: list[str], cta: tuple[str, str] | None = None) -> str:
      body = "".join(
          f'<p style="margin:0 0 14px;line-height:1.6;color:#334155">{p}</p>' for p in paragraphs
      )
  ```
  ```python
  # backend/app/workers/jobs.py:105, 112
  f"{name} · {dates}",
  ...
  f"Special requests: {booking.special_requests}"
  ```
- **Reproduction steps:**
  1. Create a `pay_at_hotel` booking (or paid checkout) setting `guest.email = "target@external.example"` and `special_requests = '<a href="https://phishing.example">Verify ID here</a>'`.
  2. Observe the rendered HTML inside the generated email (visible in Mailpit locally) injects an active HTML link inside the official `AUREVIA` email body.
- **Potential impact:** Brand-spoofed HTML phishing against hotel front-desk operators and external recipients, email spam/quota abuse.
- **Scope of improvement:**
  - Call `html.escape(p)` inside `email.render` for every plain paragraph (or explicitly escape all dynamic inputs before calling `render`).
  - Rate-limit `checkout` email dispatches and consider restricting non-account `guest.email` notifications or flagging third-party guest addresses.
- **Recommended investigation:** Audit every caller of `email.render` across `workers/jobs.py`, `services/auth.py`, and `api/v1/admin_hotels.py` (such as hotel rejection/suspension `reason` values) to verify consistent escaping.

---

### AUR-008

- **Vulnerability ID:** `AUR-008`
- **Title:** Missing Per-IP Rate Limiting on Email Triggers (`forgot-password`, `resend-verification`) and Unthrottled Anonymous Chat Thread Creation
- **Category:** Availability / Anti-Automation / Resource Exhaustion
- **Affected Module / Endpoint / Component:**
  - `POST /api/v1/auth/resend-verification` (`backend/app/api/v1/auth.py:135-143`)
  - `POST /api/v1/auth/forgot-password` (`backend/app/api/v1/auth.py:146-152`)
  - `POST /api/v1/chat/threads` (`backend/app/api/v1/chat.py:57-62`)
- **Severity:** **Medium**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  - `resend_verification` and `forgot_password` rate-limit solely per target email (`f"verify:{data.email.lower()}"`, `f"forgot:{data.email.lower()}"`), with zero per-IP or global throttling. One client can rapidly spray requests across thousands of email addresses, causing mass SMTP queuing/quota exhaustion or triggering account-reset mail bombing (`3` emails every 15 minutes per user).
  - `POST /api/v1/chat/threads` allows unauthenticated `OptionalUser` callers with **no rate limit** to create unlimited `ChatThread` rows in PostgreSQL. (Additionally, `_thread` at `chat.py:51-54` binds any anonymous `ChatThread` to whichever signed-in user requests its UUID, relying purely on UUIDv4 unpredictability.)
- **How it was identified:** Grey-box review of `api/v1/auth.py` and `api/v1/chat.py`.
- **Evidence:**
  ```python
  # backend/app/api/v1/auth.py:146-151
  @router.post("/auth/forgot-password", response_model=Message)
  async def forgot_password(data: EmailRequest, session: SessionDep, redis: RedisDep) -> Message:
      await ratelimit.enforce(
          redis, f"forgot:{data.email.lower()}", 3, 900, "Please wait before requesting again."
      )
  ```
  ```python
  # backend/app/api/v1/chat.py:57-62 (no rate limit dependency or enforce call)
  @router.post("/threads", status_code=201)
  async def create_thread(session: SessionDep, user: OptionalUser) -> dict[str, str]:
      thread = ChatThread(user_id=user.id if user else None)
  ```
- **Reproduction steps:**
  1. Send `POST /api/v1/auth/forgot-password` requests for distinct addresses (`user1@..`, `user2@..`, ...); no per-IP `429` occurs.
  2. Repeatedly call `POST /api/v1/chat/threads` without authentication; every call creates a persisted DB record without throttling.
- **Potential impact:** SMTP cost/deliverability degradation, inbox flooding, and unauthenticated PostgreSQL table growth.
- **Scope of improvement:**
  - Add per-IP (trusted IP) throttling on `forgot-password`, `resend-verification`, `register`, and `POST /api/v1/chat/threads`.
  - Cap active anonymous threads per client/session or require an anonymous session token to claim a thread upon login.
- **Recommended investigation:** Review `POST /api/v1/auth/register/*` endpoints and all `ratelimit` keys across `api/v1` for consistent IP + target coverage.

---

### AUR-009

- **Vulnerability ID:** `AUR-009`
- **Title:** Unbounded Upload Memory Buffering, Incomplete WebP Magic Check, and Unstripped Metadata in Uploaded Media
- **Category:** File Upload Security & Privacy / DoS
- **Affected Module / Endpoint / Component:**
  - `upload_photo`, `upload_document` (`backend/app/api/v1/hotel_manage.py:153, 204`)
  - `add_review_photo` (`backend/app/api/v1/reviews.py:181`)
  - `storage._check`, `storage.upload` (`backend/app/services/storage.py:44-79`)
- **Severity:** **Medium**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  1. Photo and document upload endpoints read the full request body into Python memory via `await file.read()` **before** `storage._check()` enforces `MAX_IMAGE_BYTES` (8 MB) / `MAX_DOC_BYTES` (10 MB) or validates `content_type`. Multiple concurrent multi-hundred-MB uploads can exhaust FastAPI worker RAM before validation rejects them.
  2. `storage._check` (`storage.py:53`) validates `image/webp` solely against `b"RIFF"` (`0..4`), omitting bytes `8..12 == b"WEBP"`, allowing non-image RIFF payloads (e.g., `.wav`/`.avi`) labeled `image/webp`.
  3. Uploaded JPEGs/PNGs/WebPs are stored raw in the public S3 bucket (`hms`) without Pillow decoding/re-encoding, preserving embedded EXIF metadata (potentially leaking guest smartphone GPS coordinates in review photos).
- **How it was identified:** Grey-box file upload & S3 storage review.
- **Evidence:**
  ```python
  # backend/app/api/v1/hotel_manage.py:153-154
  data = await file.read()
  key = await storage.upload(f"hotels/{hotel.id}", file.content_type or "", data)
  ```
  ```python
  # backend/app/services/storage.py:50-58
  signatures = {
      "jpg": [b"\xff\xd8\xff"],
      "png": [b"\x89PNG"],
      "webp": [b"RIFF"],
      "pdf": [b"%PDF"],
  }
  ```
- **Reproduction steps:**
  1. Upload a valid WAV audio file (`RIFF....WAVE...`) with `Content-Type: image/webp` to `POST /api/v1/reviews/{id}/photos` or `/hotel/photos`; `storage._check` accepts `b"RIFF"` and stores it in public S3 as `.webp`.
  2. Upload an image containing GPS EXIF tags; fetch the returned `public_url` from S3 and observe original EXIF GPS coordinates remain intact.
- **Potential impact:** Worker memory exhaustion (DoS), privacy leakage (guest GPS location in review photos), and storage of non-image RIFF files or crafted PDFs served directly via presigned URLs.
- **Scope of improvement:**
  - Stream upload chunks with a hard size cutoff (`Content-Length` pre-check + bounded incremental `file.read(CHUNK_SIZE)`) prior to full buffering.
  - Decode & re-encode images via Pillow (already installed in `.venv`: `pillow==13.0.0`) to verify structural validity and strip EXIF/metadata; enforce `data[:4] == b"RIFF" and data[8:12] == b"WEBP"` for WebP; serve documents with `ResponseContentDisposition="attachment"` on presigned URLs.
- **Recommended investigation:** Verify reverse-proxy `client_max_body_size` / uvicorn body size limits and presigned PDF headers (`signed_url` in `storage.py`).

---

### AUR-010

- **Vulnerability ID:** `AUR-010`
- **Title:** Missing `Content-Security-Policy` Header and Unconditional Exposure of Swagger UI & Full OpenAPI Schema (113 Endpoints)
- **Category:** HTTP Security Headers & Information Disclosure
- **Affected Module / Endpoint / Component:**
  - `SecurityHeadersMiddleware` (`backend/app/core/logging.py:34-46`)
  - `create_app` (`backend/app/main.py:35-42`)
- **Severity:** **Medium**
- **Confidence:** **Confirmed** (source inspection + live black-box verification)
- **Description:**
  `main.py` hardcodes `docs_url="/api/docs"` and `openapi_url="/api/openapi.json"` regardless of `settings.is_production`, exposing the complete API surface (113 routes including internal admin/hotel/webhook paths and request/response schemas) to unauthenticated attackers. Additionally, `SecurityHeadersMiddleware` sets `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Permissions-Policy`, but omits `Content-Security-Policy` (CSP), leaving the API docs page and frontend SPA without defense-in-depth CSP script/frame controls.
- **How it was identified:** Grey-box middleware inspection + live HTTP header inspection.
- **Evidence:**
  Live response from `GET http://localhost:8800/api/docs` and `GET http://localhost:8800/api/openapi.json`:
  ```text
  docs_status=200
  vary: Origin
  x-content-type-options: nosniff
  x-frame-options: DENY
  referrer-policy: strict-origin-when-cross-origin
  permissions-policy: camera=(), microphone=(), geolocation=()
  Server: uvicorn
  openapi_paths=113
  ```
- **Reproduction steps:**
  1. Send unauthenticated `GET /api/docs` and `GET /api/openapi.json`.
  2. Both return `200 OK` without `Content-Security-Policy`, enumerating every route (`admin`, `hotel_ops`, `webhooks`, etc.).
- **Potential impact:** Accelerated attacker reconnaissance against privileged routes; lack of browser CSP defense-in-depth against script/object injection.
- **Scope of improvement:**
  - Set `docs_url=None, openapi_url=None` whenever `settings.is_production` is `True`.
  - Add a strict `Content-Security-Policy` header in edge proxy / `SecurityHeadersMiddleware` (`default-src 'self'`, strict `frame-ancestors 'none'`, explicit map tile/image origins for Leaflet/OSM and S3).
- **Recommended investigation:** Review Nginx/edge proxy headers for the production frontend bundle (`vite build`) to verify CSP and `Strict-Transport-Security` delivery.

---

### AUR-011

- **Vulnerability ID:** `AUR-011`
- **Title:** Unauthenticated Development Mailpit Inbox Exposed on Host Port (`8825`) & Static Compose Dev Credentials
- **Category:** Environment, Secrets & Infrastructure Exposure
- **Affected Module / Endpoint / Component:**
  - `docker-compose.yml`
  - `docker/seaweedfs/s3.json`
  - `backend/app/core/config.py`
- **Severity:** **Medium** *(local/staging network exposure; must not carry into production)*
- **Confidence:** **Confirmed** (live black-box verification + config inspection)
- **Description:**
  In the active deployment stack, Mailpit (`http://localhost:8825/api/v1/messages`) is reachable without authentication, exposing every outbound email—including live password-reset URLs, email verification links, and booking confirmation PDFs—to anyone able to reach port `8825`. Meanwhile, `docker/seaweedfs/s3.json` defines static dev credentials (`hmsstorage` / `hmsstorage-secret`) and anonymous public-bucket read permissions (`Read:hms`).
- **How it was identified:** Live unauthenticated HTTP probe + compose/S3 config review.
- **Evidence:**
  - `GET http://localhost:8825/api/v1/messages?limit=1` returned `mailpit_status=200`.
  - `GET http://localhost:8833/hms/` and `/hms-private/` returned `403` to anonymous root listing, though `hms` allows anonymous object reads (`Read:hms`).
- **Reproduction steps:**
  1. Request `GET http://localhost:8825/api/v1/messages` from a client on the host/LAN.
  2. Retrieve password-reset and email-verification tokens directly from stored HTML emails.
- **Potential impact:** Complete account takeover of any user triggering a password reset or registration if dev Mailpit ports are reachable beyond `127.0.0.1` or accidentally enabled in staging/production.
- **Scope of improvement:**
  - Bind local dev ports (`8825`, `8833`, `5432`, `6379`) to `127.0.0.1:` in `docker-compose.yml` rather than `0.0.0.0`.
  - Maintain strict separation between local `docker-compose.yml` and production Compose/IaC templates (authenticated SMTP, unique S3 IAM credentials).
- **Recommended investigation:** Audit host port bindings in `docker-compose.yml` and ensure Mailpit is absent from any internet-facing deployment.

---

### AUR-012

- **Vulnerability ID:** `AUR-012`
- **Title:** Missing Upper Bound Validation on Offline Check-In Payment Collection (`collect_amount`)
- **Category:** Business Logic / Privileged Tenant Financial Integrity
- **Affected Module / Endpoint / Component:**
  - `CheckInIn`, `_record_offline_payment`, `check_in` (`backend/app/api/v1/hotel_ops.py:293-335`)
- **Severity:** **Low**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  When checking a guest in (`POST /api/v1/hotel/bookings/{code}/check-in`), `CheckInIn.collect_amount` validates `ge=0` with no upper bound (`le`). `_record_offline_payment` creates a `PaymentStatus.CAPTURED` record for `amount` and executes `booking.amount_paid += amount` with no check against `booking.total` or remaining balance.
- **How it was identified:** Grey-box review of `hotel_ops.py`.
- **Evidence:**
  ```python
  # backend/app/api/v1/hotel_ops.py:296, 300-315
  collect_amount: int = Field(default=0, ge=0)
  ...
  booking.amount_paid += amount
  ```
- **Reproduction steps:**
  1. As an authenticated Hotel Manager owning the property, submit `check_in` with `collect_amount = 999999999` (well over `booking.total`).
  2. Observe `Payment(status=CAPTURED)` and `booking.amount_paid` inflate without validation failure.
- **Potential impact:** Corrupted booking payment accounting / overstated revenue or confusion during subsequent refund/dispute handling.
- **Scope of improvement:** Enforce `collect_amount <= max(0, booking.total - booking.amount_paid)` (or add explicit sanity bounds + audit event for adjustments) inside `check_in`.
- **Recommended investigation:** Review `add_charge` and settlement/payout ledger logic in `hotel_ops.py` and `admin.py` to ensure offline payments cannot distort platform commission payouts.

---

### AUR-013

- **Vulnerability ID:** `AUR-013`
- **Title:** CRLF / Property Injection in Generated `.ics` Calendar Exports
- **Category:** Input Sanitization / File Format Injection
- **Affected Module / Endpoint / Component:**
  - `calendar_ics` (`backend/app/services/documents.py:297-319`)
- **Severity:** **Low**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  `calendar_ics` formats `SUMMARY:Stay at {hotel.name}` and `LOCATION:{hotel.address_line}\, {hotel.city}` directly into `\r\n`-delimited iCalendar lines without stripping `\r`/`\n` characters or escaping RFC 5545 special delimiters. A hotel manager embedding newlines in `hotel.name` or `hotel.address_line` can inject arbitrary VCALENDAR/VEVENT properties into downloaded `.ics` files opened by guests.
- **How it was identified:** Grey-box source inspection of document/export generators.
- **Evidence:**
  ```python
  # backend/app/services/documents.py:312-314
  f"SUMMARY:Stay at {hotel.name}",
  f"LOCATION:{hotel.address_line}\\, {hotel.city}",
  ```
- **Reproduction steps:**
  1. Include `\r\nATTENDEE;...` or `\r\nBEGIN:VALARM...` in a hotel profile field (`name` or `address_line`).
  2. Download `GET /api/v1/bookings/{code}/calendar.ics` and observe injected properties rendered as raw iCalendar directives.
- **Potential impact:** Injection of malicious calendar reminders, misleading event metadata, or parser issues in guests' calendar clients.
- **Scope of improvement:** Strip `\r` and `\n`, and escape `\`, `,`, and `;` per RFC 5545 for all interpolated text fields in `calendar_ics`.
- **Recommended investigation:** Check hotel profile field validators (`hotel_manage.py`) for control-character filtering.

---

### AUR-014

- **Vulnerability ID:** `AUR-014`
- **Title:** Permissive `next` Query Parameter Check (`startsWith('/')`) in `SignInPage`
- **Category:** Client-Side Routing / Defense-in-Depth
- **Affected Module / Endpoint / Component:**
  - `SignInPage` (`frontend/src/features/auth/pages/SignInPage.tsx:41-42`)
- **Severity:** **Low / Informational**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  After login, `SignInPage` validates `?next=` using `next && next.startsWith('/')`. Strings such as `//evil.example` pass `.startsWith('/')`. Within React Router `navigate()`, paths remain inside SPA routing rather than triggering an external browser navigation, minimizing immediate risk; however, it violates strict safe-redirect defensive checks if the navigation call is ever changed to `window.location.assign`.
- **How it was identified:** Grey-box review of frontend auth pages.
- **Evidence:**
  ```ts
  // frontend/src/features/auth/pages/SignInPage.tsx:41-42
  const next = params.get('next')
  navigate(next && next.startsWith('/') ? next : homePathFor(user.role), { replace: true })
  ```
- **Reproduction steps:** Visit `/signin?next=//evil.example` and sign in; `.startsWith('/')` evaluates `true`.
- **Potential impact:** Negligible today inside React Router `navigate()`, minor open-redirect regression risk if changed to full-page navigation later.
- **Scope of improvement:** Tighten validation to `next.startsWith('/') && !next.startsWith('//') && !next.startsWith('/\\')`.
- **Recommended investigation:** Search frontend routes for any other `next` / `redirect` URL parameters.

---

### AUR-015

- **Vulnerability ID:** `AUR-015`
- **Title:** Minimal Password Complexity Floor (8 Chars) & Root Container Execution Defaults
- **Category:** Security Hardening / Defense-in-Depth
- **Affected Module / Endpoint / Component:**
  - `_check_password` (`backend/app/schemas/auth.py`)
  - `backend/Dockerfile`, `frontend/Dockerfile`
- **Severity:** **Low / Informational**
- **Confidence:** **Confirmed** (source inspection)
- **Description:**
  User password validation accepts any 8-character string with at least one letter and one digit (`AdminCreate` enforces `min_length=10` separately in `admin.py:276`), without breached-password checks or lockout protection (amplified by **AUR-003**). Additionally, `backend/Dockerfile` (lines 1-21) and `frontend/Dockerfile` (lines 1-13) omit a non-root `USER` directive, executing application processes as container `root` by default.
- **How it was identified:** Grey-box schema & container image review.
- **Evidence:**
  - `backend/app/schemas/auth.py` (`_check_password`), `backend/app/api/v1/admin.py:276` (`AdminCreate.password: min_length=10`).
  - `backend/Dockerfile` and `frontend/Dockerfile` contain no `USER` instruction.
- **Reproduction steps:** Inspect both `Dockerfile`s and `schemas/auth.py`.
- **Potential impact:** Weak user passphrases become trivially guessable when paired with AUR-003; container compromise yields UID 0 inside container namespace.
- **Scope of improvement:**
  - Add explicit non-root users (`USER appuser`) in `backend/Dockerfile` and `frontend/Dockerfile`.
  - Enforce stronger password rules / breached-password screening alongside reliable IP+account rate limiting.
- **Recommended investigation:** Inspect production container orchestration manifests (`readOnlyRootFilesystem`, `drop: ["ALL"]`).

---

## 4. Prioritization & Risk Summary

| Severity | Finding IDs | Count |
| --- | --- | --- |
| **Critical** | *(None confirmed locally; **AUR-004** escalates to Critical if `"change-me"` reaches production)* | 0 (1 conditional) |
| **High** | `AUR-001`, `AUR-002`, `AUR-003`, `AUR-004`, `AUR-005` | 5 |
| **Medium** | `AUR-006`, `AUR-007`, `AUR-008`, `AUR-009`, `AUR-010`, `AUR-011` | 6 |
| **Low / Informational** | `AUR-012`, `AUR-013`, `AUR-014`, `AUR-015` | 4 |

### Top 10 Highest-Priority Findings to Address First

1. **`AUR-004` (Critical in Prod / High Dev):** Fail fast on startup when `app_env == "production"` with default/weak `jwt_secret`; separate key scopes.
2. **`AUR-001` (High):** Require `"captured"` settlement (or capture explicitly) and cross-check `order_id`, `amount`, and `currency` in `mark_captured`.
3. **`AUR-002` (High):** Lock `Coupon` (`FOR UPDATE`) and reserve/count `PENDING_PAYMENT` redemptions at checkout to eliminate concurrent discount over-use.
4. **`AUR-003` (High):** Stop blindly trusting `X-Forwarded-For` in `client_ip()`; enforce account-scoped brute-force throttling independent of IP.
5. **`AUR-005` (High):** Gate `create_booking_draft` (including `pay_at_hotel`) behind a mandatory LangGraph `interrupt()` confirmation card before `checkout()`.
6. **`AUR-006` (Medium):** Revoke active `RefreshToken` rows on `change_password` and `SUSPENDED` status, and limit refresh grace replay to a single retry.
7. **`AUR-007` (Medium):** Escape all paragraph content in `email.render` and curb arbitrary guest-email spam dispatch on checkout.
8. **`AUR-009` (Medium):** Stream-bound uploads before full RAM reads, enforce full `RIFF....WEBP` magic bytes, and re-encode images via Pillow to strip EXIF.
9. **`AUR-008` (Medium):** Enforce per-IP throttling on `forgot-password`, `resend-verification`, and `POST /api/v1/chat/threads`.
10. **`AUR-010` (Medium):** Disable `/api/docs` & `/api/openapi.json` when `is_production` is `True` and enforce an explicit `Content-Security-Policy`.

---

## 5. Testing Record & Untested Scope

### A. Tests Executed During This Assessment
- **Static & Grey-Box Code Review:** Complete review of FastAPI app setup (`main.py`, `core/config.py`, `core/deps.py`, `core/security.py`, `core/logging.py`, `core/errors.py`, `core/db.py`), auth (`api/v1/auth.py`, `services/auth.py`, `schemas/auth.py`), bookings/payments/coupons (`api/v1/bookings.py`, `api/v1/payments.py`, `services/booking.py`, `services/payments.py`, `services/coupons.py`, `services/quote.py`), hotel & admin ops (`api/v1/hotel_manage.py`, `api/v1/hotel_ops.py`, `api/v1/reviews.py`, `api/v1/admin.py`, `api/v1/admin_hotels.py`), uploads/emails/documents (`services/storage.py`, `services/email.py`, `services/documents.py`, `workers/jobs.py`), LangGraph AI agent (`agent/tools.py`, `agent/prompts.py`, `api/v1/chat.py`), and React SPA auth/admin/chat views (`frontend/src/features/...`, `rg` DOM XSS scan).
- **Dependency Audit:**
  - Frontend: `pnpm audit --prod` executed -> `No known vulnerabilities found`.
  - Backend: Package inventory extracted via `importlib.metadata` from `backend\.venv`.
- **Non-Destructive Black-Box HTTP Probes (against live local stack):**
  - `POST /api/v1/auth/login` rate-limit verification: static IP throttled (`429` on 6th attempt), rotating `X-Forwarded-For` bypassed throttling completely (`401` across all 7 attempts).
  - `GET /api/v1/hotels/search?q=' OR 1=1--` with `Origin: https://evil.example` -> `200 OK`, no SQL error, no `Access-Control-Allow-Origin` reflection; `Origin: http://localhost:5173` -> exact origin + `Access-Control-Allow-Credentials: true`.
  - `GET /api/docs` & `GET /api/openapi.json` -> `200 OK` unauthenticated (`113` paths), verified exact security headers (`CSP` absent).
  - `GET /api/v1/messages` on Mailpit (`:8825`) -> `200 OK` unauthenticated.
  - `GET /hms/` & `/hms-private/` on SeaweedFS (`:8833`) -> `403 Forbidden` to anonymous bucket listing.

### B. Untested / Out-of-Scope Areas (Explicitly Disclosed)
1. **Live Production Payment Gateway Behavior:** Live Razorpay key checkout, webhook signatures from Razorpay production IPs, and Razorpay auto-capture vs manual-capture merchant configurations were not executed against live Razorpay servers (only mock mode is active in the local stack).
2. **Live LLM Prompt-Injection Execution:** Indirect prompt-injection exploitability inside `LangGraph` (`create_booking_draft`) was established from source code inspection (`tools.py`, `prompts.py`) without running live Groq LLM completions against seeded adversarial hotel descriptions.
3. **High-Volume Concurrent Load / Destructive Stress Testing:** Coupon race condition (`AUR-002`) and unbounded upload memory exhaustion (`AUR-009`) were verified via code-path and locking inspection rather than running destructive memory/concurrency DoS floods against the running host.
4. **Offline Backend Python CVE Matching:** `pip-audit` is not installed in `backend/.venv` and no external CVE feed query was executed against the installed Python package versions (`fastapi==0.165.0`, `pyjwt==2.15.1`, `pillow==13.0.0`, `reportlab==5.1.0`, `langchain-core==1.8.4`, `langgraph==1.2.24`, etc.).
5. **External Infrastructure & Production Reverse Proxy:** Cloud WAF, TLS certificates, Kubernetes/VM host hardening, and non-Compose reverse-proxy rules are outside the local workspace repository.
