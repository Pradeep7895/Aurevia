# AUREVIA — Master Testing & Quality Assurance Plan (Phase 0)

**Platform:** AUREVIA (*Aurevia Stays*, *Aurevia Partner*, *Aurevia Intelligence*, *Aurevia Control*)  
**Date:** 2026-11-26  
**Status:** Phase 0 Discovery Complete

---

## 1. System Architecture Overview

| Layer | Technology Stack | Location |
|---|---|---|
| **Frontend** | React 19.3, TypeScript 6, Vite 8, Tailwind CSS v4, Radix UI, Framer Motion, React Router 8, TanStack React Query 5, Zustand 5, React Hook Form + Zod 4, Recharts, Leaflet (Carto basemaps), `html5-qrcode` | `frontend/` |
| **Backend API** | FastAPI, Python 3.12, Pydantic v2 (`pydantic-settings`), SQLAlchemy 2 Async (`asyncpg`), Alembic, Argon2 (`argon2-cffi`), PyJWT (`HS256`), ReportLab | `backend/app/` |
| **Database** | PostgreSQL 16 with extensions `postgis`, `vector` (`pgvector`), `btree_gist`, `pgcrypto` | `docker/postgres/` |
| **Cache & Rate Limiting** | Redis 7 (`redis.asyncio`) for fixed-window rate limits (`rl:*`) & ARQ job queues | `backend/app/core/redis.py`, `ratelimit.py` |
| **Background Worker** | ARQ (`app.workers.worker.WorkerSettings`) processing scheduled/async jobs | `backend/app/workers/` |
| **AI Agent** | LangGraph + LangChain Groq (`langchain-groq`) with `langgraph-checkpoint-postgres` + tool calling | `backend/app/agent/` |
| **Object Storage** | SeaweedFS (S3-compatible API via `boto3`, public + private buckets) | `backend/app/services/storage.py` |
| **Payments** | Razorpay SDK + signed webhook verification + deterministic mock checkout (`APP_ENV` / no-key dev mode) | `backend/app/services/payments.py` |
| **Email / Notifications** | SMTP (`Mailpit` in dev) + DB-backed notification bell (`notifications`) | `backend/app/services/email.py`, `notifications.py` |

---

## 2. Discovered Modules, Roles & Endpoints

### User Roles & Access Model (`app/models/enums.py`, `app/core/deps.py`)
1. **`guest` (*Aurevia Stays*):** Discovery, search, reviews, checkout, bookings, vouchers/invoices, wishlist, notifications, profile preferences, *Aurevia Intelligence* chat threads.
2. **`hotel` (*Aurevia Partner*):** Scoped strictly to `Hotel.owner_user_id == user.id` via `CurrentHotel` dependency. Onboarding/property setup, photos, business documents, room types, rate plans, bulk rooms, floor bands, add-ons, child policies, seasonal rules, rates calendar, room grid, check-in/out & QR verification, folio charges, room move, no-show, cancel requests, review replies, earnings CSV/charts.
3. **`admin` (*Aurevia Control*):** Platform stats & GMV/commission analytics, hotel approval/rejection/suspension, user management & admin creation, platform-wide booking cancel/refund & hotel cancel-request review, payment/refund audit, review moderation, coupon CRUD, platform settings (GST slabs, child age rules, default commission), audit logs, payout reports.

### Backend Modules (`backend/app/`)
- **API Routers (`api/v1/`):** `auth`, `hotels`, `reviews`, `bookings`, `payments`, `me_extras`, `hotel_manage`, `hotel_ops`, `admin_hotels`, `admin`, `chat`, `reference`, `health` (70+ endpoints).
- **Domain Services (`services/`):** `pricing`, `quote`, `inventory`, `booking`, `booking_state`, `booking_view`, `coupons`, `payments`, `documents`, `codes`, `auth`, `search`, `review_search`, `ratings`, `geo`, `notifications`, `audit`, `platform_settings`, `storage`, `email`, `health`, `tasks`.
- **Database Models (`models/`):** 27 ORM tables across `user`, `hotel`, `booking`, `payment`, `review`, `misc`, including exclusion constraints (`btree_gist`) on `room_holds` / `booking_rooms` preventing overlapping double-bookings.

