"""Faultline Demo Shop API.

Routes (02 §2.1): GET /products, GET /products/{id}, POST /cart,
POST /coupons/validate, POST /checkout, /livez, /readyz, /metrics.
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, text, update
from sqlalchemy.exc import IntegrityError

from . import config, logs
from .db import Database, cart_items, carts, coupons, make_engine, orders, products
from .events import LogOnlyPublisher, Publisher, RabbitPublisher
from .metrics import Metrics
from .payments import PaymentError, PaymentsClient

log = logging.getLogger("shop.api")


# ---------- request bodies ----------

class CartItemIn(BaseModel):
    product_id: int
    qty: int = Field(ge=1, le=10)


class CartIn(BaseModel):
    customer_id: str = Field(min_length=1, max_length=64)
    items: list[CartItemIn] = Field(min_length=1, max_length=20)


class CouponIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)


class CheckoutIn(BaseModel):
    cart_id: str = Field(min_length=1, max_length=36)
    coupon_code: str | None = Field(default=None, max_length=40)
    idempotency_key: str | None = Field(default=None, max_length=64)


def _error(status: int, error: str, detail: str = "") -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": error, "detail": detail})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(ts: datetime) -> datetime:
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def create_app(settings: config.Settings | None = None, *, payments_transport=None,
               publisher: Publisher | None = None) -> FastAPI:
    settings = settings or config.load()
    registry = CollectorRegistry()
    metrics = Metrics(registry)
    metrics.app_version.labels(app="api", version=settings.version).set(1)
    db = Database(make_engine(settings), metrics, settings.pool_size)
    payments = PaymentsClient(settings.payment_url, settings.payment_timeout_s, metrics,
                              transport=payments_transport)
    if publisher is None:
        publisher = RabbitPublisher(settings.amqp_url, metrics) if settings.amqp_url else LogOnlyPublisher()

    app = FastAPI(title="Faultline Demo Shop API", version=settings.version,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db = db
    app.state.settings = settings

    # ---------- middleware: request id, access log, RED metrics ----------

    @app.middleware("http")
    async def observe(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = logs.request_id_var.set(rid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error")
            response = _error(500, "InternalError")
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        route_label = getattr(route, "path", "unmatched")
        if route_label not in ("/metrics", "/livez", "/readyz"):
            metrics.http_requests.labels(request.method, route_label, str(response.status_code)).inc()
            metrics.http_duration.labels(request.method, route_label).observe(elapsed)
            log.info("request", extra={
                "method": request.method, "route": route_label, "status": response.status_code,
                "duration_ms": round(elapsed * 1000, 1),
            })
        response.headers["X-Request-ID"] = rid
        logs.request_id_var.reset(token)
        return response

    # ---------- health and metrics ----------

    @app.get("/livez")
    def livez():
        return {"status": "ok"}

    @app.get("/readyz")
    def readyz():
        # Checks the database only. Dependencies such as payments are not part of
        # readiness: one slow provider must not take every pod out of the Service.
        try:
            with db.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:  # noqa: BLE001
            log.warning("readiness check failed", extra={"error": str(exc)})
            return _error(503, "NotReady", "database unavailable")
        return {"status": "ready", "version": settings.version}

    @app.get("/metrics")
    def prometheus_metrics():
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    # ---------- shop ----------

    @app.get("/products")
    def list_products(limit: int = 50):
        limit = max(1, min(limit, 100))
        with db.connect() as conn:
            rows = conn.execute(select(products).order_by(products.c.id).limit(limit)).mappings().all()
        return {"products": [dict(r) for r in rows]}

    @app.get("/products/{product_id}")
    def get_product(product_id: int):
        with db.connect() as conn:
            row = conn.execute(select(products).where(products.c.id == product_id)).mappings().first()
        if row is None:
            return _error(404, "ProductNotFound")
        return dict(row)

    @app.post("/cart", status_code=201)
    def create_cart(body: CartIn):
        wanted: dict[int, int] = {}
        for item in body.items:
            wanted[item.product_id] = wanted.get(item.product_id, 0) + item.qty
        cart_id = str(uuid.uuid4())
        with db.connect() as conn:
            rows = conn.execute(
                select(products.c.id, products.c.price_cents).where(products.c.id.in_(wanted))
            ).all()
            prices = {r.id: r.price_cents for r in rows}
            missing = sorted(set(wanted) - set(prices))
            if missing:
                return _error(422, "UnknownProduct", f"unknown product ids: {missing}")
            total = sum(prices[pid] * qty for pid, qty in wanted.items())
            conn.execute(insert(carts).values(
                id=cart_id, customer_id=body.customer_id, total_cents=total, created_at=_now()))
            conn.execute(insert(cart_items), [
                {"cart_id": cart_id, "product_id": pid, "qty": qty, "unit_price_cents": prices[pid]}
                for pid, qty in wanted.items()
            ])
        return {"cart_id": cart_id, "total_cents": total}

    def _check_coupon(conn, code: str):
        row = conn.execute(select(coupons).where(coupons.c.code == code)).mappings().first()
        if row is None:
            return None, _error(404, "CouponNotFound")
        if _aware(row["expires_at"]) <= _now():
            # Expected business outcome, logged at info. 4xx never counts against an SLO.
            log.info("coupon rejected", extra={"coupon": code, "reason": "CouponExpired"})
            return None, _error(409, "CouponExpired")
        return row, None

    @app.post("/coupons/validate")
    def validate_coupon(body: CouponIn):
        with db.connect() as conn:
            row, err = _check_coupon(conn, body.code)
        if err:
            return err
        return {"code": row["code"], "percent_off": row["percent_off"], "valid": True}

    @app.post("/checkout", status_code=201)
    def checkout(body: CheckoutIn):
        rid = logs.request_id_var.get()
        order_id = str(uuid.uuid4())

        # 1. Create the order (short transaction; no DB connection is held while paying).
        try:
            with db.connect() as conn:
                if body.idempotency_key:
                    existing = conn.execute(
                        select(orders).where(orders.c.idempotency_key == body.idempotency_key)
                    ).mappings().first()
                    if existing:
                        return JSONResponse(status_code=200, content=_order_view(existing))
                cart = conn.execute(select(carts).where(carts.c.id == body.cart_id)).mappings().first()
                if cart is None:
                    return _error(404, "CartNotFound")
                total = cart["total_cents"]
                if body.coupon_code:
                    coupon, err = _check_coupon(conn, body.coupon_code)
                    if err:
                        return err
                    total = total * (100 - coupon["percent_off"]) // 100
                conn.execute(insert(orders).values(
                    id=order_id, cart_id=cart["id"], customer_id=cart["customer_id"],
                    idempotency_key=body.idempotency_key, coupon_code=body.coupon_code,
                    total_cents=total, status="pending", created_at=_now(),
                ))
        except IntegrityError:
            # Same idempotency key raced in from a retry: return the first order.
            with db.connect() as conn:
                existing = conn.execute(
                    select(orders).where(orders.c.idempotency_key == body.idempotency_key)
                ).mappings().first()
            return JSONResponse(status_code=200, content=_order_view(existing))

        # 2. Charge the customer.
        try:
            charge = payments.charge(order_id, total, rid)
        except PaymentError as exc:
            with db.connect() as conn:
                conn.execute(update(orders).where(orders.c.id == order_id).values(status="payment_failed"))
            metrics.failed_checkouts.labels(reason="payment").inc()
            metrics.failed_checkout_value.inc(total)
            log.error("checkout failed", extra={"order_id": order_id, "error": str(exc)})
            return _error(502, "PaymentFailed", "the payment could not be completed")

        # 3. Mark paid and hand confirmation to the worker.
        paid_at = _now()
        with db.connect() as conn:
            conn.execute(update(orders).where(orders.c.id == order_id).values(
                status="paid", payment_id=charge.payment_id, paid_at=paid_at))
        metrics.orders_paid.inc()
        publisher.order_paid({"order_id": order_id, "customer_id": cart["customer_id"], "total_cents": total})
        log.info("order paid", extra={"order_id": order_id, "total_cents": total})
        return {"order_id": order_id, "status": "paid", "total_cents": total}

    return app


def _order_view(row) -> dict:
    return {"order_id": row["id"], "status": row["status"], "total_cents": row["total_cents"]}


logs.setup()
# Run with uvicorn's factory mode: `uvicorn faultline_api.main:create_app --factory`
