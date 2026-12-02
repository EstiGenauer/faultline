"""Publishing order.confirm messages for the worker (02 §2.1).

The api publishes after the order is marked paid (no outbox in MVP). If publishing
fails, the order stays paid-but-unconfirmed: exactly what SLO-3 measures from the
database, so the failure is visible to customers' SLO and not hidden in this pod.
"""
from __future__ import annotations

import json
import logging
import threading
from typing import Protocol

log = logging.getLogger("shop.events")

# Topology. Must match app/worker/worker.py (tests check both).
EXCHANGE = "orders"
QUEUE = "order.confirm"
ROUTING_KEY = "order.confirm"
QUEUE_ARGS = {
    "x-queue-type": "quorum",
    # RabbitMQ 4 defaults quorum queues to 20 deliveries. We never drop orders.
    "x-delivery-limit": -1,
}
SCHEMA_VERSION = 1


class Publisher(Protocol):
    def order_paid(self, order: dict) -> None: ...


class LogOnlyPublisher:
    """Used when AMQP_URL is empty (unit tests, local runs without a broker)."""

    def order_paid(self, order: dict) -> None:
        log.info("order.confirm not published: no queue configured (AMQP_URL empty)",
                 extra={"order_id": order["order_id"]})


def message_for(order: dict) -> tuple[bytes, dict]:
    """Body and AMQP properties of an order.confirm message."""
    body = json.dumps({
        "order_id": order["order_id"],
        "customer_id": order["customer_id"],
        "total_cents": order["total_cents"],
    }).encode()
    props = {
        "message_id": f"order:{order['order_id']}",
        "content_type": "application/json",
        "delivery_mode": 2,  # persistent
        "headers": {"publisher": "shop-api", "schema_version": SCHEMA_VERSION},
    }
    return body, props


class RabbitPublisher:
    """One AMQP connection per process, shared by request threads under a lock,
    with publisher confirms. Reconnects once on failure."""

    def __init__(self, url: str, metrics) -> None:
        import pika  # imported here so unit tests do not need a broker library at import

        self._pika = pika
        self._params = pika.URLParameters(url)
        self._params.heartbeat = 30
        self._params.blocked_connection_timeout = 5
        self._lock = threading.Lock()
        self._conn = None
        self._ch = None
        self.metrics = metrics

    def _channel(self):
        if self._conn is None or self._conn.is_closed or self._ch is None or self._ch.is_closed:
            self._conn = self._pika.BlockingConnection(self._params)
            self._ch = self._conn.channel()
            self._ch.confirm_delivery()
            self._ch.exchange_declare(EXCHANGE, exchange_type="direct", durable=True)
            self._ch.queue_declare(QUEUE, durable=True, arguments=QUEUE_ARGS)
            self._ch.queue_bind(QUEUE, EXCHANGE, routing_key=ROUTING_KEY)
        else:
            self._conn.process_data_events(0)  # service heartbeats between publishes
        return self._ch

    def order_paid(self, order: dict) -> None:
        body, props = message_for(order)
        properties = self._pika.BasicProperties(**props)
        with self._lock:
            for attempt in (1, 2):
                try:
                    self._channel().basic_publish(EXCHANGE, ROUTING_KEY, body, properties, mandatory=True)
                    self.metrics.messages_published.labels(outcome="ok").inc()
                    return
                except Exception as exc:  # noqa: BLE001 - any broker error: reconnect once
                    self._conn = None
                    if attempt == 2:
                        self.metrics.messages_published.labels(outcome="error").inc()
                        log.error("order.confirm publish failed, order stays unconfirmed",
                                  extra={"order_id": order["order_id"], "error": repr(exc)})
