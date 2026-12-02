"""Client for the payment provider (payments-sim in the cluster).

Retries once on a transport error or a 5xx, like many real payment integrations
(03 §5: the ~0.2 % baseline provider errors are mostly absorbed by this retry).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from .metrics import Metrics

log = logging.getLogger("shop.payments")


class PaymentError(Exception):
    pass


@dataclass
class Charge:
    payment_id: str


class PaymentsClient:
    def __init__(self, base_url: str, timeout_s: float, metrics: Metrics,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.url = base_url.rstrip("/") + "/charge"
        self.metrics = metrics
        self.http = httpx.Client(timeout=timeout_s, transport=transport)

    def charge(self, order_id: str, amount_cents: int, request_id: str) -> Charge:
        last_error = "unknown"
        for attempt in (1, 2):
            start = time.perf_counter()
            try:
                resp = self.http.post(
                    self.url,
                    json={"order_id": order_id, "amount_cents": amount_cents},
                    headers={"X-Request-ID": request_id, "Idempotency-Key": order_id},
                )
            except httpx.ConnectError:
                last_error = "connection refused"
            except httpx.TimeoutException:
                last_error = "timeout"
            except httpx.HTTPError as exc:
                last_error = type(exc).__name__
            else:
                if resp.status_code < 500:
                    self._observe(start, "ok" if resp.is_success else "rejected")
                    if not resp.is_success:
                        raise PaymentError(f"payment rejected: HTTP {resp.status_code}")
                    return Charge(payment_id=resp.json()["payment_id"])
                last_error = f"HTTP {resp.status_code}"
            self._observe(start, "error")
            log.warning(
                f"payment client error: {last_error} ({self.url})",
                extra={"order_id": order_id, "attempt": attempt},
            )
        raise PaymentError(f"payment client error: {last_error} ({self.url})")

    def _observe(self, start: float, outcome: str) -> None:
        self.metrics.payment_duration.observe(time.perf_counter() - start)
        self.metrics.payment_requests.labels(outcome=outcome).inc()
