"""Publishing order.confirm messages for the worker.

P1a: the queue does not exist yet, so the default publisher only logs.
P1b replaces it with a RabbitMQ publisher when AMQP_URL is set.
"""
from __future__ import annotations

import logging
from typing import Protocol

log = logging.getLogger("shop.events")


class Publisher(Protocol):
    def order_paid(self, order_id: str) -> None: ...


class LogOnlyPublisher:
    def order_paid(self, order_id: str) -> None:
        log.info("order.confirm not published: no queue configured (AMQP_URL empty)",
                 extra={"order_id": order_id})
