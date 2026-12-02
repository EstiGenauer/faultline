"""Prometheus metrics. App metrics are for diagnosis and warnings only; page SLIs come
from the edge (Traefik) and the database, never from these pods (02 §2.1, D-033)."""
from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

LATENCY_BUCKETS = (0.025, 0.05, 0.1, 0.25, 0.5, 0.8, 1.2, 2.5, 5, 10)


class Metrics:
    def __init__(self, registry: CollectorRegistry) -> None:
        self.registry = registry
        self.app_version = Gauge(
            "app_version_info", "Running app version (always 1)", ["app", "version"], registry=registry
        )
        self.http_requests = Counter(
            "http_requests_total", "HTTP requests handled", ["method", "route", "code"], registry=registry
        )
        self.http_duration = Histogram(
            "http_request_duration_seconds", "HTTP request duration", ["method", "route"],
            buckets=LATENCY_BUCKETS, registry=registry,
        )
        self.db_pool_size = Gauge("db_pool_size", "Configured DB connection pool size", registry=registry)
        self.db_pool_in_use = Gauge("db_pool_in_use", "DB connections checked out right now", registry=registry)
        self.db_pool_wait = Histogram(
            "db_pool_wait_seconds", "Time spent waiting for a DB connection from the pool",
            buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1, 2.5, 5), registry=registry,
        )
        self.payment_requests = Counter(
            "payment_requests_total", "Calls to the payment provider", ["outcome"], registry=registry
        )
        self.payment_duration = Histogram(
            "payment_request_duration_seconds", "Payment provider call duration",
            buckets=LATENCY_BUCKETS, registry=registry,
        )
        # Impact Board inputs (03 §1.3). SIMULATED: these are fictional customers.
        self.failed_checkouts = Counter(
            "sim_failed_checkouts", "SIMULATED checkouts that failed", ["reason"], registry=registry
        )
        self.failed_checkout_value = Counter(
            "sim_failed_checkout_value_cents", "SIMULATED cart value of failed checkouts (sim-cents)",
            registry=registry,
        )
        self.orders_paid = Counter("orders_paid", "Orders paid through this pod", registry=registry)
        self.messages_published = Counter(
            "order_confirm_published", "order.confirm messages published", ["outcome"], registry=registry
        )
