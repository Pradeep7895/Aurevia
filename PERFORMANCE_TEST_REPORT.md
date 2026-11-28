# Phase 7 – Performance & Load Test Report (AUREVIA)

**Date:** 2026-11-26  
**Scope:** Concurrent API latency & throughput benchmarking against live FastAPI + PostgreSQL 16 + Redis (`http://localhost:8800`), plus Vite 8 production build & bundle splitting analysis.  
**Status:** **PASSED (240/240 concurrent requests succeeded with 0 errors after optimization; 211x latency reduction on `/api/v1/hotels/featured`)**

---

## 1. API Concurrency & Latency Benchmark (`load_bench.py`)

**Test Parameters:** `60` requests per endpoint at `15` concurrent connections (`240` total live requests across 4 hot public endpoints) via `httpx.AsyncClient`.

### Before Optimization (Baseline Observation)

| Endpoint | Cold (ms) | Min (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Throughput | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/v1/health` | 461.62 | 95.31 | 753.10 | 1339.75 | 1374.59 | 1390.39 | 16.8 req/s | 0 |
| `GET /api/v1/hotels/featured` | 872.91 | 2254.02 | **10015.58** | **15004.90** | **15021.76** | **15023.50** | **1.4 req/s** | **4 (Timeout)** |
| `GET /api/v1/places/suggest?q=Ja` | 19.70 | 88.82 | 206.64 | 455.57 | 478.03 | 507.34 | 60.6 req/s | 0 |
| `GET /api/v1/hotels/search?q=Jaipur` | 502.73 | 85.58 | 171.32 | 264.79 | 283.71 | 300.05 | 81.9 req/s | 0 |

### Critical Performance Bottleneck Discovered & Fixed
- **Location:** [hotels.py](file:///c:/Users/ASUS/OneDrive/Desktop/HMS-Pradeep/HMS%20Pradeep/backend/app/api/v1/hotels.py#L117-L155) (`GET /api/v1/hotels/featured`)
- **Root Cause:** Unlike `/api/v1/hotels/search`, `featured_hotels()` did not cache its serialized payload in Redis and ran repeated per-hotel pricing queries (`search_service._price_hotel`) against PostgreSQL on every concurrent homepage load, saturating DB connections (`10s` median latency, `4/60` client timeouts at 15s).
- **Fix:** Added `RedisDep` (`featured:{limit}:{tomorrow.isoformat()}`) with a 60-second TTL matching `search_hotels()`.

### After Optimization (Post-Fix Benchmark)

| Endpoint | Cold (ms) | Min (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Throughput | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /api/v1/health` | 92.46 | 31.30 | 98.61 | 174.26 | 186.77 | 193.58 | **130.4 req/s** | 0 |
| `GET /api/v1/hotels/featured` | 4.92 | 16.24 | **47.29** | **56.77** | **62.18** | **69.70** | **298.3 req/s** | **0** |
| `GET /api/v1/places/suggest?q=Ja` | 29.56 | 70.76 | 102.06 | 186.11 | 201.71 | 203.70 | **123.6 req/s** | 0 |
| `GET /api/v1/hotels/search?q=Jaipur` | 89.40 | 18.22 | 46.68 | 59.85 | 65.06 | 69.69 | **302.3 req/s** | 0 |

**Result:** Median latency on `/api/v1/hotels/featured` improved from **10,015.58 ms** to **47.29 ms** (**~211x speedup**), throughput climbed from **1.4 req/s** to **298.3 req/s** (**~213x gain**), and concurrent errors dropped from **4** to **0**.

---

## 2. Frontend Production Build & Bundle Size (`vite build`)

- **Command:** `tsc -b && vite build` (`vite v8.3.8`) -> built cleanly in **2.29s** (`3865` modules transformed).
- **Route Lazy Splitting:** Verified all portal dashboards & checkout routes split cleanly into lightweight route chunks (`OverviewPage` 10.76 kB gzip, `RoomsPage` 6.54 kB gzip, `CheckoutPage` 4.33 kB gzip, `MyBookingsPage` 1.50 kB gzip, `CSS` 24.16 kB gzip).
- **Advisory Note:** Main entry vendor/UI chunk (`index-*.js`: `967.94 kB` raw / `296.11 kB` gzip) and Recharts chunk (`CartesianChart-*.js`: `391.55 kB` / `111.56 kB` gzip) could optionally use manual vendor rollup chunking (`manualChunks`) for further cache granularity if desired, though gzipped initial transfer (`296 kB` JS + `24 kB` CSS) loads rapidly.
