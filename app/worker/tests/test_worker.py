"""Worker logic tests: no broker, no database, no network."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "api" / "src"))

import worker  # noqa: E402
from faultline_api import events  # noqa: E402


class FakeConfirmer:
    def __init__(self, status="unconfirmed"):
        self.status = status
        self.emails, self.confirmed = [], []

    def order_status(self, order_id):
        return self.status

    def send_email(self, msg):
        self.emails.append(msg.order_id)

    def mark_confirmed(self, order_id):
        self.confirmed.append(order_id)


class FakeChannel:
    def __init__(self):
        self.acked, self.nacked = [], []

    def basic_ack(self, tag):
        self.acked.append(tag)

    def basic_nack(self, tag, requeue):
        self.nacked.append((tag, requeue))


def deliver(body: bytes, confirmer, message_id="order:o1"):
    ch = FakeChannel()
    method = SimpleNamespace(delivery_tag=7, redelivered=False)
    props = SimpleNamespace(message_id=message_id, headers={"publisher": "shop-api"})
    worker.on_message(ch, method, props, body, confirmer)
    return ch


GOOD = json.dumps({"order_id": "o1", "customer_id": "c1", "total_cents": 1000}).encode()


def test_good_message_sends_email_confirms_and_acks():
    c = FakeConfirmer()
    ch = deliver(GOOD, c)
    assert c.emails == ["o1"] and c.confirmed == ["o1"]
    assert ch.acked == [7] and ch.nacked == []


def test_duplicate_delivery_is_acked_without_second_email():
    c = FakeConfirmer(status="confirmed")
    ch = deliver(GOOD, c)
    assert c.emails == [] and ch.acked == [7]


def test_malformed_message_is_requeued(caplog):
    c = FakeConfirmer()
    body = json.dumps({"customer_id": "c1", "total_cents": 1000}).encode()  # order_id missing
    with caplog.at_level("ERROR"):
        ch = deliver(body, c, message_id="drill-1:poison:1")
    assert ch.nacked == [(7, True)] and ch.acked == []
    assert "ValidationError: field 'order_id' required" in caplog.text


def test_unknown_order_is_requeued():
    ch = deliver(GOOD, FakeConfirmer(status=None))
    assert ch.nacked == [(7, True)]


def test_api_and_worker_agree_on_topology():
    assert (worker.EXCHANGE, worker.QUEUE, worker.ROUTING_KEY) == (events.EXCHANGE, events.QUEUE, events.ROUTING_KEY)
    assert worker.QUEUE_ARGS == events.QUEUE_ARGS


def test_api_message_is_accepted_by_worker():
    body, props = events.message_for({"order_id": "o9", "customer_id": "c9", "total_cents": 500})
    assert worker.parse(body).order_id == "o9"
    assert props["message_id"] == "order:o9"
    assert props["headers"] == {"publisher": "shop-api", "schema_version": 1}


@pytest.mark.parametrize("body,expected", [
    (b"not json", "ValidationError: body is not valid JSON"),
    (json.dumps({"order_id": "o", "customer_id": "c", "total_cents": "lots"}).encode(),
     "ValidationError: field 'total_cents'"),
])
def test_error_descriptions(body, expected):
    with pytest.raises(Exception) as exc:
        worker.parse(body)
    assert worker.describe(exc.value).startswith(expected)
