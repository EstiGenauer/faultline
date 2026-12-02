"""Runtime settings, read once from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    version: str
    database_url: str
    pool_size: int
    pool_timeout_s: float
    payment_url: str
    payment_timeout_s: float
    amqp_url: str  # empty = order.confirm publishing disabled (worker arrives in P1b)


def load() -> Settings:
    return Settings(
        version=os.getenv("APP_VERSION", "dev"),
        database_url=os.getenv("DATABASE_URL", "sqlite+pysqlite:///:memory:"),
        pool_size=int(os.getenv("DB_POOL_SIZE", "8")),
        pool_timeout_s=float(os.getenv("DB_POOL_TIMEOUT_SECONDS", "5")),
        # Real-world default that only works on a developer laptop. Kubernetes sets it.
        payment_url=os.getenv("PAYMENT_URL", "http://localhost:8081"),
        payment_timeout_s=float(os.getenv("PAYMENT_TIMEOUT_SECONDS", "3")),
        amqp_url=os.getenv("AMQP_URL", ""),
    )
