"""payments-sim: a SIMULATED third-party payment provider (Plane A, 02 §2.1).

POST /charge -> {"payment_id": ...}. Baseline behaviour is realistic noise:
~60 ms typical latency with a long tail, and ~0.2 % 5xx errors (03 §5).
Nothing here is a fault; scenarios never change this service in MVP.
"""
from __future__ import annotations

import json
import logging
import os
import random
import sys
import time
import uuid

from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

ERROR_RATE = float(os.getenv("PAYMENTS_ERROR_RATE", "0.002"))
LATENCY_MEDIAN_MS = float(os.getenv("PAYMENTS_LATENCY_MEDIAN_MS", "60"))
LATENCY_SIGMA = float(os.getenv("PAYMENTS_LATENCY_SIGMA", "0.5"))  # lognormal spread
LATENCY_CAP_MS = float(os.getenv("PAYMENTS_LATENCY_CAP_MS", "1500"))
VERSION = os.getenv("APP_VERSION", "dev")

registry = CollectorRegistry()
charges = Counter("payments_sim_charges", "SIMULATED charges", ["outcome"], registry=registry)
duration = Histogram("payments_sim_charge_duration_seconds", "SIMULATED charge latency",
                     buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 0.8, 1.2, 2.5), registry=registry)

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
log = logging.getLogger("payments-sim")


class ChargeIn(BaseModel):
    order_id: str = Field(min_length=1, max_length=64)
    amount_cents: int = Field(ge=0)


app = FastAPI(title="payments-sim (SIMULATED)", docs_url=None, redoc_url=None, openapi_url=None)


@app.post("/charge")
def charge(body: ChargeIn):
    start = time.perf_counter()
    delay_ms = min(random.lognormvariate(0, LATENCY_SIGMA) * LATENCY_MEDIAN_MS, LATENCY_CAP_MS)
    time.sleep(delay_ms / 1000)
    if random.random() < ERROR_RATE:
        charges.labels("error").inc()
        duration.observe(time.perf_counter() - start)
        log.info(json.dumps({"msg": "charge failed (simulated provider error)", "order_id": body.order_id}))
        return JSONResponse(status_code=503, content={"error": "ProviderUnavailable"})
    charges.labels("ok").inc()
    duration.observe(time.perf_counter() - start)
    return {"payment_id": "sim_pay_" + uuid.uuid4().hex[:20], "simulated": True}


@app.get("/livez")
@app.get("/readyz")
def health():
    return {"status": "ok", "version": VERSION}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
