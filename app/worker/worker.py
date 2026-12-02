"""Order-confirmation worker (Plane A, 02 §2.1).

Consumes order.confirm, sends the confirmation email through email-sim, and marks
the order confirmed in Postgres. Messages are processed one at a time, in order.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from datetime import datetime, timezone

import httpx
import pika
import psycopg
from prometheus_client import Counter, Gauge, Histogram, start_http_server
from pydantic import BaseModel, ValidationError

VERSION = os.getenv("APP_VERSION", "dev")
AMQP_URL = os.getenv("AMQP_URL", "amqp://guest:guest@localhost:5672/%2F")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://shop@localhost:5432/shop")
EMAIL_URL = os.getenv("EMAIL_URL", "http://localhost:8082").rstrip("/") + "/send"
PREFETCH = int(os.getenv("PREFETCH", "1"))
METRICS_PORT = int(os.getenv("METRICS_PORT", "9000"))

# Topology. Must match app/api/src/faultline_api/events.py (tests check both).
EXCHANGE = "orders"
QUEUE = "order.confirm"
ROUTING_KEY = "order.confirm"
QUEUE_ARGS = {"x-queue-type": "quorum", "x-delivery-limit": -1}

# ---------- logging ----------


class JsonFormatter(logging.Formatter):
    _std = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}

    def format(self, record):
        line = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(), "logger": record.name, "msg": record.getMessage(),
        }
        line.update({k: v for k, v in vars(record).items() if k not in self._std and not k.startswith("_")})
        return json.dumps(line, default=str)


log = logging.getLogger("shop.worker")

# ---------- metrics ----------

APP_VERSION = Gauge("app_version_info", "Running app version (always 1)", ["app", "version"])
PROCESSED = Counter("messages_processed", "order.confirm messages processed and acked", ["result"])
FAILED = Counter("messages_failed", "order.confirm messages that failed and were requeued", ["reason"])
DURATION = Histogram("message_processing_seconds", "Time to process one message",
                     buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))
OLDEST = Gauge("oldest_unconfirmed_order_age_seconds",
               "Age of the oldest paid but unconfirmed order (worker's own view; SLO-3 uses the DB exporter)")


# ---------- message handling (pure logic, unit-tested) ----------

class OrderConfirm(BaseModel):
    order_id: str
    customer_id: str
    total_cents: int


class OrderNotFound(Exception):
    pass


def describe(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        err = exc.errors()[0]
        field = ".".join(str(p) for p in err["loc"]) or "<body>"
        if err["type"] == "missing":
            return f"ValidationError: field '{field}' required"
        return f"ValidationError: field '{field}' {err['msg']}"
    if isinstance(exc, json.JSONDecodeError):
        return "ValidationError: body is not valid JSON"
    return f"{type(exc).__name__}: {exc}"


def parse(body: bytes) -> OrderConfirm:
    return OrderConfirm.model_validate(json.loads(body))


class Confirmer:
    """Talks to email-sim and Postgres. Injected so tests can replace it."""

    def __init__(self) -> None:
        self.http = httpx.Client(timeout=3)
        self.conn: psycopg.Connection | None = None

    def _db(self) -> psycopg.Connection:
        if self.conn is None or self.conn.closed:
            self.conn = psycopg.connect(DATABASE_URL, autocommit=True, application_name="shop-worker")
        return self.conn

    def order_status(self, order_id: str) -> str | None:
        """'confirmed', 'unconfirmed', or None if the order does not exist."""
        try:
            row = self._db().execute(
                "SELECT confirmed_at IS NOT NULL FROM orders WHERE id = %s", (order_id,)).fetchone()
        except psycopg.OperationalError:
            self.conn = None
            raise
        if row is None:
            return None
        return "confirmed" if row[0] else "unconfirmed"

    def send_email(self, msg: OrderConfirm) -> None:
        resp = self.http.post(EMAIL_URL, json={
            "to": f"{msg.customer_id}@customers.sim", "order_id": msg.order_id,
            "subject": f"[SIM] Your Faultline order {msg.order_id[:8]} is confirmed",
        })
        resp.raise_for_status()

    def mark_confirmed(self, order_id: str) -> None:
        # Idempotent: a redelivered copy never confirms twice.
        self._db().execute(
            "UPDATE orders SET confirmed_at = now(), status = 'confirmed' "
            "WHERE id = %s AND confirmed_at IS NULL", (order_id,))


def process(body: bytes, confirmer) -> str:
    """Returns 'confirmed' or 'duplicate'. Raises on any failure."""
    msg = parse(body)
    status = confirmer.order_status(msg.order_id)
    if status is None:
        raise OrderNotFound(f"order {msg.order_id} not found")
    if status == "confirmed":
        return "duplicate"
    confirmer.send_email(msg)
    confirmer.mark_confirmed(msg.order_id)
    return "confirmed"


def on_message(ch, method, props, body, confirmer) -> None:
    start = time.perf_counter()
    message_id = getattr(props, "message_id", None)
    try:
        result = process(body, confirmer)
    except Exception as exc:  # noqa: BLE001
        reason = describe(exc)
        FAILED.labels(reason=type(exc).__name__).inc()
        log.error(f"processing failed, requeueing: {reason}", extra={
            "message_id": message_id, "redelivered": method.redelivered,
            "publisher": (props.headers or {}).get("publisher") if props else None,
        })
        ch.basic_nack(method.delivery_tag, requeue=True)  # retry later
    else:
        PROCESSED.labels(result=result).inc()
        log.info("order confirmed" if result == "confirmed" else "duplicate delivery, already confirmed",
                 extra={"message_id": message_id})
        ch.basic_ack(method.delivery_tag)
    finally:
        DURATION.observe(time.perf_counter() - start)


# ---------- background gauge ----------

def watch_oldest(stop: threading.Event) -> None:
    conn = None
    while not stop.wait(30):
        try:
            if conn is None or conn.closed:
                conn = psycopg.connect(DATABASE_URL, autocommit=True, application_name="shop-worker-stats")
            age = conn.execute(
                "SELECT coalesce(extract(epoch FROM now() - min(paid_at)), 0) FROM orders "
                "WHERE paid_at IS NOT NULL AND confirmed_at IS NULL").fetchone()[0]
            OLDEST.set(float(age))
        except Exception as exc:  # noqa: BLE001
            conn = None
            log.warning("could not read oldest unconfirmed order age", extra={"error": repr(exc)})


# ---------- main loop ----------

def main() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    logging.getLogger("pika").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    APP_VERSION.labels(app="worker", version=VERSION).set(1)
    start_http_server(METRICS_PORT)
    threading.Thread(target=watch_oldest, args=(threading.Event(),), daemon=True).start()

    confirmer = Confirmer()
    params = pika.URLParameters(AMQP_URL)
    params.heartbeat = 30
    while True:
        try:
            conn = pika.BlockingConnection(params)
            ch = conn.channel()
            ch.exchange_declare(EXCHANGE, exchange_type="direct", durable=True)
            ch.queue_declare(QUEUE, durable=True, arguments=QUEUE_ARGS)
            ch.queue_bind(QUEUE, EXCHANGE, routing_key=ROUTING_KEY)
            ch.basic_qos(prefetch_count=PREFETCH)
            ch.basic_consume(QUEUE, lambda c, m, p, b: on_message(c, m, p, b, confirmer))
            log.info("consuming", extra={"queue": QUEUE, "prefetch": PREFETCH, "version": VERSION})
            ch.start_consuming()
        except pika.exceptions.AMQPError as exc:
            log.warning("broker connection lost, reconnecting in 5 s", extra={"error": repr(exc)})
            time.sleep(5)


if __name__ == "__main__":
    main()
