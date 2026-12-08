# AUREVIA — Hotel Booking & Management System

A full-stack hotel discovery, booking, and property management platform for **Guests**, **Hotel Partners**, and an exclusive **Super Admin**. Built with geospatial search (PostGIS), floor-band × meal-plan pricing, 10-minute room holds, Razorpay payments & webhooks, PDF vouchers with QR check-in, transactional email, and role-isolated **Aurevia Intelligence** AI assistants (LangGraph + Groq).

---

## Architecture & Flow Diagrams

### 1. System Architecture

```mermaid
flowchart LR
    U["Browser (React 19 + Vite + Tailwind)"] -->|"REST + SSE Streaming"| API["FastAPI Backend"]
    API -->|"SQLAlchemy Async + PostGIS + pgvector"| DB[("PostgreSQL 16")]
    API -->|"Rate Limits, Holds, ARQ Queue"| R[("Redis 7")]
    API -->|"Images & Private KYC Docs"| S3["S3 Storage (SeaweedFS / Supabase S3)"]
    API -->|"LangGraph Agent + Checkpointer"| AI["Groq LLM API"]
    API -->|"Orders, Verification & Webhooks"| RZP["Razorpay Checkout"]
    API -->|"Vouchers & Auth Emails"| MAIL["Brevo HTTPS API / Mailpit SMTP"]
    W["ARQ Worker / Internal Cron"] --> DB
    W --> R
    W --> MAIL
```

### 2. Booking, Room Hold & Payment Flow

```mermaid
sequenceDiagram
    actor Guest
    participant Web as React Frontend
    participant API as FastAPI Backend
    participant DB as PostgreSQL (Exclusion Constraints)
    participant RZP as Razorpay
    participant Mail as Email Service

    Guest->>Web: Select hotel, room type, floor band & meal plan
    Web->>API: POST /api/v1/bookings/checkout
    API->>DB: Create 10-min RoomHold + Booking + Payment order
    API-->>Web: Return booking summary + Razorpay order_id
    Web->>RZP: Open Razorpay Checkout (or local mock dialog)
    RZP-->>Web: Return razorpay_payment_id + signature
    Web->>API: POST /api/v1/payments/verify
    Note over API,RZP: Webhook /api/v1/webhooks/razorpay also confirms asynchronously
    API->>DB: Verify HMAC, capture payment, confirm Booking & LedgerEntry
    API->>Mail: Send confirmation email + PDF voucher (with QR code)
    API-->>Web: Redirect to /bookings/:code (Confirmed)
```

### 3. Role-Based Auth & AI Assistant Routing

