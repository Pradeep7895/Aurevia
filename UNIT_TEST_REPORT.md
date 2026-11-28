# Phase 1 – Unit Test Report (AUREVIA)

**Date:** 2026-11-26  
**Scope:** Backend pure unit tests (mocked DB/Redis/settings) and Frontend utility, store, guard, and UI component tests (Vitest + React Testing Library).  
**Status:** **PASSED (104/104 unit tests passed across Backend & Frontend; 0 failures)**

---

## 1. Executive Summary

| Suite | Runner | Test Files / Modules | Total Executed | Passed | Failed | Skipped |
|---|---|---|---:|---:|---:|---:|
| **Backend Unit Tests** | `pytest` 9.2.0 | 6 unit modules (`tests/test_*.py`) | 70 | **70** | 0 | 25* |
| **Frontend Unit & Component Tests** | `vitest` 5.1.1 (`jsdom`) | 11 spec files (`src/**/*.test.ts(x)`) | 34 | **34** | 0 | 0 |
| **Combined Unit Total** | `pytest` + `vitest` | **17 files/modules** | **104** | **104** | **0** | **25*** |

*\*Note: All 25 skipped pytest items belong to `@pytest.mark.integration` (`tests/integration/*` and `test_health_against_real_services`) which are explicitly gated on `RUN_INTEGRATION=1` and executed in **Phase 2**.*

### Static Analysis & Type Safety
- **Backend Ruff (`ruff check app tests`):** `All checks passed!` (0 errors).
- **Backend Mypy (`mypy app`):** `Success: no issues found in 77 source files`.
- **Frontend TypeScript (`tsc -b --noEmit`):** Exit code `0` (0 errors).
- **Frontend ESLint (`eslint .`):** `0 errors`, 2 pre-existing `react-hooks/incompatible-library` warnings (`ProfilePage.tsx`, `CheckoutPage.tsx` `form.watch()`).

---

## 2. Backend Unit Test Coverage (`backend/tests/`)

| Module | Count | What Was Verified |
|---|---:|---|
| [test_pricing.py](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/backend/tests/test_pricing.py) | 34 | Child age boundaries (`0-5` free, `6-11` child, `12+` adult), room capacity & extra beds, floor-band & weekend multipliers, season overlap priority & date override precedence, meal plans & discounts, stop-sell (`closed`) & `min_nights`, GST slab boundaries (`5%` vs `18%`), add-on multipliers (`per_stay`, `per_night`, `per_person`, `per_person_night`), coupon math, payable-now modes (`full`, `part`, `pay_at_hotel`), cancellation refund tiers, UTC free-cancellation deadline, and greedy multi-room suggestions. |
| [test_booking_state_and_coupons.py](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/backend/tests/test_booking_state_and_coupons.py) *(Added)* | 13 | Full state transition happy path (`pending_payment -> confirmed -> checked_in -> checked_out -> completed`), cancellation timestamps + reason storage, `BookingRoom.is_active` & `RoomHold.released` updates, `BookingEvent` audit trail emission, 8 invalid state transition `409 Conflict` rejections, and `validate_coupon()` checks (valid %, capped flat/percent, unknown/inactive coupon, hotel mismatch, expired/future dates, global usage cap, per-user redemption cap, minimum spend). |
| [test_security_and_deps.py](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/backend/tests/test_security_and_deps.py) *(Added)* | 10 | Argon2 password hashing & mismatch rejection, JWT `access` & single-purpose tokens (`jti`, expiry, wrong secret, cross-type rejection), refresh token entropy & SHA-256 hashing, `_user_from_token()` active/suspended/deleted/bad-UUID user rejection, `require_role()` (`403` vs pass), `current_hotel()` missing-hotel guard, `client_ip()` proxy header resolution, `SecurityHeadersMiddleware` + `RequestIdMiddleware` HTTP/HTTPS headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `HSTS`), and Redis fixed-window `hit`/`enforce` (`429 TOO_MANY_REQUESTS` + `retry_after_seconds`)/`reset`. |
| [test_payments_and_docs.py](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/backend/tests/test_payments_and_docs.py) *(Added)* | 6 | `booking_code()` alphabet ambiguity avoidance & `slugify()`, Indian rupee formatting (`12,34,567.89`), HMAC check-in QR token signing/tamper rejection, RFC-5545 `.ics` calendar export with `AUREVIA` PRODID, `geo.point()` PostGIS WKT formatting & `hotel_coords()` query mapping, mock Razorpay order creation (`< 100` paise rejection), HMAC payment & webhook signature verification, multi-payment partial refund splitting, and `pricing.totals()` discounted GST calculation. |
| [test_errors.py](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/backend/tests/test_errors.py) | 5 | Standard `{error: {code, message, details}}` error envelope for `AppError`, 404, 422 validation errors, 500 internal error masking, and `X-Request-ID` propagation. |
| [test_health.py](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/backend/tests/test_health.py) | 2 | Liveness probe and `503` degraded readiness handling without live services. |

