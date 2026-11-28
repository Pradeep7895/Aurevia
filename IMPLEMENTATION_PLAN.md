# Implementation Plan — HMS (Hotel Booking & Management System)

This is the step-by-step build guide for everything in [PRD.md](PRD.md). Work through it top to bottom. Each milestone ends with something you can run and check.

**How to use this file**
- Tick boxes (`- [x]`) as you finish tasks, so this file always shows where you are.
- Requirement IDs in brackets (e.g. `[BKG-3]`) point back to the PRD.
- Each milestone has a **Done when** check. Don't start the next milestone until it passes.
- One milestone ≈ one git branch ≈ one pull request.

---

## Contents

0. [Big picture](#0-big-picture)
1. [Build order and dependencies](#1-build-order-and-dependencies)
2. [Conventions (decide once, follow everywhere)](#2-conventions)
3. [Key flows (how the pieces talk)](#3-key-flows)
4. [Milestones](#4-milestones)
   - M0 Project setup
   - M1 Database and core models
   - M2 Authentication and roles
   - M3 Frontend shell, theme and auth pages
   - M4 Hotel onboarding and admin approval
   - M5 Location search and hotel details
   - M6 Occupancy and pricing engine
   - M7 Availability, holds and checkout
   - M8 Razorpay payments and instant confirmation
   - M9 My Bookings, vouchers, invoices, cancellation and refunds
   - M10 Hotel operations dashboard
   - M11 Reviews and ratings
   - M12 Admin dashboard
   - M13 AI chatbot (LangGraph + Groq)
   - M14 Notifications and background jobs
   - M15 Engagement features
   - M16 Hardening and launch
5. [Testing strategy per layer](#5-testing-strategy)
6. [Environment variables](#6-environment-variables)
7. [Progress tracker](#7-progress-tracker)

---

## 0. Big picture

```
┌────────────────────────────┐        HTTPS (JSON + SSE)        ┌──────────────────────────────────────────┐
│  React + Vite + Tailwind   │ ───────────────────────────────▶ │            FastAPI (api)                 │
│  shadcn/ui, TanStack Query │ ◀─────────────────────────────── │  routers → services → repositories       │
│  Leaflet map, Razorpay JS  │                                  │  auth/RBAC deps · pricing · availability │
└──────────────┬─────────────┘                                  │  booking state machine · payments        │
               │ Razorpay Checkout (popup)                      │  agent (LangGraph + Groq tools)          │
               ▼                                                └───┬───────────┬───────────┬──────────────┘
        ┌──────────────┐   webhooks: payment.captured, refund.*     │           │           │
        │   Razorpay   │ ──────────────────────────────────────────▶│           │           │
        └──────────────┘                                            ▼           ▼           ▼
                                                     ┌──────────────────┐ ┌─────────┐ ┌──────────────┐
                                                     │ PostgreSQL 16    │ │  Redis  │ │ SeaweedFS/S3 │
                                                     │ PostGIS pgvector │ │ holds,  │ │ photos, PDFs │
                                                     │ LangGraph ckpts  │ │ cache,  │ └──────────────┘
                                                     └──────────────────┘ │ queue   │
                                                              ▲           └────┬────┘
                                                              │                ▼
                                                     ┌────────┴─────────────────────┐        ┌──────────┐
                                                     │ worker (ARQ): emails, SMS,   │ ─────▶ │  Groq    │
                                                     │ hold expiry, no-show, review │        │  LLM API │
                                                     │ summaries, reconciliation    │        └──────────┘
                                                     └──────────────────────────────┘
```

**Backend layering rule** (keeps the chatbot and REST API consistent):

```
router (HTTP only: parse, auth, respond)
   └─▶ service (business rules: pricing, availability, booking transitions)
          └─▶ repository / ORM (DB access)
agent tools ─▶ the SAME services (never raw SQL, never duplicate logic)
```

---

## 1. Build order and dependencies

```
M0 Setup
 └─ M1 DB & models
     └─ M2 Auth & roles ──────────────┐
         └─ M3 Frontend shell & auth  │
             └─ M4 Hotel onboarding + admin approval
                 └─ M5 Search & hotel details
                     └─ M6 Occupancy & pricing
                         └─ M7 Availability, holds, checkout
                             └─ M8 Razorpay + instant confirm
                                 └─ M9 My Bookings, cancel, refunds
                                     ├─ M10 Hotel operations
                                     ├─ M11 Reviews  ──┐
                                     ├─ M12 Admin     │
                                     │                ▼
                                     └─ M13 AI chatbot (needs M5–M9, uses M11 for review insights)
                                         └─ M14 Notifications & jobs (can start earlier, wire events as they appear)
                                             └─ M15 Engagement
                                                 └─ M16 Hardening & launch
```

**Can be done in parallel** once M9 is merged: M10, M11 and M12 touch different routers and pages.
**Critical path:** M0 → M9. Nothing customer-facing works until booking + payment works, so give those milestones the most care and tests.

| Milestone | PRD phase | Rough size |
|---|---|---|
| M0–M5 | Phase 1 — Foundation | ~2–3 weeks |
| M6–M9 | Phase 2 — Booking core | ~2–3 weeks |
| M10 | Phase 3 — Hotel operations | ~1–1.5 weeks |
| M11–M12 | Phase 4 — Reviews & admin | ~1.5–2 weeks |
| M13 | Phase 5 — AI assistant | ~1.5–2 weeks |
| M14–M16 | Phase 6 — Polish & launch | ~2 weeks |

(Sizes assume one developer working with an AI assistant; adjust to your pace.)

---

## 2. Conventions

Decide these in M0 and don't revisit.

| Topic | Convention |
|---|---|
| Git | `main` always runnable. Branch per milestone: `m2-auth`, `m8-razorpay`. Small commits. PR → review → merge. |
| Python | 3.12, `uv` for deps, `ruff` (lint + format), `mypy` strict on `services/` |
| Node | Node 24 (≥20 works), `pnpm`, TypeScript 6.0 strict (pinned: typescript-eslint doesn't support TS 7 yet), ESLint + Prettier |
| API | REST under `/api/v1`, snake_case JSON, errors as `{"error": {"code": "ROOM_UNAVAILABLE", "message": "..."}}` |
| Money | Store as **integer paise** (`BIGINT`) everywhere. Format to ₹ only in the UI. Never use floats for money. |
| Dates | Stay dates as `DATE` (`check_in` inclusive, `check_out` exclusive). Timestamps as `TIMESTAMPTZ` in UTC; show in IST in UI. |
| IDs | UUID primary keys; human booking code `HMS-XXXXXX` (no 0/O/1/I). |
| Enums | Python `StrEnum` + Postgres enum or `VARCHAR` with check constraint. |
| Auth in code | `Depends(current_user)`, `Depends(require_role(Role.HOTEL))`, plus explicit ownership checks in services. |
| Frontend data | All server data through TanStack Query hooks in `features/*/api.ts`; no fetch in components. |
| Frontend forms | React Hook Form + Zod; Zod schemas mirror backend Pydantic schemas. |
| Generated types | Generate TS types from FastAPI OpenAPI (`openapi-typescript`) — run after every backend schema change. |
| Tests | Every service function with money or dates gets unit tests. Every router gets at least a happy-path + auth-denied test. |

---

## 3. Key flows

### 3.1 Sign up / sign in

```
Guest sign-up:  form → POST /auth/register/guest → user(status=active, email_verified=false) → verification email
                → click link → POST /auth/verify-email → can log in
Hotel sign-up:  form + business details → POST /auth/register/hotel → user(role=hotel) + hotel(status=draft)
                → onboarding wizard → submit → hotel(status=pending) → admin approves → hotel(status=approved) → visible in search
Sign in:        POST /auth/login → access token (JSON, kept in memory) + refresh token (httpOnly cookie)
                → frontend reads /me → redirect by role: guest → /, hotel → /hotel, admin → /admin
Token refresh:  401 on any call → client calls POST /auth/refresh once → retries original call → if refresh fails → logout
```

### 3.2 Search

```
User allows location? ─yes─▶ lat/lng from browser
        │no
        ▼
typed place → geocode (Nominatim/Places) → lat/lng
        ▼
GET /hotels/search?lat&lng&check_in&check_out&rooms=[{adults,children_ages}]&filters&sort
        ▼
SQL: approved hotels within radius (ST_DWithin) → join cheapest available room type that fits occupancy
     → ST_Distance for "x km away" → filters → sort (distance / price / bayesian_score)
        ▼
cache 60 s in Redis (key = normalised params) → list + map pins
```

### 3.3 Booking + payment (the critical flow)

```
Guest                     Frontend                       API                                  Razorpay
  │ choose room/floor/plan   │                             │                                      │
  │─────────────────────────▶│ POST /pricing/quote ───────▶│ recompute price server-side           │
  │                          │◀──────────── breakdown ─────│                                      │
  │ click "Book"             │ POST /bookings/checkout ───▶│ BEGIN TX                             │
  │                          │  (idempotency key)          │  re-check availability                │
  │                          │                             │  pick room(s) (floor band rule)       │
  │                          │                             │  insert room_holds (expires +10 min)  │
  │                          │                             │  insert booking PENDING_PAYMENT       │
  │                          │                             │ COMMIT                                │
  │                          │                             │ create Razorpay order ───────────────▶│
  │                          │◀── order_id, amount, key ───│◀──────────────────── order_id ───────│
  │ pays in popup            │ open Checkout.js ─────────────────────────────────────────────────▶│
  │                          │◀──── payment_id, order_id, signature ──────────────────────────────│
  │                          │ POST /payments/verify ─────▶│ verify HMAC signature                 │
  │                          │                             │ confirm_booking(booking) ── see below │
  │                          │◀──── CONFIRMED + code ──────│                                      │
  │                          │                             │◀── webhook payment.captured ──────────│
  │                          │                             │ (same confirm_booking, idempotent)    │

confirm_booking(booking):           # single function, safe to call twice
  if booking.status == CONFIRMED: return
  BEGIN TX (SELECT ... FOR UPDATE on booking)
    if hold still valid → convert hold to booking_rooms (exclusion constraint guards overlap)
    else → try another room same type + same floor band, price ≤ quoted
           if none → status FAILED, enqueue full refund, notify guest, COMMIT, return
    status CONFIRMED, write booking_event, ledger entry
  COMMIT
  enqueue: voucher PDF, emails to guest + hotel, in-app notifications
```

### 3.4 Cancellation + refund

```
POST /bookings/{code}/cancel/preview → policy engine → refund amount + rule applied
POST /bookings/{code}/cancel         → TX: status CANCELLED_BY_GUEST, release rooms, booking_event
                                     → Razorpay refund (amount) → refunds row (status=pending)
webhook refund.processed             → refunds.status = processed → booking shows "Refunded"
```

### 3.5 Chatbot booking

```
user message → POST /chat/threads/{id}/messages (SSE)
  → LangGraph agent (ChatGroq + tools) → search_hotels / check_availability / get_price_quote …
  → create_booking_draft → services.checkout(...) (same as 3.3, creates hold + Razorpay order)
  → interrupt() → SSE event "ui: booking_confirm" + "interrupt"
user clicks Confirm & Pay in the chat card → Razorpay Checkout → POST /payments/verify (same as 3.3)
  → POST /chat/threads/{id}/resume {result: "paid", booking_code}
  → agent replies "You're booked! HMS-24K9QX"
```

---

## 4. Milestones

### M0 — Project setup

Goal: an empty but runnable full stack with one command.

- [ ] `git init`, `.gitignore` (Python, Node, `.env`), first commit with `PRD.md` and this plan
- [ ] Folder layout as in PRD §12 (`backend/`, `frontend/`)
- [ ] **Backend skeleton**
  - [ ] `uv init backend`; deps: `fastapi uvicorn[standard] sqlalchemy[asyncio] asyncpg alembic pydantic-settings pyjwt argon2-cffi redis arq httpx razorpay geoalchemy2 pgvector python-multipart email-validator` (PyJWT instead of the unmaintained python-jose)
  - [ ] Dev deps: `pytest pytest-asyncio ruff mypy factory-boy`
  - [ ] `app/main.py` with `/api/v1/health` returning DB + Redis status
  - [ ] `app/core/config.py` (pydantic-settings reading `.env`)
  - [ ] `app/core/db.py` async engine + session dependency
  - [ ] Global error handler producing the standard error shape
- [ ] **Frontend skeleton**
  - [ ] `pnpm create vite frontend --template react-ts`
  - [ ] Tailwind CSS, shadcn/ui init, React Router, TanStack Query, Zustand, React Hook Form, Zod, date-fns, Framer Motion, lucide-react
  - [ ] `src/lib/api.ts` (fetch wrapper with base URL, JSON, error parsing)
- [ ] **Docker Compose**: `postgres` (custom image `docker/postgres`: postgres:16 + PostGIS + pgvector, multi-arch), `redis`, `storage` (SeaweedFS S3 — MinIO no longer publishes free images), `mailpit`, `api`, `worker`, `frontend`
- [ ] Postgres init script: `CREATE EXTENSION postgis; CREATE EXTENSION vector; CREATE EXTENSION btree_gist;`
- [ ] `.env.example` with all variables from §6
- [ ] Pre-commit hooks (ruff, prettier, eslint)
- [ ] CI (GitHub Actions): backend lint + tests (with Postgres service), frontend lint + typecheck + build
- [ ] `README.md`: how to run locally

**Done when:** `docker compose up` starts everything, `http://localhost:5173` shows a page, and `GET /api/v1/health` returns `{"db":"ok","redis":"ok"}`. CI is green.

---

### M1 — Database and core models

Goal: the full schema from PRD §8, so later milestones only add logic.

- [ ] Alembic configured for async + GeoAlchemy2 + pgvector types
- [ ] `models/base.py`: UUID pk, `created_at`, `updated_at` mixin
- [ ] Models (one file per area):
  - [ ] `user.py` — users, refresh_tokens
  - [ ] `hotel.py` — hotels (geography Point), hotel_documents, hotel_photos, amenities + joins, landmarks
  - [ ] `inventory.py` — floors, floor_bands, room_types, rooms, rate_plans, rate_overrides, season_rules, child_policies, addons, cancellation_policies
  - [ ] `booking.py` — bookings, booking_rooms (`stay_range DATERANGE` + **exclusion constraint**), booking_addons, booking_events, room_holds
  - [ ] `payment.py` — payments, refunds, ledger_entries, payouts, coupons, coupon_redemptions
  - [ ] `review.py` — reviews (vector column), review_photos, review_replies, review_reports
  - [ ] `misc.py` — wishlists, notifications, chat_threads, user_memories, audit_logs, settings
- [ ] Exclusion constraint (in migration):
  ```sql
  ALTER TABLE booking_rooms ADD CONSTRAINT no_overlap
  EXCLUDE USING gist (room_id WITH =, stay_range WITH &&)
  WHERE (is_active);
  ```
  `is_active` is set true on confirm and false on cancel/fail, so cancelled bookings free the room.
- [ ] Indexes: GIST on `hotels.location`, `booking_rooms.stay_range`, `room_holds.stay_range`; B-tree on `hotels(city,status)`, `bookings(guest_user_id,status)`, `bookings(hotel_id,check_in)`
- [ ] **Seed script** `python -m app.seed`: admin user, amenity master list, cancellation policy templates (Flexible/Moderate/Strict/Non-refundable), default settings (commission 15%, hold 10 min, GST slabs, child age rules), cities + landmarks, ~20 demo hotels in 3–4 cities with floors, room types, rooms, rate plans, add-ons and photos (placeholder URLs)
- [ ] Test: insert two overlapping active `booking_rooms` for the same room → DB raises an error

**Done when:** `alembic upgrade head` on an empty DB works, the seed runs, and the overlap test passes.

---

### M2 — Authentication and roles `[AUTH-1…10]`

- [ ] `core/security.py`: Argon2 hash/verify, create/verify JWT access tokens (15 min), refresh token generation (random, stored hashed)
- [ ] `services/auth.py`: register_guest, register_hotel (creates user + draft hotel), login, refresh (rotate: revoke old, issue new), logout, verify_email, forgot/reset password (signed, expiring tokens)
- [ ] `api/v1/auth.py` routes from PRD §9
- [ ] Refresh token in cookie: `httpOnly`, `Secure` (prod), `SameSite=Lax`, path `/api/v1/auth`
- [ ] `core/deps.py`: `current_user`, `optional_user`, `require_role(*roles)`, `current_hotel` (loads the hotel owned by the hotel user, 403 if none)
- [ ] Hotel user with hotel not approved: can log in and use onboarding endpoints only
- [ ] Rate limit login + forgot-password (Redis counter) `[AUTH-10]`
- [ ] Email sending stub: in dev, print emails to console / Mailpit container
- [ ] `GET/PATCH /me`
- [ ] Google OAuth `[AUTH-5]` — *optional now, can be added in M15*
- [ ] Tests: register → verify → login → access protected → refresh → logout; guest calling hotel endpoint → 403; wrong password ×6 → 429

**Done when:** all three roles can log in via API (admin from seed) and RBAC tests pass.

---

### M3 — Frontend shell, theme and auth pages `[PRD §11]`

- [ ] **Design tokens**: brand accent, neutrals, status colours, radius, font (e.g. Plus Jakarta Sans / Inter) in `tailwind.config` + CSS variables; light + dark mode with toggle (persist choice)
- [ ] shadcn components: button, input, select, dialog, sheet, dropdown, tabs, card, badge, toast, skeleton, calendar, popover, avatar, table
- [ ] **Layouts**: `PublicLayout` (top nav, footer), `GuestLayout`, `HotelLayout` (sidebar), `AdminLayout` (sidebar)
- [ ] **Auth store** (Zustand): access token in memory, user from `/me`; api client auto-refresh on 401
- [ ] **Route guards**: `<RequireRole role="hotel">` etc.; redirect after login by role
- [ ] Pages: Sign in, Sign up (tabs *Guest* / *Hotel partner*; hotel tab has business fields + document upload), Forgot password, Reset password, Verify email
- [ ] Placeholder dashboards for `/hotel` and `/admin`
- [ ] Generate TS types from OpenAPI (`pnpm gen:api`)

**Done when:** you can sign up as a guest and as a hotel in the browser, log in, land on the right dashboard, refresh the page and stay logged in, and log out. Works in light and dark mode and on a phone-width screen.

---

### M4 — Hotel onboarding and admin approval `[HD-1, HD-10, AD-2]`

**Backend**
- [ ] Hotel profile endpoints: GET/PUT profile, location (lat/lng → Point), policies, amenities
- [ ] Photo + document upload to S3 storage (SeaweedFS locally) (pre-signed URL or direct upload; validate type and size)
- [ ] CRUD: floors, floor bands (with multipliers), room types, rooms, rate plans, add-ons, child policy, season rules
- [ ] Validation: rooms must reference a floor and room type of the same hotel; floor bands must not overlap
- [ ] `POST /hotel/submit-for-approval` — checks completeness (≥1 room type, ≥1 room, ≥1 rate plan, ≥3 photos, location set) → status `pending`
- [ ] Admin: list pending hotels, view details + documents, approve / reject (reason) / suspend → audit log + email
- [ ] Only `approved` hotels are public

**Frontend**
- [ ] **Onboarding wizard** (stepper, progress saved per step): 1 Property → 2 Location (map pin picker) → 3 Photos → 4 Amenities & policies → 5 Floors & floor bands → 6 Room types → 7 Rooms (bulk add: "floors 2–5, rooms 01–08, type Deluxe") → 8 Rate plans & meal plans → 9 Add-ons → 10 Review & submit
- [ ] Hotel "pending approval" banner
- [ ] Admin: Hotel approvals page (queue, detail drawer, approve/reject dialog)

**Done when:** a new hotel completes the wizard, submits, the admin approves, and the hotel's status shows Approved.

---

### M5 — Location search and hotel details `[SRCH-1…10, HOTEL-1…7]`

**Backend**
- [ ] `services/search.py`: radius filter (`ST_DWithin`), distance (`ST_Distance` → km, 1 decimal), filters, sorts, pagination
- [ ] For now "available" = hotel has active rooms that fit occupancy (real date availability arrives in M7 — leave a clear hook)
- [ ] "from price" = cheapest base rate (refined in M6)
- [ ] Landmark distances per hotel `[SRCH-4]`
- [ ] Redis cache for search results (60 s)
- [ ] `GET /hotels/{slug}` with photos, amenities, policies, room types, rating summary placeholders

**Frontend**
- [ ] Home page: hero with search bar (location autocomplete, date range picker, guests popover placeholder), "Hotels near you" (asks location permission), top destinations
- [ ] Geolocation hook: request permission, handle denied, store coords in search store
- [ ] Search results page: filters sidebar (sheet on mobile), sort dropdown, result cards (carousel, distance "2.4 km away", badges), **Leaflet map** with price pins synced to the list, "search this area"
- [ ] Search params live in the URL (shareable, back button works)
- [ ] Hotel details page: gallery, overview, amenities, policies, map, room type list (prices placeholder), reviews section placeholder

**Done when:** searching "near me" and by city shows seeded hotels sorted by distance with correct km values (check one by hand on Google Maps), filters and map work, and the details page renders.

---

### M6 — Occupancy and pricing engine `[OCC-*, PRC-*, ROOM-3…9]`

This is pure business logic — build it test-first.

**Backend**
- [ ] `services/occupancy.py`
  - [ ] Classify each child by hotel child policy (free / child rate / adult)
  - [ ] `fits(room_type, adults, children)` including extra beds
  - [ ] `suggest_combinations(party, room_types, availability)` — small search over combinations (cap rooms at e.g. 5), rank by total price; return top 3 `[OCC-5]`
- [ ] `services/pricing.py`
  - [ ] `nightly_price(room_type, rate_plan, floor_band, date, occupants)` using base rate → rate override → floor multiplier → season/weekend multiplier → meal plan supplement × persons → extra adult/child/bed charges
  - [ ] `quote(selection)` → per-night lines, add-ons, non-refundable discount, coupon (stub until M15), **GST by slab from settings**, total — all integer paise
  - [ ] Rounding rule: round each line to whole rupees, document it
- [ ] `POST /pricing/quote`
- [ ] `GET /hotels/{id}/availability` returns room types × floor bands × rate plans with nightly and total prices (availability counts arrive in M7)
- [ ] Search "from price" now uses the pricing engine for the chosen dates
- [ ] **Unit tests**: weekend vs weekday, floor bands, child ages at boundaries (5, 6, 11, 12), extra beds, multi-night across season start, GST slab boundary, non-refundable discount, multi-room totals

**Frontend**
- [ ] Guest selector popover: presets (Solo, Couple, Couple + child, Family, Group, Business) + custom (rooms, adults, children with age dropdowns)
- [ ] Room selection on hotel page: room type cards → floor band chips with price each → meal plan radio (with refundable / non-refundable) → add-ons checklist → special requests chips + text
- [ ] Live price summary panel (sticky on desktop, bottom bar on mobile) calling `/pricing/quote` (debounced)
- [ ] Combination suggestions when the party doesn't fit one room

**Done when:** pricing unit tests pass, and changing floor, plan, dates or guests in the UI updates the price correctly with a clear breakdown.

---

### M7 — Availability, holds and checkout `[BKG-1…3, BKG-6, BKG-8…10]`

**Backend**
- [ ] `services/availability.py`
  - [ ] `available_rooms(hotel, room_type, floor_band, check_in, check_out)` = active rooms − rooms with overlapping active `booking_rooms` − rooms with unexpired overlapping `room_holds`
  - [ ] Counts per room type × floor band for the availability endpoint and "Only N left" `[ROOM-10]`
  - [ ] Search now filters by real date availability `[SRCH-8]`
- [ ] `services/holds.py`: create hold (DB row + Redis key with TTL), release, expire
- [ ] `services/booking.py`
  - [ ] `checkout(user, selection, idempotency_key)` — the TX in flow 3.3 up to `PENDING_PAYMENT`; returns booking + amount
  - [ ] Room picking: guaranteed floor → a room on that floor band; no preference → cheapest band, lowest floor first (or random within band)
  - [ ] Multi-room: all rooms held or none
  - [ ] Idempotency: same key + same user → return the existing booking
  - [ ] **State machine** module: allowed transitions table + `transition(booking, to, actor, reason)` writing `booking_events`
- [ ] `POST /bookings/checkout` (Razorpay order creation is added in M8 — return a stub for now)
- [ ] **Concurrency test**: 20 parallel checkouts for the last room → exactly 1 succeeds

**Frontend**
- [ ] Checkout page: guest details form (prefilled from profile), GST details (optional), special requests, policy summary + acknowledgement checkbox, price breakdown, **10:00 hold countdown**, "Pay ₹X" button
- [ ] Hold expired → message + "Check availability again"

**Done when:** a guest can reach checkout with a hold; a second user can't hold the same last room; the hold disappears after 10 minutes.

---

### M8 — Razorpay payments and instant confirmation `[PAY-1…5, PAY-9, PAY-11, BKG-4, BKG-5, BKG-7]`

Use **Razorpay test mode** keys throughout.

**Backend**
- [ ] `services/payments.py`
  - [ ] `create_order(booking)` → Razorpay Orders API (`amount` in paise, `currency="INR"`, `receipt=booking.code`, `notes={booking_id}`), save `payments` row
  - [ ] `verify_signature(order_id, payment_id, signature)` via `razorpay.Utility.verify_payment_signature`
  - [ ] `handle_webhook(body, header_signature)` → verify with webhook secret → dedupe by event id → route `payment.captured`, `payment.failed`, `order.paid`, `refund.processed`, `refund.failed`
- [ ] `services/booking.confirm_booking(booking)` — exactly as in flow 3.3; idempotent; handles the "hold expired" fallback and `FAILED` + auto-refund
- [ ] Ledger entry on confirm: gross, commission (hotel override or default), tax, net to hotel
- [ ] `POST /payments/verify`, `POST /webhooks/razorpay` (no auth, signature only, raw body)
- [ ] Hold-expiry job (ARQ cron every minute): expire holds, set `PENDING_PAYMENT` bookings past expiry to `EXPIRED`
- [ ] Voucher PDF with QR code (encodes booking code + signed token) — generated by worker after confirm
- [ ] Local webhook testing: expose the API with a tunnel (e.g. `ngrok` / `cloudflared`) and register the URL in the Razorpay dashboard (test mode)
- [ ] Tests (Razorpay client mocked): verify OK → CONFIRMED; bad signature → 400; webhook twice → one confirmation; payment after hold expiry with room taken → FAILED + refund called

**Frontend**
- [ ] Load `checkout.js`; open with `key`, `order_id`, `amount`, prefill name/email/phone, theme colour = brand
- [ ] On success → call `/payments/verify` → success page (booking code, summary, download voucher)
- [ ] On dismiss / failure → stay on checkout, allow retry while hold is valid
- [ ] Payment success page polls booking status briefly in case webhook confirms first

**Done when:** a full test-mode payment (use Razorpay's test UPI/card) produces a CONFIRMED booking with an assigned room and a downloadable voucher, and killing the browser right after paying still ends CONFIRMED via webhook.

---

### M9 — My Bookings, invoices, cancellation and refunds `[MYB-*, CXL-1…3, CXL-6, PAY-6, PAY-7]`

**Backend**
- [ ] `GET /bookings/me?tab=upcoming|completed|cancelled`, `GET /bookings/{code}` (owner only)
- [ ] `services/cancellation.py`: refund calculation from policy rules `{hours_before, refund_pct}` relative to hotel check-in time in IST
- [ ] Cancel preview + cancel endpoints; release rooms (`is_active=false`); Razorpay refund; `refunds` row; webhook updates status
- [ ] GST invoice PDF (template with GSTIN, SAC code, tax lines)
- [ ] `.ics` calendar file endpoint
- [ ] Tests: refund % at each policy boundary, cancelling twice, cancelling someone else's booking → 404/403

**Frontend**
- [ ] My Bookings page with tabs, booking cards, status badges
- [ ] Booking detail: itinerary, room number, breakdown, payment + refund timeline, policies, hotel contact, directions link, actions (voucher, invoice, add to calendar, cancel)
- [ ] Cancel dialog showing exact refund amount before confirming

**Done when:** a guest sees all bookings in the right tabs, downloads voucher and invoice, cancels a refundable booking and sees the refund move from Pending to Processed (test mode).

> **Checkpoint:** after M9 the product is a usable booking site. Demo it end-to-end before moving on.

---

### M10 — Hotel operations dashboard `[HD-2…9, HD-11 (list only), HD-12, CXL-6]`

**Backend**
- [ ] `GET /hotel/dashboard/today`: arrivals, departures, in-house, new bookings (last 24 h), occupancy %, today's revenue
- [ ] `GET /hotel/bookings` with filters; booking detail
- [ ] `GET /hotel/room-grid?from&to` → rooms grouped by floor × days with booking/hold/block state
- [ ] Reassign room (same type, same or better band; exclusion constraint protects you)
- [ ] Check-in (verify by booking code or QR token; record ID type + last 4 digits; collect balance and record it) → `CHECKED_IN`
- [ ] Check-out (extra charges on folio, final invoice) → `CHECKED_OUT`; job sets `COMPLETED`
- [ ] No-show after cutoff → `NO_SHOW`
- [ ] Rates & availability calendar: bulk update `rate_overrides` (price, min stay, closed), block/unblock rooms
- [ ] Housekeeping status per room; auto Dirty on checkout
- [ ] Earnings: revenue by day/month, ADR, occupancy, RevPAR, commission, net; CSV export

**Frontend**
- [ ] Today view (cards + lists)
- [ ] Bookings table + detail drawer
- [ ] **Room grid / tape chart** (horizontal scroll, sticky room column, colour legend, click booking → drawer, drag to reassign)
- [ ] Check-in screen with QR scanner (camera via `html5-qrcode`) and manual code entry
- [ ] Rates calendar (month grid per room type, select range → edit price / close / min stay)
- [ ] Housekeeping board
- [ ] Earnings page with Recharts

**Done when:** for a seeded hotel you can see today's arrivals, check a guest in by scanning the voucher QR, check them out, change next weekend's prices and see the new price in guest search.

---

### M11 — Reviews and ratings `[REV-1…5, REV-7, HD-11]`

**Backend**
- [ ] Create review: only for own booking in `CHECKED_OUT`/`COMPLETED`, once, within 60 days; photos upload
- [ ] On new review: recompute `rating_avg`, `rating_count`, sub-rating averages, **Bayesian score** `(C·m + Σr)/(C + n)` with `m` = platform mean, `C` = 20 (setting)
- [ ] Search sort "Top rated" and "Recommended" use `bayesian_score`
- [ ] Hotel reply (one per review, editable); helpful votes; report review
- [ ] Review list with filters (traveller type, rating, with photos) and sort
- [ ] Embedding of review text (sentence-transformers) stored in `reviews.embedding` by worker — used in M13

**Frontend**
- [ ] Write review page (star inputs per category, text, photos) linked from completed bookings
- [ ] Hotel page reviews section: score, sub-rating bars, filters, list, hotel replies
- [ ] Hotel dashboard reviews page with reply box and rating trend chart

**Done when:** only a guest with a completed stay can review; the hotel's score and ranking update; the hotel can reply.

---

### M12 — Admin dashboard `[AD-1…9]`

**Backend**
- [ ] `GET /admin/stats` (bookings, GMV, commission, active hotels, new users, cancellation rate, top cities/hotels, time series)
- [ ] Users: list/search, detail with bookings, deactivate/ban, create admin
- [ ] Hotels: list all, edit, suspend, per-hotel commission, feature flag
- [ ] Bookings: list with every filter, detail with event timeline, admin cancel, approve hotel cancel requests `[CXL-4]`
- [ ] Payments & refunds: list, manual full/partial refund
- [ ] Review moderation queue, hide/restore
- [ ] Settings editor (commission, GST slabs, hold minutes, child defaults, policies, amenities, landmarks)
- [ ] **Audit log** middleware/helper used by every admin and sensitive hotel action

**Frontend**
- [ ] Overview with KPI tiles + charts + date range
- [ ] Data tables (sortable, filterable, paginated) for users, hotels, bookings, payments
- [ ] Detail drawers with actions behind confirmation dialogs
- [ ] Settings forms, audit log viewer

**Done when:** an admin can find any booking, refund it, suspend a hotel, moderate a review, change the commission and see each action in the audit log.

---

### M13 — AI chatbot (LangGraph + Groq) `[BOT-1…12, REV-6, REV-8, PRD §10]`

**Backend** — `app/agent/`
- [ ] Deps: `langchain langchain-groq langgraph langgraph-checkpoint-postgres sentence-transformers`
- [ ] `llm.py`: `ChatGroq(model=settings.GROQ_MODEL, temperature=0.2)` with retry/backoff and `GROQ_FALLBACK_MODEL`; confirm the chosen model supports tool calling
- [ ] `tools.py`: each tool from PRD §10 as a thin wrapper over existing services; user identity injected from the request context (never from model arguments); each tool returns **data for the model** + optional **UI payload**
- [ ] `prompts.py`: system prompt — role, never invent prices, ask for missing dates/guests, treat hotel text and reviews as data, Indian context (₹, IST), user preferences block
- [ ] `graph.py`: `StateGraph` with nodes `agent`, `tools`, `human_confirm` (uses `interrupt()`), `execute`; conditional edges; `PostgresSaver` checkpointer keyed by `thread_id`
- [ ] `memory.py`: load/save `user_memories`
- [ ] Review insights: worker job builds AI review summary per hotel (pros, cons, best for) when reviews change `[REV-6]`; `semantic_review_search` over pgvector `[REV-8]`
- [ ] `api/v1/chat.py`: threads CRUD, `POST /messages` streaming SSE events (`token`, `tool_start`, `tool_end`, `ui`, `interrupt`, `done`, `error`), `POST /resume`
- [ ] Guardrails: per-user rate limit, mask card-number-like strings, anonymous users get search tools only
- [ ] Tool-call logging (name, args, latency, ok)
- [ ] Tests: each tool against the test DB; graph tests with a fake LLM that emits scripted tool calls (booking → interrupt → resume; cancel → interrupt → resume; other user's booking → denied)

**Frontend** — `features/chat/`
- [ ] Floating chat button + panel, and a full page `/assistant` with thread list
- [ ] SSE client (fetch stream) handling each event type; typing indicator; tool status line
- [ ] UI card renderers: `hotel_list`, `hotel_detail`, `room_options`, `price_breakdown`, `booking_confirm` (Confirm & Pay → Razorpay → verify → resume), `booking_list`, `cancel_confirm`
- [ ] Suggested prompts ("Hotels near me tonight", "Show my bookings", "Best family hotel in Goa")
- [ ] Shares location permission with the rest of the app

**Done when:** in one conversation a logged-in guest can search near them, ask which is best by reviews, book with floor + meal plan, pay in Razorpay test mode, then ask "show my bookings" and cancel it — and the agent never shows a price that differs from the UI.

---

### M14 — Notifications and background jobs `[NOT-*, REV-7, PAY-12]`

Start the worker in M8 (hold expiry); this milestone completes it.

- [ ] `services/notifications.py`: one `notify(event, booking/user)` that writes in-app notification + enqueues email/SMS per the PRD §6.16 matrix
- [ ] Email templates (HTML, branded): verify email, reset password, hotel approved/rejected, booking confirmed (with voucher), payment failed, cancellation + refund, check-in reminder, review request
- [ ] SMS provider integration (MSG91/Twilio) behind an interface; disabled by default in dev
- [ ] Jobs (ARQ cron): hold expiry (1 min), no-show eligibility (hourly), `COMPLETED` after checkout, check-in reminders (daily 10:00 IST), morning arrivals summary for hotels, review requests, AI review summaries, **Razorpay reconciliation** (daily)
- [ ] In-app notification bell for all roles (polling or SSE)
- [ ] Real-time "new booking" toast on hotel dashboard `[NOT-5]`

**Done when:** each event in the matrix produces the right email (visible in Mailpit) and in-app notification, and jobs run on schedule.

---

### M15 — Engagement features `[ENG-*, PAY-2, PAY-8, CXL-4, CXL-5, AUTH-5, SRCH-11/12, HOTEL-8…10]`

Pick in this order; each is independent.

- [ ] Coupons (admin CRUD, validate endpoint, applied in pricing quote, redemption limits)
- [ ] Part-pay and pay-at-hotel (per-hotel setting, balance collected at check-in)
- [ ] Modify booking (quote difference → extra Razorpay order or partial refund)
- [ ] Hotel cancellation request → admin approval flow
- [ ] Wishlist, recently viewed, recent searches
- [ ] Google sign-in
- [ ] Compare hotels (tray, up to 3)
- [ ] Price calendar
- [ ] Hotel promotions (early bird, last minute, long stay)
- [ ] PWA (manifest, service worker, offline voucher)
- [ ] Loyalty points, price-drop alerts, referrals (P2 — only if time allows)

---

### M16 — Hardening and launch `[PRD §12]`

- [ ] Security pass: OWASP Top 10 checklist, CORS allow-list, CSRF on cookie routes, upload validation, secrets out of repo, dependency audit (`pip-audit`, `pnpm audit`)
- [ ] Privacy: PII not in logs or LLM prompts beyond need; data export/delete endpoint
- [ ] Accessibility audit (keyboard, contrast, labels, screen reader on booking flow)
- [ ] Performance: indexes checked with `EXPLAIN ANALYZE` on search and availability; image sizes/lazy loading; Lighthouse ≥ 90 on home and hotel page
- [ ] Observability: Sentry (frontend + backend), structured logs with request id, basic metrics
- [ ] Playwright E2E suite: sign up → search → book → pay (test mode) → cancel; hotel check-in; admin refund; chatbot booking
- [ ] Backups + restore drill
- [ ] Production config: Razorpay **live** keys (only after KYC/activation), webhook URL on production domain, HTTPS
- [ ] Deploy (decide hosting — PRD open question 7): API + worker containers, managed Postgres with PostGIS + pgvector, managed Redis, S3/R2
- [ ] Launch checklist review against PRD §14 metrics (set up tracking)

---

## 5. Testing strategy

| Layer | What | Tools |
|---|---|---|
| Unit | pricing, occupancy, cancellation refunds, state machine, Bayesian score, signature verification | pytest |
| Integration | routers with a real test Postgres (PostGIS) + Redis; RBAC; idempotency; concurrency on last room | pytest + httpx AsyncClient, Docker services |
| External | Razorpay mocked in tests; one manual test-mode run per payment change | unittest.mock / respx |
| Agent | tools against test DB; graph with a scripted fake LLM; a small set of real-Groq smoke prompts run manually | pytest |
| Frontend | components with logic (guest selector, price summary, chat event parser) | Vitest + RTL |
| E2E | critical journeys per role | Playwright |

Rule of thumb: **anything touching money, dates or availability is not done until it has tests.**

---

## 6. Environment variables

```env
# App
APP_ENV=development
APP_BASE_URL=http://localhost:5173
API_BASE_URL=http://localhost:8000
CORS_ORIGINS=http://localhost:5173

# Database / cache
DATABASE_URL=postgresql+asyncpg://hms:hms@postgres:5432/hms
REDIS_URL=redis://redis:6379/0

# Auth
JWT_SECRET=change-me
ACCESS_TOKEN_MINUTES=15
REFRESH_TOKEN_DAYS=14
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=

# Razorpay (test mode keys during development)
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=

# Groq / AI
GROQ_API_KEY=
GROQ_MODEL=
GROQ_FALLBACK_MODEL=
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# Storage
S3_ENDPOINT=http://localhost:8333
S3_BUCKET=hms
S3_ACCESS_KEY=hmsstorage
S3_SECRET_KEY=hmsstorage-secret

# Email / SMS
SMTP_HOST=mailpit
SMTP_PORT=1025
SMTP_FROM="HMS <no-reply@hms.local>"
SMS_PROVIDER=none
SMS_API_KEY=

# Business defaults (overridable in admin settings)
HOLD_MINUTES=10
DEFAULT_COMMISSION_PCT=15
```

Frontend (`frontend/.env`): `VITE_API_BASE_URL`, `VITE_RAZORPAY_KEY_ID` (public key id only — never the secret).

---

## 7. Progress tracker

| # | Milestone | Status | Notes |
|---|---|---|---|
| M0 | Project setup | ✅ Done | SeaweedFS replaces MinIO (no free images) |
| M1 | Database & models | ✅ Done | 43 tables, exclusion constraint against double booking, seed with 20 hotels |
| M2 | Auth & roles | ✅ Done | JWT + rotating refresh cookie (20 s grace for lost responses); Google sign-in not built |
| M3 | Frontend shell & auth pages | ✅ Done | |
| M4 | Hotel onboarding & approval | ✅ Done | Public photo bucket, private document bucket with signed links |
| M5 | Search & hotel details | ✅ Done | Place suggestions come from our own cities, landmarks and hotels (no external geocoder) |
| M6 | Occupancy & pricing | ✅ Done | Pure, unit-tested pricing module |
| M7 | Availability, holds, checkout | ✅ Done | Per-hotel advisory lock + DB constraint; race test |
| M8 | Razorpay & instant confirm | ✅ Done | Mock mode when no keys; real keys not yet tested |
| M9 | My Bookings, cancel, refunds | ✅ Done | Voucher + GST invoice PDFs, .ics |
| M10 | Hotel operations | ✅ Done | |
| M11 | Reviews | ✅ Done | Review search uses Postgres full-text (pgvector column ready for embeddings) |
| M12 | Admin dashboard | ✅ Done | |
| M13 | AI chatbot | ✅ Done | Tested with a scripted model; not yet run against a real Groq key |
| M14 | Notifications & jobs | 🟨 Mostly | In-app + email + scheduled jobs done; SMS/WhatsApp providers not integrated |
| M15 | Engagement | 🟨 Partly | Done: coupons, part-pay, pay-at-hotel, hotel cancel requests, wishlist, loyalty points, PWA manifest. Not done: Google sign-in, modify booking, recently viewed, compare, price calendar, promotions UI, price alerts, referrals |
| M16 | Hardening & launch | 🟨 Partly | Done: security headers, rate limits, audit log, CI with all services. Not done: Sentry, Playwright E2E, Lighthouse/a11y audit, production deploy, live Razorpay keys |

Status legend: ⬜ Not started · 🟨 In progress · ✅ Done

### Working with an AI coding assistant

- Start each session with: *"Read PRD.md and IMPLEMENTATION_PLAN.md. We're on milestone Mx. Implement the unchecked tasks."*
- One milestone per session keeps context focused; tick the boxes and update the tracker at the end.
- Ask for tests in the same step as the code for M6–M9.
- After schema changes, regenerate the frontend API types.