```mermaid
flowchart TD
    Auth["User Request (/api/v1/chat/*)"] --> Check{"JWT / Session Role"}
    Check -->|"Unauthenticated"| Pub["Public Mode (PUBLIC_TOOLS: search & hotel info)"]
    Check -->|"role = guest"| Guest["Guest Mode (ALL_TOOLS: search, book, cancel, preferences)"]
    Check -->|"role = hotel"| Mgr["Manager Mode (MANAGER_TOOLS: scoped to own hotel_id)"]
    Check -->|"role = admin"| SA{"is_authorized_super_admin?"}
    SA -->|"Verified email + Google sub"| Admin["Super Admin Mode (ADMIN_TOOLS: KPIs, queues, audit logs)"]
    SA -->|"Unverified / Rogue"| Deny["403 Forbidden + Audit Log"]
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic, ARQ worker, ReportLab (PDF vouchers) |
| **Database & Cache** | PostgreSQL 16 (`postgis`, `vector`, `btree_gist`, `pgcrypto`), Redis 7 |
| **Storage & Email** | SeaweedFS (local S3) / Supabase Storage S3, Mailpit (local SMTP) / Brevo HTTPS v3 API |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS 4, shadcn/ui, TanStack Query, Zustand, Leaflet, Recharts |
| **AI Assistant** | LangChain, LangGraph (`AsyncPostgresSaver`), Groq (`langchain-groq`) |
| **Payments** | Razorpay Orders, Checkout.js, HMAC signature + webhook verification, refunds |

---

## What's Included

- **Guest Experience:** City/landmark/"near me" geospatial search with distances, interactive map, floor-band × meal-plan pricing, add-ons, room-split suggestions, coupons & GST invoices, 10-minute room holds, Razorpay & Pay-at-Hotel checkout, PDF vouchers with check-in QR codes, verified reviews, wishlists, notifications, and the Guest AI booking assistant.
- **Hotel Partner Portal (`/hotel`):** Property onboarding checklist (profile, map pin, photos, KYC documents, floor bands, room types, rooms, rate plans), Today desk view, QR/code booking desk (check-in, extra charges, balance collection, room moves, check-out, no-show, cancel requests), live room grid, rates calendar, housekeeping status, review replies, earnings/ADR/RevPAR analytics, and the Manager AI operations assistant.
- **Super Admin Portal (`/admin`):** Platform KPIs & payouts, hotel onboarding approvals, user management, global booking & refund oversight, review moderation, coupon/platform settings, immutable security audit logs, and the Super Admin AI control assistant.

---

## Local PC Setup Guide

### Prerequisites

Install the following on your machine (Windows, macOS, or Linux):
- **Git**
- **Docker Desktop** (for Docker Compose mode, or Postgres/Redis/Storage/Mailpit containers)
- **Python 3.12** + [`uv`](https://docs.astral.sh/uv/) *(required only if running backend outside Docker)*
- **Node.js 20+** + [`pnpm`](https://pnpm.io/) *(required only if running frontend outside Docker)*

---

### Option 1: Full Docker Setup (Recommended & Fastest)

1. **Clone the repository and create `.env`:**
   ```bash
   git clone https://github.com/Pradeep7895/Aurevia.git
   cd Aurevia
   cp .env.example .env
   ```
   *(On Windows PowerShell: `Copy-Item .env.example .env`)*

2. **Set a strong `JWT_SECRET` in `.env`:**
   Generate a random 32+ character secret and paste it into `JWT_SECRET=` in `.env`:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

3. **Start all services:**
   ```bash
   docker compose up --build -d
   ```
   Alembic migrations run automatically when the `api` container boots.

4. **Seed sample hotels, amenities, and cancellation policies (optional for dev):**
   ```bash
   docker compose exec api python -m app.seed
   ```
   > **Note:** To keep credentials private, no user emails or passwords are documented here. Create your own Guest or Hotel Partner account directly on `/signup`, or review [backend/app/seed.py](backend/app/seed.py) locally if you need development fixture details.

5. **Open the local URLs:**

   | Service | Local URL |
   |---|---|
   | Web App (Frontend) | http://localhost:5173 |
   | FastAPI Swagger Docs | http://localhost:8800/api/docs |
   | Mailpit Inbox (Dev Emails) | http://localhost:8825 |
   | SeaweedFS S3 Endpoint | http://localhost:8833 |

---

### Option 2: Hybrid Local Dev (Infra in Docker, App on Host)

Use this if you want hot-reloading directly on your host machine:

1. **Start infrastructure services only:**
   ```bash
   docker compose up -d postgres redis storage storage-setup mailpit
   ```

2. **Install dependencies & run migrations:**
   ```bash
   cd backend
   uv sync
   uv run alembic upgrade head
   ```
   ```bash
   cd ../frontend
   pnpm install
   ```

3. **Start the backend API, worker, and frontend in separate terminals:**
   - **Terminal 1 (Backend API on `:8000`):**
     ```bash
     cd backend
     uv run uvicorn app.main:app --reload --port 8000
     ```
   - **Terminal 2 (ARQ Background Worker):**
     ```bash
     cd backend
     uv run arq app.workers.worker.WorkerSettings
     ```
   - **Terminal 3 (Frontend on `:5173`, proxies `/api` to `:8000`):**
     ```bash
     cd frontend
     pnpm dev
     ```
   *(On macOS/Linux with `make`, `make api` and `make web` run the API and frontend shortcuts.)*

---

## Optional Integrations Configuration

### 1. Google OAuth & Exclusive Super Admin Setup
1. Create an OAuth 2.0 Client ID in Google Cloud Console with:
   - **Authorized JavaScript origin:** `http://localhost:5173`
   - **Authorized redirect URI:** `http://localhost:5173/auth/google/callback`
2. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and your personal `AUREVIA_SUPER_ADMIN_EMAIL` in `.env`.
3. Provision your exclusive Super Admin account via CLI:
   ```bash
   cd backend
   uv run python -m app.cli.super_admin provision
   ```
4. Sign in via **Continue with Google** on `/signin` to bind your Google `sub` identifier.

### 2. AI Assistant (`Aurevia Intelligence` via Groq)
Add your Groq API key and a tool-calling model to `.env`, then restart `api` and `worker`:
```env
GROQ_API_KEY=gsk_...
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FALLBACK_MODEL=llama-3.3-70b-versatile
```
Without `GROQ_API_KEY`, the chat widget displays as unavailable and review summaries fall back to a rule-based summary.

### 3. Razorpay Payments (Test Mode)
Without Razorpay keys in development (`APP_ENV=development`), checkout uses a local mock payment dialog. To enable **Razorpay Test Mode**:
```env
RAZORPAY_KEY_ID=rzp_test_...
RAZORPAY_KEY_SECRET=...
RAZORPAY_WEBHOOK_SECRET=...
```
Register a webhook pointing to `https://<your-public-api-url>/api/v1/webhooks/razorpay` (use a tunnel like `cloudflared` locally) for `payment.captured`, `order.paid`, `payment.failed`, `refund.processed`, and `refund.failed`.

---

## Tests & Code Quality

```bash
# Lint, formatting & strict type checks
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests

cd ../frontend
pnpm lint
pnpm format:check
pnpm typecheck

# Unit & Integration Tests
cd ../backend
uv run pytest -q                          # unit tests
RUN_INTEGRATION=1 uv run pytest -v        # full suite (requires Postgres + Redis running)

cd ../frontend
pnpm test                                 # Vitest suite
```

---

## Cloud Deployment (Free Tier Ready)

Deployment manifests are included for deploying at zero cost:
- **Frontend (`frontend/vercel.json`):** Deploy `frontend/` on **Vercel** with `VITE_API_BASE_URL` pointing to your backend URL.
- **Backend (`render.yaml` & `backend/Dockerfile`):** Deploy `backend/` on **Render** (Web Service) backed by **Supabase** (PostgreSQL with `postgis`/`vector` + S3 Storage), **Upstash Redis**, and **Brevo HTTPS API** (`BREVO_API_KEY`, avoiding blocked outbound SMTP ports on free-tier hosts) plus `ENABLE_INLINE_WORKER=true` and `/api/v1/internal/cron/tick` (`X-Cron-Secret`).

---

## Repository Layout

```text
.
├── backend/
│   ├── alembic/           # Database migrations & PostGIS/pgvector setup
│   ├── app/
│   │   ├── agent/         # LangGraph guest, hotel-manager & super-admin AI agents
│   │   ├── api/v1/        # FastAPI endpoints (auth, hotels, bookings, payments, chat, admin)
│   │   ├── cli/           # CLI utilities (exclusive super_admin provisioning)
│   │   ├── core/          # Config, async DB/DSN handling, Redis, security, rate limiting
│   │   ├── models/        # SQLAlchemy 2 models
│   │   ├── services/      # Pricing, inventory, booking, Razorpay, S3 storage, Brevo/SMTP email
│   │   └── workers/       # ARQ background jobs & scheduled maintenance
│   └── tests/             # Unit and Postgres/Redis integration tests
├── frontend/
│   └── src/
│       ├── app/           # Router, layouts & auth guards
│       ├── features/      # Search, hotel detail, checkout, bookings, chat, hotel-dashboard, admin
│       └── lib/           # API client, Razorpay loader, formatters
├── docker/                # Postgres (PostGIS + pgvector) init & SeaweedFS S3 config
├── render.yaml            # Render Blueprint for backend API
└── docker-compose.yml     # Local development stack
```
