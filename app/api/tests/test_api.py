"""API tests on in-memory SQLite with a fake payment provider (no network, no Postgres)."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from faultline_api.config import Settings
from faultline_api.db import coupons, metadata, orders, products
from faultline_api.main import create_app

SCHEMA_SQL = Path(__file__).resolve().parents[2] / "db" / "schema.sql"


class RecordingPublisher:
    def __init__(self):
        self.sent: list[str] = []

    def order_paid(self, order: dict) -> None:
        self.sent.append(order["order_id"])


def settings(**over) -> Settings:
    base = dict(version="test", database_url="sqlite+pysqlite:///:memory:", pool_size=2,
                pool_timeout_s=1, payment_url="http://payments-sim:8081", payment_timeout_s=1, amqp_url="")
    base.update(over)
    return Settings(**base)


def ok_provider(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"payment_id": "sim_pay_test"})


def make_client(handler=ok_provider, **over):
    publisher = RecordingPublisher()
    app = create_app(settings(**over), payments_transport=httpx.MockTransport(handler), publisher=publisher)
    engine = app.state.db.engine
    metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with engine.begin() as conn:
        conn.execute(insert(products), [
            {"id": 1, "sku": "MUG-001", "name": "Mug", "price_cents": 1000},
            {"id": 2, "sku": "TEE-001", "name": "Tee", "price_cents": 2500},
        ])
        conn.execute(insert(coupons), [
            {"code": "WELCOME10", "percent_off": 10, "expires_at": now + timedelta(days=30)},
            {"code": "SUMMER25", "percent_off": 25, "expires_at": now - timedelta(days=30)},
        ])
    return TestClient(app), app, publisher


@pytest.fixture
def client():
    c, app, publisher = make_client()
    c.publisher = publisher
    c.app_ref = app
    return c


def new_cart(c, items=None):
    r = c.post("/cart", json={"customer_id": "cust-1", "items": items or [{"product_id": 1, "qty": 2}]})
    assert r.status_code == 201, r.text
    return r.json()


def test_health_and_version_metric(client):
    assert client.get("/livez").status_code == 200
    assert client.get("/readyz").json()["status"] == "ready"
    body = client.get("/metrics").text
    assert 'app_version_info{app="api",version="test"} 1.0' in body
    assert "db_pool_size 2.0" in body


def test_products(client):
    assert len(client.get("/products").json()["products"]) == 2
    assert client.get("/products/2").json()["sku"] == "TEE-001"
    assert client.get("/products/99").status_code == 404


def test_cart_total_and_unknown_product(client):
    cart = new_cart(client, [{"product_id": 1, "qty": 2}, {"product_id": 2, "qty": 1}])
    assert cart["total_cents"] == 4500
    r = client.post("/cart", json={"customer_id": "c", "items": [{"product_id": 42, "qty": 1}]})
    assert r.status_code == 422


def test_coupons(client):
    assert client.post("/coupons/validate", json={"code": "WELCOME10"}).json()["percent_off"] == 10
    assert client.post("/coupons/validate", json={"code": "SUMMER25"}).status_code == 409
    assert client.post("/coupons/validate", json={"code": "NOPE"}).status_code == 404


def test_checkout_pays_and_publishes(client):
    cart = new_cart(client)
    r = client.post("/checkout", json={"cart_id": cart["cart_id"], "coupon_code": "WELCOME10"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "paid" and body["total_cents"] == 1800
    assert client.publisher.sent == [body["order_id"]]
    with client.app_ref.state.db.engine.connect() as conn:
        row = conn.execute(select(orders)).mappings().one()
    assert row["paid_at"] is not None and row["confirmed_at"] is None


def test_checkout_expired_coupon_is_4xx_not_5xx(client):
    cart = new_cart(client)
    r = client.post("/checkout", json={"cart_id": cart["cart_id"], "coupon_code": "SUMMER25"})
    assert r.status_code == 409


def test_checkout_idempotency_key_returns_first_order(client):
    cart = new_cart(client)
    first = client.post("/checkout", json={"cart_id": cart["cart_id"], "idempotency_key": "k1"})
    again = client.post("/checkout", json={"cart_id": cart["cart_id"], "idempotency_key": "k1"})
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["order_id"] == again.json()["order_id"]
    assert len(client.publisher.sent) == 1


def test_payment_retried_once_then_succeeds():
    calls = []

    def flaky(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) == 1 else httpx.Response(200, json={"payment_id": "p"})

    c, _, _ = make_client(flaky)
    cart = new_cart(c)
    assert c.post("/checkout", json={"cart_id": cart["cart_id"]}).status_code == 201
    assert len(calls) == 2


def test_payment_down_gives_502_and_counts_failure():
    def refused(request):
        raise httpx.ConnectError("connection refused")

    c, _, publisher = make_client(refused)
    cart = new_cart(c)
    r = c.post("/checkout", json={"cart_id": cart["cart_id"]})
    assert r.status_code == 502 and r.json()["error"] == "PaymentFailed"
    assert publisher.sent == []
    assert 'sim_failed_checkouts_total{reason="payment"} 1.0' in c.get("/metrics").text


def test_request_id_is_echoed(client):
    r = client.get("/products", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"


def test_schema_sql_matches_table_definitions():
    sql = SCHEMA_SQL.read_text(encoding="utf-8")
    in_sql = set(re.findall(r"CREATE TABLE (\w+)", sql))
    assert in_sql == set(metadata.tables)
    for table in metadata.tables.values():
        block = re.search(rf"CREATE TABLE {table.name} \((.*?)\n\);", sql, re.S).group(1)
        for col in table.columns:
            assert re.search(rf"^\s+{col.name}\s", block, re.M), f"{table.name}.{col.name} missing in schema.sql"
