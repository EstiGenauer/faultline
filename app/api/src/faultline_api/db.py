"""Database access: SQLAlchemy Core tables and a bounded connection pool.

The pool is deliberately small and has no overflow (03 S2 connection budget, D-035):
3 api replicas x pool_size must fit inside Postgres' 37 usable connections.
The production schema and seed data live in app/db/schema.sql; these table
definitions must match it (tests/test_schema.py checks the table names).
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import (
    Column, DateTime, ForeignKey, Integer, MetaData, String, Table, create_engine,
)
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.pool import StaticPool

from .config import Settings
from .metrics import Metrics

metadata = MetaData()

products = Table(
    "products", metadata,
    Column("id", Integer, primary_key=True),
    Column("sku", String(32), nullable=False, unique=True),
    Column("name", String(200), nullable=False),
    Column("price_cents", Integer, nullable=False),
)

coupons = Table(
    "coupons", metadata,
    Column("code", String(40), primary_key=True),
    Column("percent_off", Integer, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

carts = Table(
    "carts", metadata,
    Column("id", String(36), primary_key=True),
    Column("customer_id", String(64), nullable=False),
    Column("total_cents", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

cart_items = Table(
    "cart_items", metadata,
    Column("cart_id", String(36), ForeignKey("carts.id"), primary_key=True),
    Column("product_id", Integer, ForeignKey("products.id"), primary_key=True),
    Column("qty", Integer, nullable=False),
    Column("unit_price_cents", Integer, nullable=False),
)

orders = Table(
    "orders", metadata,
    Column("id", String(36), primary_key=True),
    Column("cart_id", String(36), ForeignKey("carts.id"), nullable=False),
    Column("customer_id", String(64), nullable=False),
    Column("idempotency_key", String(64), unique=True),
    Column("coupon_code", String(40)),
    Column("total_cents", Integer, nullable=False),
    Column("status", String(20), nullable=False),  # pending | paid | payment_failed | confirmed
    Column("payment_id", String(64)),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("paid_at", DateTime(timezone=True)),
    Column("confirmed_at", DateTime(timezone=True)),
)


def make_engine(settings: Settings) -> Engine:
    if settings.database_url.startswith("sqlite"):
        # Tests only: one shared in-memory database.
        return create_engine(
            settings.database_url, poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
    return create_engine(
        settings.database_url,
        pool_size=settings.pool_size,
        max_overflow=0,
        pool_timeout=settings.pool_timeout_s,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args={"application_name": "shop-api"},
    )


class Database:
    def __init__(self, engine: Engine, metrics: Metrics, pool_size: int) -> None:
        self.engine = engine
        self.metrics = metrics
        metrics.db_pool_size.set(pool_size)
        pool = engine.pool
        if hasattr(pool, "checkedout"):
            metrics.db_pool_in_use.set_function(pool.checkedout)

    @contextmanager
    def connect(self) -> Iterator[Connection]:
        """A pooled connection inside a transaction. Waiting time is measured."""
        start = time.perf_counter()
        conn = self.engine.connect()
        self.metrics.db_pool_wait.observe(time.perf_counter() - start)
        try:
            with conn.begin():
                yield conn
        finally:
            conn.close()
