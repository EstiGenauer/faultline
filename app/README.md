# app

**Plane:** A (simulated production)   **Status:** draft (P1a)

## Purpose
The Faultline Demo Shop: a small, fictional online shop that runs in namespace `shop` and is the system learners are on call for. It behaves like a real service (real HTTP, a real database, a real third-party dependency, JSON logs, Prometheus metrics) so that incidents look and feel real. Everything customer-related is **simulated** and labelled as such (`sim_*` metrics, `[SIM]` messages, `sim_pay_*` payment ids).

## What exists today (P1a)

| Path | Component | What it does |
|---|---|---|
| `api/` | **api** (Python 3.13, FastAPI, SQLAlchemy, psycopg 3) | The shop backend. Image `faultline/api:1.7.2`, 3 replicas |
| `payments-sim/` | **payments-sim** (FastAPI) | SIMULATED payment provider. ~60 ms median latency with a long tail, ~0.2 % 5xx (baseline noise). Image `faultline/payments-sim:1.0.0` |
| `db/schema.sql` | **postgres** schema + seed | 5 tables, 24 products, 6 coupons (3 valid, 3 expired). Loaded once when the data volume is empty |

Planned, not built yet: `worker/` and `email-sim/` (order confirmation through RabbitMQ, P1b), the `report-cron` noise job (P1b), `postgres_exporter` custom queries for SLO-3 (P1d), scenario image versions (P2/P3).

## Interfaces

**api** (`Service api:80`, through the edge at http://shop.localhost:8080):

| Route | Purpose | Notable responses |
|---|---|---|
| `GET /products`, `GET /products/{id}` | Browse | 404 unknown product |
| `POST /cart` `{customer_id, items:[{product_id, qty}]}` | Create a cart, returns `cart_id`, `total_cents` | 422 unknown product |
| `POST /coupons/validate` `{code}` | Check a coupon | 404 unknown, **409 `CouponExpired`** |
| `POST /checkout` `{cart_id, coupon_code?, idempotency_key?}` | Create the order, charge payments-sim (1 retry), mark it paid | 201 paid · 200 same `idempotency_key` replayed · 409 expired coupon · **502 `PaymentFailed`** |
| `/livez` · `/readyz` · `/metrics` | Health and metrics | `/readyz` checks **only the database**, never payments (on purpose, see 03 S1) |

Expected business errors are 4xx, so they never count against an SLO (03 §1.4). The DB connection is **not** held while payments is called.

**Metrics** (for diagnosis and warnings; page SLIs come from the edge and the DB, D-033): `app_version_info{app,version}`, `http_requests_total{method,route,code}`, `http_request_duration_seconds`, `db_pool_size`, `db_pool_in_use`, `db_pool_wait_seconds`, `payment_requests_total{outcome}`, `payment_request_duration_seconds`, `orders_paid_total`, `sim_failed_checkouts_total{reason}`, `sim_failed_checkout_value_cents_total`. payments-sim: `payments_sim_charges_total{outcome}`, `payments_sim_charge_duration_seconds`. Both are scraped every 15 s through ServiceMonitors.

**Logs:** one JSON line per request (`ts`, `level`, `msg`, `request_id`, `method`, `route`, `status`, `duration_ms`). `X-Request-ID` is accepted, generated if missing, returned on every response and forwarded to payments-sim. Payment failures log `payment client error: <reason> (<url>)`.

**order.confirm:** after payment the api calls a publisher. In P1a it only logs `order.confirm not published` (no queue yet), so paid orders stay unconfirmed until P1b.

## Configuration

| Env var (api) | Default | Set in cluster by | Notes |
|---|---|---|---|
| `PAYMENT_URL` | `http://localhost:8081` | ConfigMap `api-config` → `http://payments-sim:8081` | The laptop default is realistic and scenario-relevant |
| `DB_POOL_SIZE` | `8` | `api-config` | No overflow. 3 replicas × 8 = 24 of Postgres' 37 usable connections (03 S2 budget) |
| `DB_POOL_TIMEOUT_SECONDS` | `5` | `api-config` | Wait for a free pooled connection |
| `DATABASE_URL` | SQLite in memory (tests) | Deployment, password from Secret `postgres-auth` | |
| `PAYMENT_TIMEOUT_SECONDS` | `3` | — | |
| `AMQP_URL` | empty | — (P1b) | Empty = log-only publisher |
| `APP_VERSION` | `dev` | baked into the image at build time | Always equals the image tag |

payments-sim: `PAYMENTS_ERROR_RATE` (0.002), `PAYMENTS_LATENCY_MEDIAN_MS` (60), `PAYMENTS_LATENCY_SIGMA` (0.5), `PAYMENTS_LATENCY_CAP_MS` (1500).

Image versions are set in `scripts/lib.sh` (`API_VERSION`, `PAYMENTS_SIM_VERSION`) and must match `infra/k8s/base/shop/`; `make shop` refuses to deploy if they differ. Tags are immutable (D-050).

## How to run & test

```bash
make test     # api unit tests: in-memory SQLite + fake payment provider, no cluster needed
make shop     # build missing images, push to localhost:5001, deploy to ns shop, smoke-test the edge
curl http://shop.localhost:8080/products
```

A full customer journey by hand:

```bash
S=http://shop.localhost:8080
CART=$(curl -s -X POST $S/cart -H 'content-type: application/json' \
  -d '{"customer_id":"me","items":[{"product_id":3,"qty":1}]}')
curl -s -X POST $S/checkout -H 'content-type: application/json' \
  -d "{\"cart_id\":\"$(echo $CART | python -c 'import sys,json;print(json.load(sys.stdin)["cart_id"])')\",\"coupon_code\":\"WELCOME10\"}"
```

To change api code: bump `API_VERSION` in `scripts/lib.sh` and the tag in `infra/k8s/base/shop/api.yaml`, then `make shop`. To rebuild an existing tag anyway: `FORCE_BUILD=1 make shop`.

## Failure modes

| Symptom | Cause | Where it shows |
|---|---|---|
| Checkout 502 `PaymentFailed` | payments-sim unreachable / 5xx twice in a row | edge 5xx on the checkout router, `sim_failed_checkouts_total`, log `payment client error` |
| Requests hang, then 500 | DB pool exhausted (`QueuePool limit of size 8 overflow 0 reached`) | `db_pool_in_use` = `db_pool_size`, `db_pool_wait_seconds`, log |
| Pod not Ready | Database unreachable | `/readyz` 503, Service drops the pod |
| Paid orders never confirmed | Expected in P1a: no worker yet | `orders.confirmed_at` is NULL |

## Related decisions
D-033 (SLIs from edge/DB), D-035 (connection budget), D-036 (Python + FastAPI + SQLAlchemy), D-047 … D-050 (P1a).
