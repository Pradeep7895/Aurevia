# HMS — Hotel Booking & Management System

A hotel booking platform for guests, hotels and admins: location-based search with distances, floor-wise and meal-plan pricing, instant booking with Razorpay, verified reviews, an AI booking assistant (LangGraph + Groq), and dashboards for hotel partners and admins.

- Product requirements: [PRD.md](PRD.md)
- Build plan and progress: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)

## Stack

| Part | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic, ARQ worker |
| Data | PostgreSQL 16 + PostGIS + pgvector, Redis, SeaweedFS (S3-compatible storage) |
| Frontend | React 19, Vite, TypeScript, Tailwind CSS 4, shadcn/ui, TanStack Query, Zustand, Leaflet, Recharts |
| AI | LangChain + LangGraph, Groq (`langchain-groq`), Postgres checkpointer |
| Payments | Razorpay (Orders, Checkout.js, signature + webhook verification, refunds) |

## Quick start (everything in Docker)

```bash
cp .env.example .env        # then set JWT_SECRET to a long random string
docker compose up --build
docker compose exec api python -m app.seed      # demo data (20 hotels in 5 cities)
```

| URL | What |
|---|---|
| http://localhost:5173 | Web app |
| http://localhost:8000/api/docs | API docs (Swagger) |
| http://localhost:8025 | Mailpit, catches all dev email (verification links, vouchers) |
| http://localhost:8333 | S3 storage endpoint (SeaweedFS) |

The API applies database migrations automatically when it starts.

### Demo logins (seed data, development only)

| Role | Email | Password |
|---|---|---|
| Admin | `admin@example.com` | `Admin@12345` |
| Guest | `guest@example.com` (also `guest2`–`guest6`) | `Guest@12345` |
| Hotel partner | `owner1@example.com` … `owner20@example.com` (one hotel each) | `Hotel@12345` |

`python -m app.seed --reset` wipes and re-seeds the database.

## Turning on real payments and the assistant

**Razorpay.** Without keys, checkout uses a clearly labelled *test payment* dialog so the whole flow works locally. To use real Razorpay Checkout, add **test mode** keys from the Razorpay dashboard to `.env`:

```env
RAZORPAY_KEY_ID=rzp_test_...
RAZORPAY_KEY_SECRET=...
RAZORPAY_WEBHOOK_SECRET=...   # set the same secret on the webhook in the dashboard
```

Point a Razorpay webhook at `https://<public-url>/api/v1/webhooks/razorpay` (use a tunnel such as `cloudflared` locally) for `payment.captured`, `payment.failed`, `order.paid`, `refund.processed` and `refund.failed`. Bookings confirm from either the browser callback or the webhook, whichever arrives first.

**AI assistant (Groq).** Set a key and a Groq model that supports tool calling, then restart `api` and `worker`:

```env
GROQ_API_KEY=gsk_...
GROQ_MODEL=<a Groq tool-calling model>
GROQ_FALLBACK_MODEL=          # optional
```

Without these, the chat widget shows "assistant offline", and review summaries fall back to a rule-based version.

## What's in it

- **Guests:** search by city, landmark or "near me" with distance from you; filters and map; hotel pages with prices by floor band × meal plan, add-ons and special requests; room-split suggestions for bigger groups; checkout with full, part or pay-at-hotel payment, coupons and GST invoices; 10-minute room holds; instant confirmation; PDF voucher with a QR code; cancellation with the exact refund shown first; verified reviews; wishlist; notifications; AI assistant that can search, compare by reviews, book (you confirm and pay on a card) and manage bookings.
- **Hotel partners:** onboarding with a go-live checklist (profile, map pin, photos, documents, floor bands, room types, rooms in bulk, rate plans) and admin approval; Today view; booking desk (QR or code lookup, check-in with ID check, extra charges, balance collection, check-out, room moves, no-show, cancellation requests); room grid; rates calendar (bulk price, close-out, minimum stay); housekeeping status; review replies; earnings (ADR, occupancy, RevPAR, CSV export).
- **Admins:** platform stats; hotel approvals with document review; users; all bookings (cancel or refund on a guest's behalf, approve hotel cancellation requests); payments and refunds; review moderation; coupons; settings (commission, GST slabs, hold time, ranking); audit log.

## Running backend / frontend on your machine

```bash
docker compose up -d postgres redis storage storage-setup mailpit
make api     # FastAPI on :8000 (uses .env with localhost hosts)
make web     # Vite on :5173 (proxies /api to :8000)
```

## Tests and checks

```bash
make lint            # ruff, mypy, eslint, prettier, tsc
make test-frontend   # vitest
make test-backend    # pytest incl. integration tests (needs postgres, redis and storage running)
```

The backend suite covers pricing rules, the database's double-booking guard, auth and token rotation, onboarding with uploads, the booking and payment flow (including the race for the last room and late payments after a hold expires), hotel operations, reviews, admin actions and the AI agent graph (with a scripted model).

Install the git hooks once:

```bash
backend/.venv/bin/pre-commit install
```

## Repository layout

```
backend/    FastAPI app: api/v1 (routers), services (business rules), models, agent (LangGraph), workers (ARQ jobs)
frontend/   React app: features/* (search, hotel, booking, chat, hotel-dashboard, admin), components, stores
docker/     Postgres image (PostGIS + pgvector) + init SQL, SeaweedFS S3 config
```
