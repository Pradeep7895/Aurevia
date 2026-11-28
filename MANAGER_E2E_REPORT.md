# Phase 5 – Hotel Manager Portal E2E Test Report (AUREVIA)

**Date:** 2026-11-26  
**Tooling:** Playwright Test `1.65.1` (Headless Chromium) against live Vite (`http://localhost:5173`), FastAPI (`http://localhost:8800`), PostgreSQL 16, and Redis.  
**Test Suite:** [manager-portal.spec.ts](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/e2e/manager-portal.spec.ts)  
**Status:** **PASSED (3/3 E2E suites passed in 1.0m; 0 failures; 0 uncaught page or 5xx errors)**

---

## 1. Executive Summary

| # | E2E Test Scenario | Duration | Result | Key Assertions Verified |
|---|---|---:|---|---|
| 1 | Manager login, role-aware logo stays in `/hotel` across refresh & RBAC redirect | 18.4s | **PASSED** | `owner1@example.com` login lands on `/hotel` (`Today` dashboard + `Occupancy tonight` stat); navigating to `/hotel/bookings` and clicking sidebar `<Logo>` returns to `/hotel` before and after `page.reload()`; direct navigation to `/admin` redirects cleanly to `/hotel`; zero horizontal overflow. |
| 2 | Bookings, Booking Desk, Room Grid, Rates Calendar, Rooms & Property modules | 26.9s | **PASSED** | Status `<Select>` dropdown filtering (`Confirmed` -> `All statuses`), Booking Desk inspection (`/hotel/bookings/HMS-*`), Room Grid timeline week navigation (`Next week` / `Today`), Rates & availability view, Rooms & plans tab switching (`Room types & plans`, `Rooms & housekeeping`, `Floors & add-ons`), and Property profile screen. |
| 3 | Reviews & Earnings analytics + CSV download | 12.3s | **PASSED** | `/hotel/reviews` and `/hotel/earnings` (`Net to you` KPIs + chart) render cleanly and trigger a verified `earnings-*.csv` download. |

---

## 2. Selector / Observations

- Verified that the Hotel Manager role-aware `<Logo>` fix cleanly preserves `/hotel` navigation even after browser refresh (`session` restore via `/api/v1/auth/refresh` + Zustand `useAuthStore`).
- Verified custom Radix `<Select>` dropdown menus in `/hotel/bookings` render cleanly and update query state without z-index or focus-trap issues.
