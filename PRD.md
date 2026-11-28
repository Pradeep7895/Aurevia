# Product Requirements Document — Hotel Booking & Management System (HMS)

| | |
|---|---|
| **Working title** | HMS (Hotel Booking & Management System) |
| **Version** | 1.0 (draft) |
| **Date** | 22 November 2026 |
| **Status** | Ready for build — Phase 1 |
| **Platform** | Responsive web app (desktop + mobile), installable as PWA |
| **Primary market** | India (INR, Razorpay, GST) |

---

## Table of contents

1. [Overview](#1-overview)
2. [Goals and non-goals](#2-goals-and-non-goals)
3. [Users and roles](#3-users-and-roles)
4. [Key decisions](#4-key-decisions)
5. [Tech stack](#5-tech-stack)
6. [Functional requirements](#6-functional-requirements)
   - 6.1 Authentication & accounts
   - 6.2 Location-based hotel search
   - 6.3 Hotel details page
   - 6.4 Room types, floors, meal plans & add-ons
   - 6.5 Guest & occupancy selection
   - 6.6 Pricing engine
   - 6.7 Availability & booking (instant confirmation)
   - 6.8 Payments (Razorpay)
   - 6.9 Cancellation, modification & refunds
   - 6.10 My Bookings (guest)
   - 6.11 Ratings & reviews
   - 6.12 AI chatbot (LangGraph + Groq)
   - 6.13 Guest dashboard
   - 6.14 Hotel dashboard
   - 6.15 Admin dashboard
   - 6.16 Notifications
   - 6.17 Engagement features
7. [Booking lifecycle (state machine)](#7-booking-lifecycle-state-machine)
8. [Data model](#8-data-model)
9. [API outline](#9-api-outline)
10. [AI agent design](#10-ai-agent-design)
11. [UI/UX requirements](#11-uiux-requirements)
12. [Non-functional requirements](#12-non-functional-requirements)
13. [Release plan](#13-release-plan)
14. [Success metrics](#14-success-metrics)
15. [Risks and mitigations](#15-risks-and-mitigations)
16. [Open questions and assumptions](#16-open-questions-and-assumptions)

---

## 1. Overview

HMS is a hotel booking platform with three sides:

- **Guests** find hotels near them or in any location, see how far each hotel is, compare room types, floors, meal plans and prices, read verified reviews, and book and pay online. They can also do all of this by talking to an **AI booking assistant**.
- **Hotels** list their property, manage rooms, floors, prices and availability, receive instantly confirmed bookings, check guests in and out, reply to reviews and track earnings.
- **Admins** approve hotels, manage users, bookings, refunds, reviews, coupons and commission, and see platform-wide analytics.

### Problem

Guests compare hotels across many apps with inconsistent pricing, unclear room differences, unverifiable reviews and no control over things like floor or meal plan. Small and mid-size hotels lack a simple tool to manage inventory and online bookings.

### Solution

One platform with transparent floor-wise and plan-wise pricing, occupancy-aware room suggestions, verified-stay reviews, instant confirmation, and a conversational assistant that can search, recommend and book.

---

## 2. Goals and non-goals

### Goals

1. Let a guest find and book a suitable hotel in **under 3 minutes** (UI) or **under 5 messages** (chatbot).
2. **Zero double bookings** — enforced at the database level.
3. **Instant confirmation** whenever the room is available and payment succeeds.
4. Trustworthy ratings: **only guests with a completed stay can review**.
5. Give hotels a usable daily operations dashboard (arrivals, departures, room grid, check-in).
6. Give admins full visibility and control of the platform.

### Non-goals (v1)

- Native iOS/Android apps (PWA covers mobile).
- Channel manager sync with other OTAs (Booking.com, MakeMyTrip) — future.
- Request-to-book / manual hotel approval of bookings (all bookings are instant).
- Flights, trains, cabs, packages.
- Multi-currency and multi-language (INR + English in v1; architecture should allow adding later).

---

## 3. Users and roles

| Role | Who | Can do |
|---|---|---|
| **Guest (user)** | Traveller | Search, view, book, pay, cancel, modify, review, wishlist, chat with AI, view all own bookings |
| **Hotel** | Hotel owner / manager | Manage own property, rooms, floors, rates, availability; view and operate own bookings; check-in/out; reply to reviews; view earnings |
| **Admin** | Platform operator | View and manage everything: users, hotels, bookings, payments, refunds, reviews, coupons, commission, settings, analytics |

### Personas

- **Riya, solo business traveller** — wants a hotel near the client's office, breakfast included, high floor, quiet room, GST invoice.
- **Arjun & Meera, couple** — want a couple-friendly hotel with a good rating, sea view, a decoration add-on for an anniversary.
- **The Sharma family** — 2 adults, 2 children (4 and 9). Need the right room combination and clear child pricing.
- **Hotel Sunrise (hotel role)** — 40-room hotel; front desk needs today's arrivals and a quick check-in.
- **Platform admin** — approves new hotels, resolves disputes, issues manual refunds.

### Future (not v1)

Hotel staff sub-roles under one hotel: **Owner**, **Manager**, **Front Desk**, **Housekeeping**. Design the permission model so this can be added without schema rewrite.

---

## 4. Key decisions

| Topic | Decision |
|---|---|
| Payment gateway | **Razorpay** (UPI, cards, netbanking, wallets). Test mode during development. |
| LLM provider | **Groq** via `langchain-groq` (`ChatGroq`). Model name configurable through `GROQ_MODEL` env var; must support tool calling. |
| Booking confirmation | **Instant confirm** if the room is available and payment is captured. No manual hotel approval. |
| Agent framework | **LangChain + LangGraph** with Postgres checkpointer. |
| Backend | **Python FastAPI** |
| Frontend | **React + Tailwind CSS**, modern stylish theme, light + dark mode |
| Currency / tax | INR; GST slabs admin-configurable |

---

## 5. Tech stack

### Backend

| Concern | Choice |
|---|---|
| API framework | FastAPI (async), Pydantic v2 |
| ORM / migrations | SQLAlchemy 2.x (async) + Alembic |
| Database | PostgreSQL 16 + **PostGIS** (geo distance) + **pgvector** (semantic search over reviews/policies) |
| Cache / locks | Redis (room holds with TTL, rate limiting, caching search results) |
| Background jobs | Celery or ARQ (emails/SMS, hold expiry cleanup, payout runs, review-request reminders, no-show marking) |
| Auth | JWT access token (short-lived) + refresh token in httpOnly cookie; Argon2 password hashing; Google OAuth |
| Payments | Razorpay Python SDK — Orders, Checkout, Payments, Refunds, Webhooks; Razorpay Route for hotel payouts (later phase) |
| AI | LangChain, LangGraph, `langchain-groq`; local embeddings (e.g. `sentence-transformers` small model) since Groq does not provide an embeddings API |
| File storage | S3-compatible storage (AWS S3 / Cloudflare R2 in production, SeaweedFS locally) for hotel, room and review photos |
| PDF | WeasyPrint or ReportLab for invoices and vouchers; `qrcode` for QR on vouchers |
| Email / SMS | SMTP or Resend/SendGrid for email; MSG91/Twilio for SMS; WhatsApp Business API (later) |
| Testing | pytest, pytest-asyncio, httpx test client, factory fixtures |
| Packaging | Docker + Docker Compose (api, worker, postgres, redis, storage, mailpit, frontend) |

### Frontend

| Concern | Choice |
|---|---|
| Build | Vite + React 19 + TypeScript |
| Styling | Tailwind CSS + **shadcn/ui** (Radix primitives) |
| Server state | TanStack Query |
| Client state | Zustand (auth session, search params, booking draft) |
| Forms | React Hook Form + Zod |
| Routing | React Router |
| Maps | Leaflet + React-Leaflet + OpenStreetMap tiles; Nominatim (or Google Places) for geocoding/autocomplete |
| Charts | Recharts |
| Animation | Framer Motion (subtle, purposeful) |
| Dates | date-fns + a range date picker |
| Payments | Razorpay Checkout.js |
| Chat streaming | Server-Sent Events (EventSource / fetch streaming) |
| Testing | Vitest + React Testing Library; Playwright for end-to-end |

---

## 6. Functional requirements

Priority: **P0** = must have for launch, **P1** = should have, **P2** = later.

### 6.1 Authentication & accounts

| ID | Requirement | Priority |
|---|---|---|
| AUTH-1 | Separate **Sign up** page with role choice: *Guest* or *Hotel partner*. Admin cannot be chosen publicly. | P0 |
| AUTH-2 | Guest sign-up: name, email, phone, password. Account active immediately after email verification. | P0 |
| AUTH-3 | Hotel sign-up: owner name, email, phone, password, **business details** (hotel name, address, GSTIN, licence/registration number, documents upload). Account status = `PENDING_APPROVAL` until an admin approves. | P0 |
| AUTH-4 | **Sign in** page with email + password; redirects to the role's dashboard. | P0 |
| AUTH-5 | **Google sign-in** for guests. | P1 |
| AUTH-6 | Email verification link; forgot password / reset password via emailed token. | P0 |
| AUTH-7 | JWT access token (15 min) + rotating refresh token (7–30 days) stored in httpOnly, Secure, SameSite cookie. Logout revokes refresh token. | P0 |
| AUTH-8 | Role-based access control enforced on **every** backend endpoint via FastAPI dependencies (`require_role(...)`) and ownership checks (a hotel can only touch its own data; a guest only their own bookings). | P0 |
| AUTH-9 | Admin accounts created only by an existing admin or a seed script. | P0 |
| AUTH-10 | Login rate limiting (e.g. 5 failed attempts / 15 min per IP+email) and account lockout notice. | P0 |
| AUTH-11 | Profile page: edit name, phone, photo, saved guest details, travel preferences (preferred floor, meal plan, bed type). | P1 |
| AUTH-12 | Optional phone OTP login. | P2 |
| AUTH-13 | Account deletion request (data retention rules apply to bookings/invoices). | P1 |

### 6.2 Location-based hotel search

| ID | Requirement | Priority |
|---|---|---|
| SRCH-1 | Search bar: **location** (city / area / landmark with autocomplete), **check-in & check-out dates**, **guests & rooms** selector (see 6.5). | P0 |
| SRCH-2 | **"Near me"**: request browser geolocation permission; if granted, search around the user's coordinates. If denied, fall back to typed location. | P0 |
| SRCH-3 | Every result shows **distance from the user** (e.g. "2.4 km away") when the user's location is known, computed server-side with PostGIS. | P0 |
| SRCH-4 | Also show distance from the searched place (e.g. "1.1 km from MG Road") and from key landmarks stored per city (airport, railway station, city centre). | P1 |
| SRCH-5 | **List + map view** side by side on desktop; toggle on mobile. Map pins show price; clicking a pin highlights the card. "Search this area" when the map is moved. | P0 |
| SRCH-6 | Filters: price range, star category, guest rating (3.5+, 4+, 4.5+), distance radius, property type (hotel, resort, homestay, hostel), amenities (Wi-Fi, parking, pool, gym, AC, restaurant, spa), meal plan, **free cancellation**, **couple-friendly**, pet-friendly, accessible, pay-at-hotel available. | P0 |
| SRCH-7 | Sort: distance, price low→high, price high→low, rating, popularity (bookings in last 30 days), recommended (weighted score). | P0 |
| SRCH-8 | Only hotels with availability for the chosen dates and occupancy appear (or are shown greyed "Sold out" at the bottom). | P0 |
| SRCH-9 | Result card: photo carousel, name, star category, area, distance, rating + review count, top amenities, cheapest available price per night ("from ₹2,499"), badges (Free cancellation, Breakfast included, Couple-friendly, Only 2 rooms left). | P0 |
| SRCH-10 | Pagination or infinite scroll; search results cached briefly in Redis. | P0 |
| SRCH-11 | Recent searches and recently viewed hotels. | P1 |
| SRCH-12 | **Price calendar** — cheapest nightly price per date across a month for a hotel or city. | P2 |

### 6.3 Hotel details page

| ID | Requirement | Priority |
|---|---|---|
| HOTEL-1 | Gallery (hotel + room photos), name, star category, address, map, distance from user. | P0 |
| HOTEL-2 | Rating summary: overall score, review count, sub-rating bars, **AI-generated review summary** ("Guests love…", "Some mention…"). | P0 / P1 (AI) |
| HOTEL-3 | Amenities grouped (General, Room, Food, Wellness, Business, Accessibility). | P0 |
| HOTEL-4 | Policies: check-in/out times, ID requirements, couple policy, child policy, pet policy, cancellation policy, smoking. | P0 |
| HOTEL-5 | Room selection section (6.4) with live price for chosen dates and guests. | P0 |
| HOTEL-6 | Nearby places with distances. | P1 |
| HOTEL-7 | Reviews list with filters (traveller type, rating, with photos) and sort (recent, helpful). | P0 |
| HOTEL-8 | Wishlist (heart) and share buttons. | P1 |
| HOTEL-9 | "Ask about this hotel" — opens chatbot pre-scoped to this hotel. | P1 |
| HOTEL-10 | Compare (add to comparison tray, up to 3 hotels). | P2 |

### 6.4 Room types, floors, meal plans & add-ons

**Room type catalogue** (hotel picks which it offers and can rename):

| Room type | Typical capacity | Notes |
|---|---|---|
| Standard / Classic | 2 adults | Basic room |
| Superior | 2 adults + 1 child | Slightly larger / better view |
| Deluxe | 2 adults + 1 child | Most common mid-tier |
| Premium / Executive | 2 adults + 1 child | Work desk, lounge access possible |
| Family Room | 2 adults + 2 children or 4 adults | Extra beds / two double beds |
| Junior Suite | 2 adults + 2 children | Separate sitting area |
| Suite | 3–4 adults | Separate living room |
| Presidential Suite | 4+ adults | Top floor, premium services |
| Dormitory bed | 1 adult | Hostels |

| ID | Requirement | Priority |
|---|---|---|
| ROOM-1 | Each room type has: name, description, size (sq ft), bed type (King, Queen, Twin, Single), **max adults, max children, max total occupancy**, extra-bed allowed (Y/N + max), amenities, photos, base price. | P0 |
| ROOM-2 | Each **physical room** belongs to a room type and has: room number, **floor**, view (city / garden / pool / sea / none), smoking / non-smoking, accessible, status (Active / Maintenance / Blocked). | P0 |
| ROOM-3 | Room selection UI shows each room type as a card: photos, size, beds, capacity icons, amenities, and a **price table by floor band and meal plan**. | P0 |
| ROOM-4 | **Floor selection**: guest chooses a floor band (e.g. *Lower 1–3*, *Middle 4–7*, *Upper 8+*) or a specific floor, with the price for each shown. Only floors with available rooms of that type for all nights are selectable. | P0 |
| ROOM-5 | Floor choice options: **Guaranteed floor** (priced with floor premium, room assigned on that floor at booking time) or **No preference** (cheapest available, hotel assigns). | P0 |
| ROOM-6 | **Meal plans (rate plans)** per room type, each with its own price: Room Only (EP), Breakfast (CP), Breakfast + Lunch/Dinner (MAP), All Meals (AP). Food preference capture: veg / non-veg / Jain / vegan. | P0 |
| ROOM-7 | Each rate plan can be **Refundable** (with cancellation policy) or **Non-refundable** (cheaper, e.g. −10%). | P0 |
| ROOM-8 | **Add-on services** selectable per booking, priced per stay / per night / per person: airport pickup/drop, early check-in, late check-out, extra bed, baby cot, spa session, room decoration (anniversary/birthday), laundry package, parking, mini-bar package. | P0 |
| ROOM-9 | **Special requests** free text + quick chips: high floor, quiet room, near lift, twin beds, connecting rooms. Requests are not guaranteed unless priced. | P0 |
| ROOM-10 | Scarcity signal: "Only N left at this price" when availability ≤ 3. | P1 |
| ROOM-11 | Upgrade prompt: "Upgrade to Deluxe for ₹600 more per night". | P1 |

### 6.5 Guest & occupancy selection

| ID | Requirement | Priority |
|---|---|---|
| OCC-1 | Guest selector with **quick presets**: Solo (1 adult), Couple (2 adults, couple flag), Couple + child, Couple + 2 children, Family (custom), Friends / Group, Business traveller. | P0 |
| OCC-2 | Custom mode: number of **rooms**, and per room: **adults** (1–n) and **children** with **each child's age** (0–17). | P0 |
| OCC-3 | Child pricing rules per hotel (defaults): age 0–5 free (no extra bed), 6–11 child charge / extra bed charge, 12+ counted as adult. Hotel can override. | P0 |
| OCC-4 | Occupancy validation: a room type is shown only if the party fits its max adults / children / total (including extra beds). | P0 |
| OCC-5 | **Smart room combination suggestion**: when the party doesn't fit one room, suggest valid combinations with total price, e.g. 4 adults + 2 children → "2 × Deluxe — ₹9,800" or "1 × Family Suite — ₹8,900". | P0 |
| OCC-6 | Couple bookings: only show hotels flagged **couple-friendly** when the "Couple" preset is used and the filter is on; show the hotel's ID policy (e.g. local ID accepted / not accepted). | P0 |
| OCC-7 | Traveller type stored on booking (solo, couple, family, group, business) — used for review filtering and recommendations. | P1 |
| OCC-8 | Guest details at checkout: primary guest name, phone, email; optional names for other guests; GST details for business invoices. | P0 |

### 6.6 Pricing engine

**Nightly price for one room:**

```
nightly_price = base_rate(room_type, date)
              × floor_multiplier(floor_band)
              × season/weekday_multiplier(date)
              + meal_plan_supplement(per person × occupants)
              + extra_adult / child / extra_bed charges
```

**Booking total:**

```
subtotal   = Σ over nights and rooms (nightly_price)
           + Σ add-ons
           − non-refundable discount (if chosen)
           − coupon discount
taxes      = GST on room tariff (slab by per-night tariff) + GST on add-ons
total      = subtotal + taxes (+ convenience fee if configured)
```

| ID | Requirement | Priority |
|---|---|---|
| PRC-1 | Hotel sets base rate per room type; can override per date (rates calendar). | P0 |
| PRC-2 | **Floor bands & multipliers** per hotel, defaults: floors 1–3 = ×1.00, 4–7 = ×1.10, 8+ = ×1.20; view rooms may carry an extra premium. | P0 |
| PRC-3 | Weekend (Fri–Sat) and season multipliers; festival/blackout date overrides. | P0 |
| PRC-4 | Meal plan supplement per person per night. | P0 |
| PRC-5 | **GST slabs are admin-configurable** (tariff thresholds and rates) — do not hard-code. Seed with the current Indian GST rates for accommodation, verified at build time. | P0 |
| PRC-6 | Price shown everywhere = per night excl. taxes, with "+ ₹X taxes & fees"; checkout shows a full **price breakdown** by night, room, plan, add-ons, discounts, taxes. | P0 |
| PRC-7 | Price is **re-validated server-side** at checkout; client-sent prices are never trusted. | P0 |
| PRC-8 | Length-of-stay discounts (e.g. 7+ nights −10%) and minimum-stay rules. | P1 |
| PRC-9 | Dynamic pricing suggestions for hotels based on occupancy. | P2 |

### 6.7 Availability & booking (instant confirmation)

| ID | Requirement | Priority |
|---|---|---|
| BKG-1 | Availability is computed per **physical room per night**. A room is available if it is Active and has no overlapping confirmed booking or active hold. | P0 |
| BKG-2 | **Room hold**: when the guest clicks "Book" / reaches payment, the system creates a hold (Redis key with TTL + DB row with `expires_at`) for **10 minutes**. Countdown timer shown on checkout. | P0 |
| BKG-3 | **Double-booking prevention at DB level**: PostgreSQL exclusion constraint on `(room_id, daterange(check_in, check_out))` for active bookings (`btree_gist`). | P0 |
| BKG-4 | **Instant confirmation**: when Razorpay payment is captured (verified signature + webhook) and the hold is still valid → booking status becomes `CONFIRMED` immediately, room is assigned, voucher generated, guest and hotel notified. **No hotel approval step.** | P0 |
| BKG-5 | If the hold expired and the room was taken before payment confirmation, the system tries to assign another room of the same type and floor band at the same or lower price; if none, booking becomes `FAILED` and the payment is **auto-refunded** in full, guest notified. | P0 |
| BKG-6 | Room assignment: guaranteed-floor bookings get a specific room on that floor at confirmation; no-preference bookings get a room assigned at confirmation which the hotel can reassign (same type, same or better floor band) until check-in. | P0 |
| BKG-7 | **Booking ID** human-friendly (e.g. `HMS-24K9QX`), plus a **voucher** (PDF + in-app) with QR code, hotel details, dates, room, plan, guests, price breakdown, policies. | P0 |
| BKG-8 | Multi-room bookings in one transaction (all rooms confirmed or none). | P0 |
| BKG-9 | Checkout page: guest details, special requests, add-ons, coupon field, payment option, policy acknowledgement, total. | P0 |
| BKG-10 | Idempotent booking creation (client sends an idempotency key; retries don't create duplicates). | P0 |

### 6.8 Payments (Razorpay)

**Flow:**

1. Frontend calls `POST /bookings/checkout` → backend validates price and availability, creates the hold and a booking in `PENDING_PAYMENT`, creates a **Razorpay Order** (`amount` in paise, `receipt` = booking ID, `notes`), returns `order_id` and the public key id.
2. Frontend opens **Razorpay Checkout.js** with the `order_id`.
3. On success, Checkout returns `razorpay_payment_id`, `razorpay_order_id`, `razorpay_signature` → frontend sends them to `POST /payments/verify`.
4. Backend verifies the signature (HMAC-SHA256 of `order_id|payment_id` with the key secret). If valid → confirm booking (BKG-4).
5. **Webhooks** (`payment.captured`, `payment.failed`, `refund.processed`, `refund.failed`, `order.paid`) are the source of truth; verified with the webhook secret and processed idempotently. If the browser closes after paying, the webhook still confirms the booking.

| ID | Requirement | Priority |
|---|---|---|
| PAY-1 | Payment methods via Razorpay: **UPI, cards, netbanking, wallets** (EMI/Pay Later where Razorpay offers them). | P0 |
| PAY-2 | Payment options per hotel (hotel enables which ones): **Pay full now** (default), **Pay part now** (e.g. 25% now, rest at hotel), **Pay at hotel** (optionally with a small token amount to reduce no-shows). | P0 (full), P1 (part / pay-at-hotel) |
| PAY-3 | Signature verification + webhook verification; never mark paid from frontend alone. | P0 |
| PAY-4 | `payments` table records every attempt: order id, payment id, amount, method, status, raw webhook payload, timestamps. | P0 |
| PAY-5 | Failed payment → booking stays `PENDING_PAYMENT` until hold expiry, then `EXPIRED`; guest can retry within the hold window. | P0 |
| PAY-6 | **Refunds** via Razorpay Refunds API — full or partial, triggered automatically by cancellation policy or manually by admin. Refund status tracked and shown to guest. | P0 |
| PAY-7 | **GST invoice** PDF (platform/hotel details, GSTIN, HSN/SAC, tax breakup) downloadable from My Bookings. | P0 |
| PAY-8 | **Coupons / promo codes**: flat or percentage, min booking value, max discount, validity dates, usage limits per user and overall, hotel-specific or platform-wide. | P1 |
| PAY-9 | **Platform commission** (admin-configurable %, default e.g. 15%, overridable per hotel). Ledger per booking: gross, commission, tax, hotel net. | P0 (ledger), P2 (automated payouts) |
| PAY-10 | Hotel payouts via **Razorpay Route** (linked accounts) or manual settlement report in v1. | P2 |
| PAY-11 | Saved payment methods handled only by Razorpay (no card data ever touches our servers or the AI agent). | P0 |
| PAY-12 | Reconciliation job: daily match of Razorpay payments vs bookings; flag mismatches to admin. | P1 |

### 6.9 Cancellation, modification & refunds

| ID | Requirement | Priority |
|---|---|---|
| CXL-1 | Cancellation policy per rate plan. Templates: **Flexible** (free until 24h before check-in, then first night charged), **Moderate** (free until 72h, then 50%), **Strict** (free until 7 days, then 100%), **Non-refundable**. | P0 |
| CXL-2 | Guest can cancel from My Bookings or the chatbot; UI shows exact refund amount **before** confirming. | P0 |
| CXL-3 | Refund amount calculated server-side from the policy and timestamp; refund initiated automatically. | P0 |
| CXL-4 | **Hotel-initiated cancellation** (e.g. overbooking, maintenance) only via a "Request cancellation" that admin approves; guest gets a full refund and is offered alternatives. Counted against the hotel's reliability score. | P1 |
| CXL-5 | **Modify booking**: change dates, room type, floor, meal plan or add-ons subject to availability; price difference collected (new Razorpay order) or refunded. | P1 |
| CXL-6 | **No-show**: if a guest hasn't checked in by a cutoff (e.g. next day 12:00), the hotel can mark `NO_SHOW`; policy decides refund (usually none). | P0 |

### 6.10 My Bookings (guest)

| ID | Requirement | Priority |
|---|---|---|
| MYB-1 | Tabs: **Upcoming**, **Completed**, **Cancelled**, **All**. | P0 |
| MYB-2 | Booking card: hotel photo, name, dates, nights, room(s), status badge, amount paid, booking ID. | P0 |
| MYB-3 | Booking detail: full itinerary, room number (once assigned), price breakdown, payment and refund history, policies, hotel contact, map/directions. | P0 |
| MYB-4 | Actions: download voucher, download invoice, cancel, modify, add to calendar (.ics), contact hotel, write review (after checkout), rebook. | P0 / P1 (modify, contact) |
| MYB-5 | Same data available to the chatbot ("show my previous bookings"). | P0 |

### 6.11 Ratings & reviews

| ID | Requirement | Priority |
|---|---|---|
| REV-1 | **Only verified stays**: a review can be written only for a booking in `CHECKED_OUT` / `COMPLETED`, once per booking, within e.g. 60 days of checkout. | P0 |
| REV-2 | Review fields: overall rating (1–5), **sub-ratings** (Cleanliness, Location, Staff, Comfort, Value for money, Food), title, text, traveller type (auto from booking), photos (up to 5). | P0 |
| REV-3 | Hotel score shown on 5-point scale with one decimal; ranking uses a **Bayesian average** `(C × m + Σ ratings) / (C + n)` where `m` = platform mean, `C` = confidence constant (e.g. 20) — so a few reviews can't outrank many. | P0 |
| REV-4 | Hotel can **reply publicly** to each review (one reply, editable). | P0 |
| REV-5 | "Helpful" votes; report review (abuse, fake, off-topic) → admin moderation queue. | P1 |
| REV-6 | **AI review summary** per hotel, regenerated in background when new reviews arrive (Groq LLM): pros, cons, best for (couples / families / business). | P1 |
| REV-7 | Review request notification sent after checkout (email + in-app). | P1 |
| REV-8 | Reviews embedded in pgvector for semantic search ("hotels with great breakfast near Baga beach"). | P1 |

### 6.12 AI chatbot (LangGraph + Groq)

A floating chat widget available on every guest page (and a full-page chat view). Detailed design in [section 10](#10-ai-agent-design).

| ID | Requirement | Priority |
|---|---|---|
| BOT-1 | **Search hotels** by natural language: "a hotel near Connaught Place for 2 adults this Friday under ₹4000 with breakfast". Asks follow-up questions for missing info (dates, guests). | P0 |
| BOT-2 | **Show hotels as rich cards** in chat (photo, rating, distance, price, "View" and "Book" buttons), not only text. | P0 |
| BOT-3 | **Recommend based on reviews**: "which is the best rated family hotel near me?" — uses ratings, Bayesian score and review summaries; explains why. | P0 |
| BOT-4 | **Book a hotel**: collects room type, floor, meal plan, add-ons, guest details; creates a booking draft + hold; shows a **confirmation card** with full price breakdown; the user must click **Confirm & Pay**, which opens Razorpay Checkout. The agent cannot complete payment by itself. | P0 |
| BOT-5 | **Show my bookings** (upcoming / past), booking details, and **cancel** a booking (shows refund amount and asks for explicit confirmation first). | P0 |
| BOT-6 | Answer hotel FAQs and policies (check-in time, parking, pets, couple policy) using hotel data + RAG over hotel policy text. | P1 |
| BOT-7 | Uses the user's location (if permitted) for "near me" queries. | P0 |
| BOT-8 | Remembers conversation per thread (resumable), and the user's stated preferences across sessions (e.g. "I prefer high floors, veg food"). | P1 |
| BOT-9 | Streaming responses (SSE) with "typing" indicator; tool steps shown as subtle status ("Searching hotels in Goa…"). | P0 |
| BOT-10 | Works only for logged-in guests for booking and booking history; anonymous users can search and ask questions. | P0 |
| BOT-11 | Guardrails: refuses off-topic or unsafe requests politely; never reveals other users' data; never invents prices or availability (always from tools). | P0 |
| BOT-12 | Compare hotels in chat ("compare these two"). | P1 |
| BOT-13 | Voice input (browser speech recognition). | P2 |

### 6.13 Guest dashboard

| ID | Requirement | Priority |
|---|---|---|
| GD-1 | Home: search bar, "near you" hotels, recently viewed, top-rated in your city, offers. | P0 |
| GD-2 | Upcoming trip card with countdown, directions, voucher. | P0 |
| GD-3 | Navigation: Explore, My Bookings, Wishlist, Reviews I wrote, Wallet/Points, Profile, AI Assistant. | P0 / P1 |

### 6.14 Hotel dashboard

Booking confirmation is automatic; the hotel dashboard is about **operations, inventory and revenue**.

| ID | Requirement | Priority |
|---|---|---|
| HD-1 | **Onboarding wizard** (after approval): property details, location pin on map, photos, amenities, policies, floors, room types, physical rooms, rate plans, floor multipliers, add-ons, payment options, bank details. Listing goes live only when complete and approved. | P0 |
| HD-2 | **Today view**: arrivals, departures, in-house guests, new bookings (real-time notification), occupancy %, today's revenue. | P0 |
| HD-3 | **Bookings list**: filter by status/date/room type; booking detail with guest info, special requests, add-ons, payment status. | P0 |
| HD-4 | **Room grid (tape chart)**: rooms (rows, grouped by floor) × dates (columns), colour-coded booked / held / free / blocked / maintenance; drag to reassign a booking to another room of the same type. | P0 |
| HD-5 | **Check-in**: scan voucher QR or search booking ID → verify guest ID (record ID type + last 4 digits only) → confirm/assign room → mark `CHECKED_IN`; collect balance for part-pay / pay-at-hotel and record it. | P0 |
| HD-6 | **Check-out**: mark `CHECKED_OUT`, add extra charges (mini-bar, laundry) recorded on folio, generate final invoice. | P0 |
| HD-7 | **No-show** marking after cutoff. | P0 |
| HD-8 | **Rates & availability calendar**: edit base rate per room type per date, bulk edit date ranges, set min stay, close/open sale, block rooms. | P0 |
| HD-9 | **Room status / housekeeping**: Clean, Dirty, Inspected, Out of order. Auto-set to Dirty on checkout. | P1 |
| HD-10 | **Manage rooms**: CRUD room types, rooms, floors, rate plans, add-ons, photos. | P0 |
| HD-11 | **Reviews**: list, rating trends, reply. | P0 |
| HD-12 | **Earnings & reports**: revenue by day/month, ADR (average daily rate), occupancy %, RevPAR, commission, net payable, payout history; CSV export. | P0 (basic), P1 (advanced) |
| HD-13 | Request booking cancellation (goes to admin, CXL-4). | P1 |
| HD-14 | Guest ↔ hotel **messaging** per booking. | P2 |
| HD-15 | Promotions: hotel-specific discounts (early bird, last minute, long stay). | P1 |

### 6.15 Admin dashboard

| ID | Requirement | Priority |
|---|---|---|
| AD-1 | **Overview analytics**: total bookings, GMV, commission revenue, active hotels, new users, cancellation rate, top cities, top hotels, bookings over time (charts), date range filter. | P0 |
| AD-2 | **Hotel management**: pending approvals queue (view documents, approve / reject with reason), list all hotels, edit, suspend, set per-hotel commission, feature a hotel. | P0 |
| AD-3 | **User management**: list/search users, view profile and bookings, deactivate/ban, reset password trigger, create admin users. | P0 |
| AD-4 | **Booking management**: view every booking, filter by any field, view timeline/audit, cancel on behalf, approve hotel cancellation requests, reassign. | P0 |
| AD-5 | **Payments & refunds**: all payments, failed payments, issue manual full/partial refunds, reconciliation mismatches. | P0 |
| AD-6 | **Review moderation**: reported reviews queue, hide/restore. | P1 |
| AD-7 | **Coupons**: create/edit/disable, usage stats. | P1 |
| AD-8 | **Settings**: commission default, GST slabs, cancellation policy templates, amenity master list, room-type templates, cities and landmarks, hold duration, child age rules defaults, feature flags. | P0 |
| AD-9 | **Audit log** of all admin and hotel sensitive actions (who, what, when, before/after). | P0 |
| AD-10 | **Payout reports** per hotel. | P1 |
| AD-11 | Chatbot analytics: conversations, bookings made via chat, failed tool calls. | P2 |

### 6.16 Notifications

| Event | Guest | Hotel | Admin | Channels |
|---|---|---|---|---|
| Account created / verify email | ✔ | ✔ | | Email |
| Hotel registration submitted / approved / rejected | | ✔ | ✔ (submitted) | Email, in-app |
| Booking confirmed | ✔ | ✔ | | Email, SMS, in-app |
| Payment failed | ✔ | | | Email, in-app |
| Booking cancelled + refund initiated / processed | ✔ | ✔ | | Email, SMS, in-app |
| Check-in reminder (1 day before) | ✔ | | | Email, SMS |
| Arrivals summary (morning) | | ✔ | | Email, in-app |
| Review request (after checkout) | ✔ | | | Email, in-app |
| New review | | ✔ | | In-app |
| Reported review / reconciliation mismatch | | | ✔ | In-app |

| ID | Requirement | Priority |
|---|---|---|
| NOT-1 | In-app notification centre (bell icon) for all roles. | P0 |
| NOT-2 | Email for transactional events. | P0 |
| NOT-3 | SMS for booking confirmation and reminders. | P1 |
| NOT-4 | WhatsApp notifications. | P2 |
| NOT-5 | Real-time push to hotel dashboard on new booking (WebSocket or SSE). | P1 |

### 6.17 Engagement features

| ID | Feature | Priority |
|---|---|---|
| ENG-1 | **Wishlist** / saved hotels | P1 |
| ENG-2 | **Recently viewed** | P1 |
| ENG-3 | **Compare hotels** (up to 3) | P2 |
| ENG-4 | **Loyalty points / wallet**: earn % of booking value after checkout, redeem on next booking | P2 |
| ENG-5 | **Price drop alerts** for wishlisted hotels | P2 |
| ENG-6 | **Referral codes** | P2 |
| ENG-7 | **Add to calendar** for bookings | P1 |
| ENG-8 | **PWA** install + offline view of upcoming booking voucher | P1 |

---

## 7. Booking lifecycle (state machine)

```
                  ┌──────────── hold expires / payment fails ──────────┐
                  │                                                     ▼
 [create checkout] → PENDING_PAYMENT ── payment captured & room ok ──▶ CONFIRMED ──▶ CHECKED_IN ──▶ CHECKED_OUT ──▶ COMPLETED
                                     │                                  │   │                                       (review window)
                                     │                                  │   └── past cutoff, not arrived ──▶ NO_SHOW
                                     └── paid but no room available ──▶ FAILED ──▶ REFUNDED (auto)
                                                                        │
                                          guest cancels ────────────────┤──▶ CANCELLED_BY_GUEST ──▶ REFUNDED / PARTIALLY_REFUNDED / NO_REFUND
                                          hotel request + admin ok ─────┘──▶ CANCELLED_BY_HOTEL ──▶ REFUNDED (full)
 PENDING_PAYMENT ── hold expired ──▶ EXPIRED
```

Rules:
- Every transition is written to `booking_events` (from, to, actor, reason, timestamp).
- Transitions are only allowed through a single service function that validates the current state and the actor's role.
- `COMPLETED` is set automatically by a job N hours after `CHECKED_OUT` (or immediately).
- Refund state is tracked separately on the payment/refund records; booking shows the latest refund status.

---

## 8. Data model

Core entities (PostgreSQL). `id` = UUID, all tables have `created_at`, `updated_at`.

| Entity | Key fields |
|---|---|
| **users** | email (unique), phone, password_hash, full_name, role (`guest` / `hotel` / `admin`), status (`active` / `pending_approval` / `suspended`), email_verified, avatar_url, preferences (JSONB) |
| **refresh_tokens** | user_id, token_hash, expires_at, revoked_at, user_agent |
| **hotels** | owner_user_id, name, slug, description, star_category, property_type, address, city, state, pincode, **location (PostGIS geography Point)**, check_in_time, check_out_time, policies (JSONB: couple, child, pet, ID, smoking), couple_friendly, pet_friendly, gstin, status (`draft` / `pending` / `approved` / `rejected` / `suspended`), commission_pct (nullable override), rating_avg, rating_count, bayesian_score, ai_review_summary |
| **hotel_documents** | hotel_id, type, file_url, verified |
| **hotel_photos** | hotel_id, room_type_id (nullable), url, caption, sort_order |
| **amenities** / **hotel_amenities** / **room_type_amenities** | master list + joins |
| **floors** | hotel_id, number, label, floor_band (`lower` / `middle` / `upper`) |
| **floor_bands** | hotel_id, band, min_floor, max_floor, multiplier |
| **room_types** | hotel_id, name, category, description, size_sqft, bed_type, max_adults, max_children, max_occupancy, extra_beds_allowed, base_price |
| **rooms** | hotel_id, room_type_id, floor_id, room_number, view, smoking, accessible, status, housekeeping_status |
| **rate_plans** | room_type_id, meal_plan (`EP` / `CP` / `MAP` / `AP`), refundable, cancellation_policy_id, price_supplement_per_person, discount_pct |
| **rate_overrides** | room_type_id, date, price, min_stay, closed |
| **season_rules** | hotel_id, name, start_date, end_date, weekday_mask, multiplier |
| **child_policies** | hotel_id, age_from, age_to, charge_type, amount |
| **addons** | hotel_id, name, pricing_unit (`per_stay` / `per_night` / `per_person`), price, active |
| **cancellation_policies** | name, rules (JSONB: list of {hours_before, refund_pct}) |
| **bookings** | code (e.g. HMS-24K9QX), guest_user_id, hotel_id, check_in, check_out, nights, adults, children (JSONB ages), traveller_type, status, payment_option, subtotal, discount, tax, total, amount_paid, currency, coupon_id, special_requests, guest_details (JSONB), source (`web` / `chatbot`), idempotency_key |
| **booking_rooms** | booking_id, room_type_id, room_id (assigned), rate_plan_id, floor_band, floor_guaranteed, adults, children, nightly_prices (JSONB), stay_range (`daterange`) — **EXCLUDE USING gist (room_id WITH =, stay_range WITH &&) WHERE status active** |
| **booking_addons** | booking_id, addon_id, quantity, price |
| **booking_events** | booking_id, from_status, to_status, actor_user_id, reason |
| **room_holds** | room_id, user_id, stay_range, expires_at, booking_id |
| **payments** | booking_id, razorpay_order_id, razorpay_payment_id, amount, method, status, raw (JSONB) |
| **refunds** | payment_id, razorpay_refund_id, amount, reason, status, initiated_by |
| **ledger_entries** | booking_id, hotel_id, gross, commission, tax, net_to_hotel, payout_id |
| **payouts** | hotel_id, period, amount, status, reference |
| **coupons** / **coupon_redemptions** | code, type, value, max_discount, min_amount, valid_from/to, usage limits, hotel_id (nullable) |
| **reviews** | booking_id (unique), hotel_id, user_id, overall, cleanliness, location, staff, comfort, value, food, title, text, traveller_type, status (`published` / `hidden`), helpful_count, **embedding (vector)** |
| **review_photos** / **review_replies** / **review_reports** | — |
| **wishlists** | user_id, hotel_id |
| **notifications** | user_id, type, title, body, data (JSONB), read_at |
| **landmarks** | city, name, type, location (Point) |
| **chat_threads** | user_id, title, last_message_at (LangGraph checkpoints stored in its own tables) |
| **user_memories** | user_id, key, value (agent long-term preferences) |
| **audit_logs** | actor_user_id, action, entity, entity_id, before (JSONB), after (JSONB), ip |
| **settings** | key, value (JSONB) — commission, GST slabs, hold minutes, etc. |

Indexes: GIST on `hotels.location`, GIST on `booking_rooms.stay_range`, ivfflat/hnsw on `reviews.embedding`, B-tree on common filters (city, status, dates).

---

## 9. API outline

REST, JSON, prefix `/api/v1`. OpenAPI docs auto-generated by FastAPI.

### Auth
- `POST /auth/register/guest`, `POST /auth/register/hotel`
- `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`
- `POST /auth/verify-email`, `POST /auth/forgot-password`, `POST /auth/reset-password`
- `GET /auth/google/login`, `GET /auth/google/callback`
- `GET /me`, `PATCH /me`

### Public / guest
- `GET /hotels/search?lat&lng&q&check_in&check_out&rooms=[...]&filters&sort&page`
- `GET /hotels/{slug}`
- `GET /hotels/{id}/availability?check_in&check_out&rooms=[...]` → room types × floor bands × rate plans with prices
- `GET /hotels/{id}/reviews`
- `POST /pricing/quote` → full price breakdown
- `POST /bookings/checkout` → hold + booking + Razorpay order
- `POST /payments/verify`
- `GET /bookings/me`, `GET /bookings/{code}`
- `POST /bookings/{code}/cancel/preview`, `POST /bookings/{code}/cancel`
- `POST /bookings/{code}/modify/quote`, `POST /bookings/{code}/modify`
- `GET /bookings/{code}/voucher.pdf`, `GET /bookings/{code}/invoice.pdf`
- `POST /reviews`, `POST /reviews/{id}/helpful`, `POST /reviews/{id}/report`
- `GET/POST/DELETE /wishlist`
- `POST /coupons/validate`
- `GET /notifications`, `POST /notifications/{id}/read`

### Chatbot
- `POST /chat/threads`, `GET /chat/threads`, `GET /chat/threads/{id}`
- `POST /chat/threads/{id}/messages` → **SSE stream** of tokens, tool-status events and UI card payloads
- `POST /chat/threads/{id}/resume` → resume after a human-confirmation interrupt

### Hotel (role = hotel, own hotel only)
- `GET/PUT /hotel/profile`, `POST /hotel/photos`, `POST /hotel/documents`, `POST /hotel/submit-for-approval`
- CRUD `/hotel/floors`, `/hotel/floor-bands`, `/hotel/room-types`, `/hotel/rooms`, `/hotel/rate-plans`, `/hotel/addons`, `/hotel/season-rules`
- `GET/PUT /hotel/rates-calendar`
- `GET /hotel/dashboard/today`, `GET /hotel/room-grid?from&to`
- `GET /hotel/bookings`, `GET /hotel/bookings/{code}`
- `POST /hotel/bookings/{code}/assign-room`, `/check-in`, `/check-out`, `/no-show`, `/request-cancel`, `/charges`
- `PATCH /hotel/rooms/{id}/housekeeping`
- `GET /hotel/reviews`, `POST /hotel/reviews/{id}/reply`
- `GET /hotel/reports/earnings`, `GET /hotel/payouts`

### Admin
- `GET /admin/stats`
- `GET /admin/hotels?status=pending`, `POST /admin/hotels/{id}/approve`, `/reject`, `/suspend`, `PATCH /admin/hotels/{id}`
- `GET /admin/users`, `PATCH /admin/users/{id}`, `POST /admin/users` (create admin)
- `GET /admin/bookings`, `POST /admin/bookings/{code}/cancel`, `POST /admin/cancel-requests/{id}/approve`
- `GET /admin/payments`, `POST /admin/payments/{id}/refund`
- `GET /admin/reviews/reported`, `POST /admin/reviews/{id}/hide`
- CRUD `/admin/coupons`, `/admin/amenities`, `/admin/cancellation-policies`, `/admin/landmarks`
- `GET/PUT /admin/settings`
- `GET /admin/audit-logs`

### Webhooks
- `POST /webhooks/razorpay` (signature-verified, idempotent)

---

## 10. AI agent design

### Model

- Provider: **Groq**, via `langchain_groq.ChatGroq`.
- Model: configurable with env `GROQ_MODEL` (choose a Groq-hosted model that supports **tool/function calling**); `GROQ_API_KEY` from env.
- Temperature low (0–0.3) for reliable tool use.
- Fallback: if Groq returns rate-limit / 5xx, retry with backoff, then optionally fall back to a second configured Groq model (`GROQ_FALLBACK_MODEL`).
- Embeddings: local `sentence-transformers` model (Groq has no embeddings endpoint) stored in pgvector.

### Graph (LangGraph)

```
          ┌──────────────┐
 user ──▶ │  agent (LLM) │ ──tool calls──▶ ┌──────────┐
          │  + system    │ ◀──results───── │  tools   │
          └──────┬───────┘                 └──────────┘
                 │ booking draft ready / cancellation requested
                 ▼
        ┌──────────────────┐   interrupt()   ┌─────────────────────────┐
        │ human_confirm    │ ──────────────▶ │ UI shows confirm card    │
        │ (interrupt node) │ ◀── resume ──── │ user clicks Confirm/Edit │
        └──────┬───────────┘                 └─────────────────────────┘
               ▼
        execute (create Razorpay order → client opens Checkout) / cancel booking
```

- **State**: messages, user context (user_id, role, location if granted), current search params, current booking draft, pending confirmation.
- **Checkpointer**: `PostgresSaver` (LangGraph) keyed by `thread_id` → conversations persist and resume.
- **Long-term memory**: `user_memories` table (or LangGraph store) for preferences; loaded into the system prompt.

### Tools

| Tool | Input | Output | Auth |
|---|---|---|---|
| `search_hotels` | location text or lat/lng, check_in, check_out, rooms/occupancy, budget, filters, sort | top N hotels (id, name, rating, distance, from-price, badges) + UI card payload | public |
| `get_hotel_details` | hotel_id | amenities, policies, location, rating summary | public |
| `check_availability` | hotel_id, dates, occupancy | room types × floor bands × meal plans with prices | public |
| `get_review_insights` | hotel_id or list | Bayesian score, sub-ratings, AI summary, sample reviews | public |
| `semantic_review_search` | query, location | hotels whose reviews match (pgvector) | public |
| `get_price_quote` | hotel_id, room selection, plan, floor, add-ons, coupon | full breakdown | public |
| `create_booking_draft` | full selection + guest details | draft + 10-min hold → triggers **human_confirm** | logged-in guest |
| `get_my_bookings` | status filter | user's bookings | logged-in guest (own only) |
| `get_booking_details` | booking code | details | own only |
| `preview_cancellation` | booking code | refund amount | own only |
| `cancel_booking` | booking code | result → requires **human_confirm** first | own only |
| `save_preference` | key, value | ok | logged-in |

All tools call the **same service layer** as the REST API, executed with the **authenticated user's identity** taken from the server-side session — never from LLM-provided arguments.

### Safety & quality rules

- The agent must **never state prices or availability that didn't come from a tool result**.
- Payment always happens in Razorpay Checkout in the UI; the agent never receives card/UPI details. If a user types card details in chat, the message is masked and the user is told not to share them.
- Booking and cancellation always require an explicit user click on the confirmation card (interrupt/resume).
- Prompt-injection hardening: hotel descriptions and reviews passed to the model are wrapped as data; the system prompt instructs the model to ignore instructions inside them.
- Off-topic requests get a short polite redirect.
- Rate limit chat messages per user (e.g. 30/min) to protect Groq quota.
- Log every tool call (name, args, latency, success) for debugging and analytics.

### Streaming protocol (SSE events)

- `token` — text delta
- `tool_start` / `tool_end` — status line ("Searching hotels in Goa…")
- `ui` — structured card payload: `hotel_list`, `hotel_detail`, `room_options`, `price_breakdown`, `booking_confirm`, `booking_list`, `cancel_confirm`
- `interrupt` — waiting for user confirmation
- `done` / `error`

### Example conversation

> **User:** Find me a couple-friendly hotel near Baga beach for this weekend, under ₹5000, good reviews.
> **Bot:** *(search_hotels + get_review_insights)* Here are 3 couple-friendly options within 2 km of Baga Beach for Sat–Sun, 2 adults: *[cards]* The best-reviewed is **Sea Breeze Inn — 4.6★ (312 reviews)**, guests praise the cleanliness and breakfast.
> **User:** Book the deluxe room on a high floor with breakfast.
> **Bot:** *(check_availability, get_price_quote, create_booking_draft → interrupt)* *[Confirmation card: Deluxe, floor 8+, Breakfast, 1 night, ₹4,620 + ₹231 GST = ₹4,851, free cancellation until 24h before. Room held for 10:00.]* **[Confirm & Pay] [Edit]**
> *(User clicks Confirm & Pay → Razorpay Checkout → payment captured → booking CONFIRMED)*
> **Bot:** You're booked! Booking ID **HMS-24K9QX**. Voucher sent to your email.

---

## 11. UI/UX requirements

### Design direction

- **Modern, premium, calm** — think boutique travel brand, not a cluttered OTA.
- Design system built on **shadcn/ui + Tailwind** tokens; consistent spacing (4/8 px scale), radius, shadows.
- Palette: deep neutral base (slate/zinc), one confident brand accent (e.g. deep teal or indigo) and a warm secondary for highlights/offers; semantic colours for status badges (confirmed = green, pending = amber, cancelled = red, checked-in = blue).
- Typography: a clean sans (e.g. Inter / Plus Jakarta Sans / Geist) for UI, optional display font for hero headings.
- **Light and dark mode** with system preference default and a toggle.
- Real photography of hotels and rooms is the hero of every screen; large images, generous white space.
- Subtle motion: card hover lift, skeleton loaders, smooth page transitions, animated price changes. Respect `prefers-reduced-motion`.
- Mobile-first, fully responsive; sticky bottom booking bar on mobile hotel pages.

### Page list

**Public / guest**
1. Landing / Home (hero search, near-you hotels, top destinations, offers, how it works)
2. Sign in, Sign up (role tabs: Guest / Hotel partner), Forgot password, Reset password, Verify email
3. Search results (list + map, filters drawer, sort)
4. Hotel details (gallery, overview, rooms & floor-wise pricing, reviews, policies, map)
5. Room selection & configuration (room type, floor band, meal plan, add-ons, special requests)
6. Checkout (guest details, summary, coupon, payment option, hold timer)
7. Payment result (success with booking ID / failure with retry)
8. My Bookings (tabs) and Booking detail
9. Write review
10. Wishlist, Profile & preferences, Notifications
11. AI Assistant (floating widget + full page)

**Hotel**
12. Hotel onboarding wizard
13. Hotel dashboard (Today)
14. Bookings list + detail, Check-in / Check-out screen
15. Room grid (tape chart)
16. Rates & availability calendar
17. Rooms & room types management, Floors & floor bands, Rate plans, Add-ons
18. Reviews, Earnings & reports, Hotel settings

**Admin**
19. Admin overview analytics
20. Hotel approvals + hotel management
21. Users, Bookings, Payments & refunds
22. Review moderation, Coupons
23. Settings, Audit log

### UX rules

- Price always visible and honest: per night + taxes shown, total before payment, no hidden fees.
- Every destructive action (cancel, reject, suspend) needs a confirmation dialog stating the consequence (e.g. refund amount).
- Empty states with a clear next action; skeletons for loading; friendly error messages with retry.
- Forms validate inline (Zod) with clear messages.
- Accessibility: WCAG 2.1 AA — keyboard navigation, focus rings, alt text, colour contrast, ARIA labels on icon buttons, screen-reader-friendly date picker.

---

## 12. Non-functional requirements

| Area | Requirement |
|---|---|
| **Performance** | Search API p95 < 500 ms (cached) / < 1.2 s (uncached); hotel page LCP < 2.5 s on 4G; chatbot first token < 1.5 s. |
| **Scalability** | Stateless API containers behind a load balancer; Redis for shared state; background workers scale separately. |
| **Consistency** | Booking + hold + payment confirmation inside DB transactions; exclusion constraint guarantees no overlaps; webhook handlers idempotent. |
| **Security** | HTTPS only; Argon2 hashing; httpOnly cookies; CSRF protection for cookie auth; CORS allow-list; input validation with Pydantic; parameterised queries via ORM; rate limiting; secrets in env/secret manager; Razorpay signature checks; file upload type/size validation and virus-scan hook; principle of least privilege on every endpoint; OWASP Top 10 review before launch. |
| **Privacy** | Store minimal guest ID data (type + last 4 digits); PII encrypted at rest where possible; data export/delete on request; no PII in logs or in LLM prompts beyond what the task needs. |
| **Payments compliance** | No card data stored or processed by our servers (Razorpay handles PCI-DSS). |
| **Reliability** | 99.5% uptime target; daily DB backups with point-in-time recovery; health checks; graceful degradation if Groq is down (chat shows "assistant unavailable", rest of site works). |
| **Observability** | Structured JSON logs with request IDs; error tracking (Sentry); metrics (bookings/min, payment failure rate, Groq latency/errors). |
| **Testing** | Unit tests for pricing, availability, cancellation refunds, state machine (high coverage on these); API integration tests; Playwright E2E for search → book → pay (Razorpay test mode) → cancel; agent tool tests with mocked LLM. |
| **Code quality** | Typed Python (mypy) and TypeScript strict mode; ruff + black; ESLint + Prettier; pre-commit hooks; CI runs lint + tests on every push. |
| **Config** | All environment-specific values in `.env` (`DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `GROQ_API_KEY`, `GROQ_MODEL`, `SMTP_*`, `S3_*`, `GOOGLE_CLIENT_ID/SECRET`); `.env.example` committed. |
| **Seed data** | Script to seed admin user, amenities, policies, cities/landmarks, and ~20 demo hotels with rooms, floors, rates and reviews for development and demos. |

### Proposed repository layout

```
HMS Pradeep/
├── PRD.md
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/          # config, security, deps, db session
│   │   ├── models/        # SQLAlchemy models
│   │   ├── schemas/       # Pydantic schemas
│   │   ├── api/v1/        # routers: auth, hotels, bookings, payments, reviews, hotel, admin, chat, webhooks
│   │   ├── services/      # pricing, availability, booking state machine, payments, refunds, notifications
│   │   ├── agent/         # LangGraph graph, tools, prompts, memory
│   │   ├── workers/       # background jobs
│   │   └── utils/
│   ├── alembic/
│   ├── tests/
│   └── pyproject.toml
└── frontend/
    ├── src/
    │   ├── app/           # router, providers, layouts per role
    │   ├── components/    # ui (shadcn), shared
    │   ├── features/      # auth, search, hotel, booking, payments, reviews, chat, hotel-dashboard, admin
    │   ├── lib/           # api client, utils
    │   └── stores/
    └── package.json
```

---

## 13. Release plan

| Phase | Scope | Exit criteria |
|---|---|---|
| **Phase 1 — Foundation** | Project setup (Docker, DB, CI), auth for 3 roles (sign up / sign in / verify / reset), hotel registration + admin approval, hotel onboarding (property, floors, room types, rooms, rate plans, add-ons), location search with distance + map, hotel details page, seed data | A hotel can register, get approved and go live; a guest can find it by location with correct distance |
| **Phase 2 — Booking core** | Occupancy selector + room combinations, pricing engine (floor, meal plan, season, GST), availability + holds + exclusion constraint, checkout, **Razorpay payments + webhooks**, instant confirmation, voucher + invoice, My Bookings, cancellation + automatic refunds | End-to-end search → book → pay (test mode) → confirm → cancel → refund works; no double booking under concurrent tests |
| **Phase 3 — Hotel operations** | Today view, bookings list, room grid, check-in/out, no-show, rates & availability calendar, housekeeping status, earnings reports | Front desk can run a day of arrivals/departures entirely in the app |
| **Phase 4 — Reviews & admin** | Verified reviews, sub-ratings, photos, hotel replies, Bayesian ranking, full admin dashboard (analytics, users, hotels, bookings, payments/refunds, moderation, settings, audit log), coupons | Admin can manage the whole platform; ratings drive search ranking |
| **Phase 5 — AI assistant** | LangGraph agent on Groq, all tools, rich chat cards, booking via chat with confirmation interrupt, my bookings / cancel via chat, review insights + AI summaries, memory, streaming | A guest can search, compare, book (with payment) and manage bookings fully through chat |
| **Phase 6 — Polish & growth** | Notifications (email/SMS, real-time hotel alerts), wishlist, recently viewed, modify booking, part-pay / pay-at-hotel, hotel cancellation requests, PWA, loyalty, compare, price alerts, payouts via Razorpay Route | Launch readiness review passed |

---

## 14. Success metrics

| Metric | Target (first 3 months after launch) |
|---|---|
| Search → booking conversion | ≥ 3% |
| Checkout → payment success | ≥ 85% |
| Double bookings | 0 |
| Average time from search to confirmed booking | < 3 min |
| Bookings made via chatbot | ≥ 15% of all bookings |
| Chatbot task success (booking/booking lookup completed without fallback to UI) | ≥ 80% |
| Guest cancellation rate | < 15% |
| Review submission rate after checkout | ≥ 25% |
| Hotel approval turnaround | < 48 h |
| Hotel dashboard weekly active hotels | ≥ 80% of live hotels |

---

## 15. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Race conditions → double booking | Redis hold + DB exclusion constraint + transactional confirmation; concurrency tests |
| Payment captured but booking not confirmed (browser closed) | Webhooks as source of truth; reconciliation job; auto-refund on `FAILED` |
| LLM hallucinating prices / availability | Prices only from tools; UI cards render tool data, not LLM text; confirmation card before booking |
| Groq rate limits / outages | Retries with backoff, fallback model, per-user chat rate limit, graceful "assistant unavailable" state |
| Prompt injection via hotel descriptions or reviews | Treat as data, system-prompt guard, tools enforce auth server-side regardless of model output |
| Fake hotels / fraud | Admin KYC approval with documents; suspend capability; audit logs |
| Fake reviews | Verified-stay only, one per booking, reporting + moderation |
| Tax rules change | GST slabs configurable in admin settings |
| Location permission denied | Fallback to typed location / city centre distance |
| Scope creep | Phased plan; P0 items only before each phase exit |

---

## 16. Open questions and assumptions

### Assumptions

1. Primary market is India; currency INR; Razorpay is the only gateway in v1.
2. All bookings confirm instantly when available and paid — hotels cannot reject bookings, only request cancellation through admin.
3. Platform takes a commission per booking; hotel payouts are manual settlement reports until Razorpay Route is integrated.
4. Groq model is configurable; the chosen model supports tool calling.
5. Guests must be logged in to book (no guest checkout) — simplifies My Bookings and chatbot history.

### Open questions

1. **Product name and brand** — final name, logo and accent colour?
2. **Commission rate** — default % to charge hotels?
3. **Pay at hotel** — allow it in v1, and require a token amount?
4. **Floor-wise pricing defaults** — are the bands (1–3, 4–7, 8+) and multipliers (×1.0 / ×1.1 / ×1.2) acceptable as defaults?
5. **Who issues the GST invoice** — the hotel (platform as facilitator) or the platform? Affects invoice template and tax handling; confirm with an accountant.
6. **SMS / email providers** — which ones (cost and DLT registration for Indian SMS)?
7. **Hosting** — preferred cloud (AWS / GCP / Render / Railway / VPS)?
8. **Hotel staff sub-roles** — needed at launch or later?