---

## 3. Frontend Unit & Component Test Coverage (`frontend/src/`)

| Spec File | Count | What Was Verified |
|---|---:|---|
| [Logo.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/app/Logo.test.tsx) | 6 | Role-aware `<Logo>` routing (`/` for anonymous/guest, `/hotel` for manager, `/admin` for super admin), active hotel link handling, and compact monogram rendering. |
| [SearchAndCard.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/features/search/SearchAndCard.test.tsx) *(Added)* | 5 | `SearchBar` empty-destination toast validation & URL navigation once set, `GuestSelector` popover presets & adult stepper updates, `HotelCard` sold-out rendering & wishlist callback, `SignInPage` Zod field validation + role redirect, and `EMAIL_NOT_VERIFIED` resend-verification flow. |
| [api.test.ts](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/lib/api.test.ts) | 4 | JSON envelope unwrapping, `ApiError` normalization, 401 token refresh deduplication/retry, and error helpers. |
| [guards.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/app/guards.test.tsx) *(Added)* | 4 | `RequireRole` loading spinner, anonymous `/signin?next=...` redirect, unauthorized role home redirect, and `RedirectIfAuthed` portal routing. |
| [trip.test.ts](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/stores/trip.test.ts) *(Added)* | 4 | `encodeRooms`/`decodeRooms` URL serialization, boundary clamping (max 5 rooms / 12 adults / age 17), `guestsLabel()` grammar, and `sessionStorage` persistence (`hms-trip`). |
| [PublicLayout.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/app/PublicLayout.test.tsx) | 3 | Fixed transparent wrapper & floating capsule `rounded-full` header behavior, scroll compaction (`h-12 -> h-11`), and inner-page top clearance. |
| [rating.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/components/rating.test.tsx) *(Added)* | 3 | `ratingWord()` thresholds, `New listing` zero-count fallback, and stacked/inline `RatingPill` + `Stars`. |
| [format.test.ts](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/lib/format.test.ts) *(Added)* | 2 | ISO/short/long/datetime formatting, `nightsBetween()`, `plural()`, `titleCase()`, and `STATUS_LABEL`. |
| [DashboardLayout.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/app/DashboardLayout.test.tsx) | 1 | Manager/Admin `DashboardLayout` floating capsule navbar, top clearance, and scroll compaction. |
| [NotificationBell.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/components/NotificationBell.test.tsx) *(Added)* | 1 | Regression test verifying initial backlog suppression on login and real-time `new_booking` toast only on subsequent arrivals for hotel managers. |
| [utils.test.ts](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/lib/utils.test.ts) | 1 | INR currency formatting (`formatINR`). |

---

## 4. Defects Discovered & Fixed During Phase 1

1. **React 19 Render-Time Ref Mutation (`react-hooks/refs`)**
   - **Location:** [notification-bell.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/components/notification-bell.tsx#L20-L27)
   - **Defect:** `NotificationBell` previously mutated `currentUserId.current` and `seen.current = null` directly inside the render body when `userId` changed, triggering an ESLint `react-hooks/refs` error and risking torn state under React 19 concurrent renders.
   - **Fix:** Moved `seen.current = null` reset into a `useEffect(..., [userId])` before the toast evaluation effect and added [NotificationBell.test.tsx](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/src/components/NotificationBell.test.tsx) as a regression test.
   - **Verification:** `pnpm lint` passed with **0 errors**, and `vitest run` passed **34/34**.