### Frontend Modules (`frontend/src/`)
- **Shell & Routing:** `PublicLayout` (floating capsule navbar), `DashboardLayout` (sidebar + floating capsule navbar), `guards` (`RequireRole`, `RedirectIfAuthed`), `router`, `brand-logo` / `brand.ts`.
- **Features:** `auth`, `search` (`SearchBar`, `LocationInput`, `DateRangeField`, `GuestSelector`, `SearchPage`, `HotelCard`), `hotel` (`HotelPage`, `Gallery`, `RoomPicker`, `ReviewsSection`), `booking` (`CheckoutPage`, `MockPaymentDialog`, `MyBookingsPage`, `BookingDetailPage`, `WriteReviewPage`), `wishlist`, `notifications`, `chat` (`AssistantPage`, `ChatWidget`, `ChatView`, `ChatCards`), `hotel-dashboard`, `admin`.

---

## 3. Existing & Selected Testing Frameworks

| Scope | Framework / Tools | Configuration & Current Baseline |
|---|---|---|
| **Frontend Unit / Component** | Vitest 5.1, React Testing Library 16, `@testing-library/jest-dom`, `jsdom` | `frontend/vite.config.ts` — 5 files, 15 tests passing |
| **Frontend Static Checks** | TypeScript (`tsc -b --noEmit`), Vite production build (`vite build`), ESLint | `frontend/package.json` |
| **Backend Unit & API** | `pytest` 9.2, `pytest-asyncio`, `httpx` / `TestClient`, `factory-boy`, `unittest.mock` | `backend/pyproject.toml` — 41 unit tests passing, 25 integration skipped without `RUN_INTEGRATION=1` |
| **Backend Static Checks** | `ruff` (lint + format), `mypy --strict` | `backend/pyproject.toml` |
| **Database & Integration** | `pytest` (`RUN_INTEGRATION=1`) against Docker Postgres (`hms_test` DB) & Redis (DB 15) | `backend/tests/integration/conftest.py` |
| **Browser E2E & Responsive** | Playwright (`@playwright/test` / Python `playwright`) against live Docker stack (`http://localhost:5173`, `http://localhost:8800`) | To be configured in Phase 4 |

---

## 4. Test Environment Constraints & Strategy

1. **Docker Stack Status:** Verified running via Docker Compose (`postgres` healthy on `:5432`, `redis` healthy on `:6379`, `api` on `:8800`, `frontend` on `:5173`, `mailpit` on `:8825`, `storage` on `:8833`, `worker`).
2. **Test Isolation:**
   - Unit tests (Phase 1) never touch Postgres, Redis, SMTP, S3, or Groq; all external dependencies are mocked/stubbed.
   - Integration/API/Security tests (Phases 2–3) run exclusively against `hms_test` Postgres database and Redis DB `15` (truncated cleanly per test).
   - E2E tests (Phases 4–7) use seeded/test accounts and clean synthetic records against local Docker services.

---

## 5. Phased Execution Schedule

| Phase | Scope | Deliverable |
|---|---|---|
| **Phase 0** | Codebase discovery, architecture & strategy | `TESTING_PLAN.md` *(complete)* |
| **Phase 1** | Isolated unit tests (FE components, hooks, stores, forms; BE pricing, state machine, codes, security, documents, ratelimit, coupons, booking math) | `UNIT_TEST_REPORT.md` |
| **Phase 2** | DB schema/constraints/migrations, transactions, CRUD & service integration (`RUN_INTEGRATION=1` + expanded tests) | `INTEGRATION_TEST_REPORT.md` |
| **Phase 3** | Comprehensive API contract & security/IDOR/RBAC/injection/upload/CORS/rate-limit audit | `API_TEST_REPORT.md`, `SECURITY_TEST_REPORT.md` |
| **Phase 4** | Playwright E2E — Guest portal (*Aurevia Stays* & *Aurevia Intelligence*) | `GUEST_E2E_REPORT.md` |
| **Phase 5** | Playwright E2E — Hotel Manager portal (*Aurevia Partner*) & property isolation | `MANAGER_E2E_REPORT.md` |
| **Phase 6** | Playwright E2E — Super Admin portal (*Aurevia Control*) | `SUPER_ADMIN_E2E_REPORT.md` |
| **Phase 7** | Performance, concurrency/double-booking race conditions, responsive UI across Desktop/Tablet/Mobile | `PERFORMANCE_TEST_REPORT.md`, `UI_RESPONSIVE_TEST_REPORT.md` |
| **Phase 8** | Full regression re-run after all fixes, final audit & sign-off | `FINAL_TESTING_REPORT.md`, `TESTING_REPORT.md` |
