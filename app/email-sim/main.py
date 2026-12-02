"""email-sim: a SIMULATED email provider (Plane A, 02 §2.1).

POST /send accepts the message and "delivers" it by logging one line.
No real email is ever sent.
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
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, generate_latest
from pydantic import BaseModel, Field

LATENCY_MEDIAN_MS = float(os.getenv("EMAIL_LATENCY_MEDIAN_MS", "25"))
VERSION = os.getenv("APP_VERSION", "dev")

registry = CollectorRegistry()
sent = Counter("emails_sent", "SIMULATED emails accepted for delivery", registry=registry)

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
log = logging.getLogger("email-sim")


class EmailIn(BaseModel):
    to: str = Field(min_length=3, max_length=200)
    subject: str = Field(min_length=1, max_length=300)
    order_id: str | None = Field(default=None, max_length=64)


app = FastAPI(title="email-sim (SIMULATED)", docs_url=None, redoc_url=None, openapi_url=None)


@app.post("/send", status_code=202)
def send(body: EmailIn):
    time.sleep(min(random.lognormvariate(0, 0.4) * LATENCY_MEDIAN_MS, 500) / 1000)
    sent.inc()
    email_id = "sim_mail_" + uuid.uuid4().hex[:16]
    log.info(json.dumps({"msg": "email accepted (SIMULATED, not sent)", "email_id": email_id,
                         "order_id": body.order_id}))
    return {"email_id": email_id, "simulated": True}


@app.get("/livez")
@app.get("/readyz")
def health():
    return {"status": "ok", "version": VERSION}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
