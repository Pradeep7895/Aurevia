# Phase 4 – Guest Portal E2E Test Report (AUREVIA)

**Date:** 2026-11-26  
**Tooling:** Playwright Test `1.65.1` (Headless Chromium) against live Vite frontend (`http://localhost:5173`), FastAPI backend (`http://localhost:8800`), PostgreSQL 16, Redis, and SeaweedFS.  
**Test Suite:** [guest-portal.spec.ts](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/frontend/e2e/guest-portal.spec.ts)  
**Status:** **PASSED (4/4 E2E journeys passed in 59.7s; 0 failures; 0 uncaught page or 5xx errors)**

---

## 1. Executive Summary

| # | E2E Test Scenario | Duration | Result | Key Assertions Verified |
|---|---|---:|---|---|
| 1 | Landing page renders AUREVIA brand, hero, destinations & zero errors | 8.0s | **PASSED** | `AUREVIA` title & wordmark, `AUREVIA STAYS` hero pill, scroll compaction, `0` horizontal overflow, `0` console/5xx errors. |
| 2 | Guest login, role-aware logo nav, search & wishlist flow | 16.4s | **PASSED** | Sign-in with `guest@example.com`, `/search` navigation, AUREVIA `<Logo>` stays on `/`, Jaipur date/guest search renders hotel cards, wishlist toggle persists on `/wishlist` & cleans up. |
| 3 | Full booking lifecycle: room pick -> checkout -> mock pay -> downloads -> cancel | 24.8s | **PASSED** | Room floor/rate-plan `PriceCell` selection, live Quote calculation, `Reserve -> /checkout`, house-rules consent, Mock Razorpay (`Pay (test)`), `/bookings/HMS-*?new=1` confirmation banner, **Voucher PDF**, **Invoice PDF**, and **Calendar `.ics`** real browser downloads verified, appears under `Upcoming` tab, and cancels cleanly via UI dialog. |
| 4 | Guest profile & Aurevia Intelligence assistant routes | 6.8s | **PASSED** | `/profile` account form and `/assistant` (`Aurevia Intelligence` + `New chat`) load cleanly with zero console/runtime errors. |

---

## 2. Selector / Environment Notes

- Strict Playwright locators revealed duplicate link accessible names on the homepage (`Explore` navbar pill vs `Explore hotels` footer link) and two `Aurevia Intelligence` headings inside `/assistant`; scoped locators (`exact: true` / `.first()`) cleanly disambiguated these controls.
- Verified that unauthenticated initial page loads emit an expected `401` on the initial background `/api/v1/auth/refresh` bootstrap call before sign-in; zero `5xx` or unexpected runtime errors occurred across all four full browser journeys.
