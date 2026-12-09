# QuickCart Hub

A quick-commerce **price-comparison site** (Blinkit / Zepto / Instamart) plus a **multi-vendor marketplace**
with customer, vendor and admin roles — one FastAPI backend, one React frontend.
Built as the Phase 1 take-home for the *AI-Powered Full-Stack Developer / Product Builder* assessment.

**Live demo:** <https://quickcart-hub.onrender.com> (Task 1, price comparison) · <https://quickcart-hub.onrender.com/shop> (Task 2, marketplace) ·
API docs <https://quickcart-hub.onrender.com/docs>. Demo logins are in the table below (and click-to-fill on the login page).
It runs on Render's free plan: after ~15 idle minutes the first request takes about a minute to wake the server.

| Price comparison | Marketplace checkout → vendor fulfilment → admin payouts |
|---|---|
| ![compare](docs/screenshots/01-compare.png) | ![payouts](docs/screenshots/09-admin-payouts.png) |

## What is in here (mapped to the brief)

| Brief | Where it lives |
|---|---|
| **Task 1** – price comparison (search, image, prices per platform, discount, availability, **lowest highlighted**, platform + last-updated, filter & sort) | `frontend/src/pages/Compare.jsx`, `backend/app/routers/compare.py` |
| **Task 1** – data-extraction challenge (requests/JSON, pagination, rate limits, errors, scheduled refresh, product matching) | `backend/app/services/collector.py`, `matching.py`, `routers/mock_platforms.py` — see [How the price data is collected](#how-the-price-data-is-collected) |
| **Task 2** – marketplace: customer (listing, search/filter, cart, checkout, order history), vendor (register, product CRUD, price + stock, orders, status), admin (vendors approve/reject, products, categories, all orders) | `frontend/src/pages/*`, `backend/app/routers/{shop,orders,vendor,admin}.py` |
| **Task 2 bonus** – vendor-wise order splitting, commission, settlement | `backend/app/services/orders.py` — see [Order splitting & commission](#order-splitting--commission) |
| **Task 3** – REST API, CRUD, relationships, auth + role-based access, validation, error handling | `backend/app/{models,schemas,security}.py`, routers; interactive docs at `/docs` |
| **Task 4** – AI tooling, GitHub, commits, README, env vars, deployment | this file, `.env.example`, `Dockerfile`s, `docker-compose.yml`, `.github/workflows/ci.yml` |
| **Task 5** – explaining the code | the *why* is written down in code comments and in the sections below |

## Quick start

Requirements: Python 3.11+ and Node 20+.

```bash
# 1) API  (http://127.0.0.1:8000, docs at /docs)
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp ../.env.example .env                                  # optional; defaults work for local dev
uvicorn app.main:app --reload

# 2) Web app  (http://localhost:5173)  -- in a second terminal
cd frontend
npm install
npm run dev
```

On first start with an empty database the API seeds demo data (3 platforms, 20 grocery products incl. the five
sample rows from the brief, 2 approved vendors with 8 products, 1 pending vendor). Delete `backend/quickcart.db` to reset.

| Role | Email | Password |
|---|---|---|
| Customer | `customer@quickcart.dev` | `Customer@123` |
| Vendor (TechNest, 10 % commission) | `vendor1@quickcart.dev` | `Vendor@123` |
| Vendor (HomeHaven, 12 %) | `vendor2@quickcart.dev` | `Vendor@123` |
| Vendor (pending approval) | `vendor3@quickcart.dev` | `Vendor@123` |
| Admin | `admin@quickcart.dev` | `Admin@123` |

The login page has click-to-fill buttons for these. **Change `SECRET_KEY` and the admin password for any real deployment.**

**Docker** (Postgres + API + nginx-served frontend): `docker compose up --build`, then open <http://localhost:8080>
(API docs: <http://localhost:8000/docs>).

**Tests:** `cd backend && python -m pytest -q` (75 tests, ~15 s, no network needed). Two more tests race concurrent checkouts on a real
PostgreSQL; they run when `QUICKCART_PG_TEST_URL` points at a throwaway database (CI starts one; the local command is at the top of `tests/test_concurrency_pg.py`).

## Architecture

```
 React (Vite)  ──/api──▶  FastAPI ──SQLAlchemy──▶  SQLite (dev) / PostgreSQL (prod)
   pages, auth,             │  routers: auth, compare, shop, orders, vendor, admin
   cart (localStorage)      │  services: orders (checkout/commission), matching, collector
                            │
                            ├─ /mock/{blinkit,zepto,instamart}/search   ← simulated platform APIs
                            └─ collector job ── HTTP ──▶ (the URL above, or any permitted real source)
```

* **Backend**: FastAPI + SQLAlchemy 2 + Pydantic v2. Money is `Decimal`/`NUMERIC(10,2)`, never float.
* **Auth**: email + password → JWT (HS256). Passwords hashed with scrypt (stdlib). Role is stored on the user and
  re-read from the database on every request (`security.get_current_user`), so a disabled account stops working
  immediately. Sign-up can only ever create a *customer*; vendors start *pending*; admin is seeded.
* **Frontend**: React 19 + React Router, plain CSS. The cart lives in `localStorage`; the server re-checks price and stock at checkout.

## Data model

```
users ─┬─< orders ─┬─< order_items >─ products >─ categories
       │           ├── payments            │  └── inventory (1:1)
       │           └─< commissions         └── vendors  (vendors 1:1 users)
platforms ─< product_prices >─ catalog_items          (price-comparison side)
```

`Users, Vendors, Products, Categories, Inventory, Orders, Order_Items, Payments, Commissions, Product_Prices, Platforms`
are all real tables (see `backend/app/models.py`). `catalog_items` is the platform-independent product ("Amul Milk 500ml");
`product_prices` is the latest price of that item on one platform (unique per item+platform).

## How the price data is collected

**Honest starting point:** Blinkit and Zepto sit behind Cloudflare / bot protection and their terms prohibit scraping.
This project therefore does **not** attack those sites and does not try to defeat CAPTCHAs. The brief itself says
"using permitted data sources", so the pipeline is built so that *only the data source changes* when you have one.

```
adapter ──▶ ResilientClient ──▶ collect() ──▶ ingest() ──▶ product_prices
(1 per      retries, backoff,    pagination    match to a     (upsert latest price
platform)   Retry-After, polite  over every    catalog item,   + fetched_at)
            delay, timeouts      search query  create if new
```

1. **Source** – the backend serves three simulated partner APIs at `/mock/<platform>/search`. Each has its *own* JSON shape
   (Blinkit: `products[]` + `next_page`; Zepto: `data.items[]`, **prices in paise**, `hasMore`; Instamart: `results[]` + `total_pages`),
   pagination, price drift over time (`MOCK_PRICE_JITTER`) and a sliding-window **rate limit that answers HTTP 429 + `Retry-After`**.
2. **Adapters** (`collector.py`) – one small class per platform turns that shape into a common `RawListing`.
   A real permitted source (partner/affiliate feed, data provider, an official API) = one new adapter.
3. **`ResilientClient`** – timeouts; retries on network errors, 429 and 5xx with exponential backoff (0.5 s, 1 s, 2 s, 4 s);
   honours `Retry-After`; never retries 4xx like 404/403; a minimum gap between our own requests; invalid JSON (e.g. a captcha HTML page) is an error, not a crash.
4. **Pagination** – `collect()` follows every page of every search query, de-duplicates SKUs, and caps pages so a buggy "next" cursor cannot loop forever.
5. **Product matching** (`matching.py`) – listings are titled differently on each app. We normalise text (case, punctuation, `Lay's`→`lays`,
   filler words), parse the pack size into a base unit (`1 kg` = `1000 g`; different size ⇒ never the same product), require the same brand,
   then score the remaining words. Unmatched listings create a new catalogue item. In production you would match on barcode/GTIN first and use this as the fallback — limits are documented at the top of the file.
6. **Scheduled refresh** – `REFRESH_INTERVAL_MINUTES` starts a background thread; admins can also press **“Refresh prices now”**
   (`POST /api/compare/refresh`). One platform failing never blocks the others (errors are reported per platform).
7. **Honesty in the UI** – every price row shows *updated x min ago*; the page has a “How is this data collected?” panel with per-platform freshness.
8. **Delivery time** matters in quick commerce, so each platform carries a typical delivery promise (⏱ 10 min / 15 min) next to its price. A real integration would read a per-location ETA from the platform's serviceability API.

If the data source were a real site that *does* permit automated access, the extra tools would be: Playwright for pages that only render
client-side, a per-location context (latitude/longitude / pincode — prices and stock differ by dark store), caching with a staleness TTL, and a request budget well inside the site's limits.

“Lowest price” means the lowest **available** price: an out-of-stock listing is shown but can never win (e.g. Farm Eggs are cheapest on Zepto but out of stock there, so Blinkit is highlighted).

## Order splitting & commission

* One checkout = one `Order` with several `OrderItem`s; **each item carries its vendor and its own status**
  (`placed → confirmed → shipped → delivered`, or `cancelled` from placed/confirmed). A vendor only ever sees and changes *their* items;
  the customer sees one order whose status is derived from its items.
* For every *(order, vendor)* pair there is one `Commission` row: `gross = Σ vendor's live line totals`,
  `fee = gross × rate / 100` (rate frozen on the row at order time), `payout = gross − fee`, all `Decimal` rounded half-up to paise.
  Example from the tests: ₹3,998 of TechNest items at 10 % → fee ₹399.80, payout ₹3,598.20; ₹1,347 of HomeHaven items at 12 % → ₹161.64 / ₹1,185.36.
* **Stock** is checked and decremented in the same transaction as the order. On PostgreSQL the `inventory` rows are locked first
  (`SELECT … FOR UPDATE`, in product-id order so two carts can't deadlock), so a second buyer waits and then sees the reduced stock:
  10 simultaneous buyers for the last 3 units → exactly 3 orders, 7 × "409 sold out" (`tests/test_concurrency_pg.py`). Duplicate cart lines are merged before checking.
* **Cancelling** an item restocks it, refunds it (`payments.refunded_amount`) and recalculates that vendor's commission.
* **Settlement** (admin → *Commission & payouts → Run settlement*) marks a commission `settled` only after all of that vendor's items in the order
  are delivered/cancelled; running it twice is harmless. COD payments become `paid` once every remaining item is delivered (also when a cancellation is what completes the order). Payments use a demo gateway (no real charge).

## API overview

Everything is documented interactively at **`/docs`** (OpenAPI). Highlights:

| Area | Endpoints |
|---|---|
| Auth | `POST /api/auth/register` · `register-vendor` · `login` · `GET /api/auth/me` |
| Compare (public) | `GET /api/compare/search?q=&platforms=&in_stock_only=&min_price=&max_price=&sort=` · `/platforms` · `/status` · `POST /refresh` (admin) |
| Shop (public) | `GET /api/categories` · `GET /api/products?q=&category_id=&min_price=&max_price=&in_stock=&sort=&page=` · `/api/products/{id}` |
| Customer | `POST /api/orders/checkout` · `GET /api/orders` · `GET /api/orders/{id}` |
| Vendor | `GET/POST /api/vendor/products` · `PUT/DELETE …/{id}` · `GET /api/vendor/orders` · `PATCH /api/vendor/order-items/{id}/status` · `GET /api/vendor/earnings` |
| Admin | `/api/admin/vendors` (+ approve / reject / commission) · `/products` · `/categories` · `/orders` · `/commissions` · `POST /settlements/run` · `/stats` |

Errors are JSON `{"detail": …}` with meaningful codes: 401 not logged in, 403 wrong role / vendor not approved, 404 not found
(also used for “someone else's order/product” so existence isn't leaked), 409 conflicts (duplicate email, out of stock, illegal status change), 422 validation.

## Security notes

Passwords: scrypt + per-user salt. Same error for unknown user and wrong password. Role can't be chosen at sign-up. Ownership is enforced in queries
(`WHERE vendor_id = …`, `WHERE customer_id = …`), not just in the UI. All inputs are validated by Pydantic (lengths, `price > 0`, quantities, enums) and all SQL goes through the ORM (no string-built SQL).
Not done (would be next): rate-limiting `/auth/login`, refresh tokens / token revocation, email verification, CSRF is N/A (Bearer tokens, no cookies).

## Configuration

All settings are environment variables — see [`.env.example`](.env.example): `DATABASE_URL` (SQLite or PostgreSQL/Supabase), `SECRET_KEY`,
`ADMIN_EMAIL`/`ADMIN_PASSWORD`, `AUTO_SEED`, `DEFAULT_COMMISSION_RATE`, `CORS_ORIGINS`, `MOCK_PLATFORM_BASE_URL`, `REFRESH_INTERVAL_MINUTES`, `MOCK_PRICE_JITTER`; frontend: `VITE_API_URL`.
Secrets are never committed (`.env` is git-ignored).

## Deployment

* **Render (one service + Postgres):** [`render.yaml`](render.yaml) is a Blueprint: *Dashboard → New → Blueprint → this repo → Apply*.
  It creates a free PostgreSQL database and one web service built from the root [`Dockerfile`](Dockerfile), where the API also serves the
  built React app (`STATIC_DIR`, [`app/spa.py`](backend/app/spa.py)), so the whole product is one URL with no CORS. `SECRET_KEY` is generated by Render.
  Free plan: the service sleeps after ~15 idle minutes (the first request then takes about a minute) and the free database expires after 30 days.
  The image was run locally the way Render runs it (`PORT=10000`, a plain `postgresql://` URL) and passed the same 35-step smoke test.
* **Containers:** `docker-compose.yml` runs PostgreSQL + the API + the built frontend behind nginx (which proxies `/api` to the API, so there is no CORS to configure).
* **Split hosting** also works: `backend/` as a web service with `DATABASE_URL` (Postgres/Supabase) and a strong `SECRET_KEY`, `frontend/` on
  Vercel/Netlify with `VITE_API_URL=https://<your-api>`, and that site's origin added to the API's `CORS_ORIGINS`.
* Tables are created on start (`create_all`); a bigger system would switch to Alembic migrations.
* CI (`.github/workflows/ci.yml`) runs the backend tests (with a PostgreSQL service for the concurrency tests), the frontend build and the deploy image build on every push.
* The compose stack was run end to end locally: a scripted smoke test through nginx (compare + admin refresh, sign-up, role guards, multi-vendor checkout,
  a 10-buyer stock race, vendor status flow, cancel/restock, settlement) passed 35/35 on PostgreSQL 16.

## How AI was used

This project was built with **Claude Code** (Anthropic's AI coding agent) as a pair-programmer: it generated the first version of the modules,
the tests and this documentation, and was used to run the app and the browser flows against the real servers.
Things the AI got wrong and that were caught while building (a few examples of the debugging loop):

* A regex back-reference written through a normal Python string was silently turned into control characters in `mock_platforms.py`; it was found by dumping the line with `cat -A` and rewritten.
* The checkout stock lock (`SELECT … FOR UPDATE`) would have been rejected by PostgreSQL because of the outer joins the query loads; found by compiling the statement for the PostgreSQL dialect and "fixed" with `FOR UPDATE OF products`.
  That fix ran, but **did not stop overselling**: a race test on real PostgreSQL (10 buyers, 3 in stock) produced 10 orders. Checkout never updates the
  `products` rows, so a buyer who waited for the lock still saw the stock it had read before the other buyer committed. Fixed by locking the `inventory`
  rows themselves (in id order), and the race is now a regression test that runs in CI. (SQLite, used by the main suite, has no row locks, so only a real Postgres could show this.)
* Render gives a database URL without a driver (`postgresql://…`); the SQLAlchemy version in the image reads that as psycopg 3, which isn't installed,
  so the deployed app would have crashed on start. Found by running the deploy image locally with that exact URL; `config.normalize_database_url` now names psycopg2.
* A COD order where one item was delivered and the last open item was then cancelled showed "delivered" but kept its payment "pending" forever,
  because only the *delivered* transition checked for completion. Found by the compose smoke test; now checked after every status change, with a test.
* The first JWT secret was shorter than HS256 recommends; the test run surfaced `InsecureKeyLengthWarning`, so the default dev secret was lengthened.
* The first visual pass of the comparison cards wrapped badly (platform names and badges); fixed after reviewing screenshots.

AI-generated code was run, tested (77 backend tests incl. 2 on real PostgreSQL, a docker-compose smoke run, and a scripted browser walk-through of every role) and reviewed before being kept.

## Known limitations / next steps

Real-source adapters need a permitted data agreement; no price history table (only latest price) — a `price_snapshots` table would enable charts;
no payment gateway (demo only) — Razorpay/Stripe would plug in at `services/orders.checkout`; product images are generated placeholders or vendor-supplied URLs (no uploads);
login rate-limiting and refresh tokens; per-location prices/ETAs; Alembic migrations.
