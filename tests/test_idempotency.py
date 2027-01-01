from __future__ import annotations

from datetime import datetime, timezone
import random

import httpx

from data360_connector.client import Data360Client
from data360_connector.generator import generate_subscription_event
from data360_connector.ids import record_id, subscription_record_id


def test_record_id_is_stable_for_the_same_natural_key():
    first = subscription_record_id("sub_abcd1234", "renewed", "plus", "2026-11-02T14:00:00Z")
    second = subscription_record_id("sub_abcd1234", "renewed", "plus", "2026-11-02T14:00:00Z")
    other = subscription_record_id("sub_abcd1234", "cancelled", "plus", "2026-11-02T14:00:00Z")
    assert first == second
    assert first != other
    assert record_id("a", "b") == record_id("a", "b")


def test_replayed_upsert_does_not_duplicate_records(mock_server):
    rng = random.Random(21)
    record = generate_subscription_event(rng, datetime(2026, 11, 2, tzinfo=timezone.utc))
    client = Data360Client(
        mock_server["url"],
        mock_server["token"],
        sleeper=lambda _: None,
        max_retries=2,
    )
    try:
        client.stream_records("harbor_pine_ingest", "SubscriptionEvent", [record])
        client.stream_records("harbor_pine_ingest", "SubscriptionEvent", [record])
    finally:
        client.close()

    stats = httpx.get(f"{mock_server['url']}/_mock/stats", timeout=5).json()
    assert stats["unique_records"]["SubscriptionEvent"] == 1
    assert stats["upserts"] == 2
    stored = mock_server["state"].records["SubscriptionEvent"][record["record_id"]]
    assert stored["subscriber_id"] == record["subscriber_id"]


def test_bulk_replay_is_idempotent(mock_server):
    rng = random.Random(22)
    record = generate_subscription_event(rng, datetime(2026, 11, 3, tzinfo=timezone.utc))
    client = Data360Client(
        mock_server["url"],
        mock_server["token"],
        sleeper=lambda _: None,
        max_retries=2,
    )
    try:
        first = client.bulk_upsert("harbor_pine_ingest", "SubscriptionEvent", [record])
        second = client.bulk_upsert("harbor_pine_ingest", "SubscriptionEvent", [record])
    finally:
        client.close()

    assert first["state"] == "JobComplete"
    assert second["state"] == "JobComplete"
    stats = httpx.get(f"{mock_server['url']}/_mock/stats", timeout=5).json()
    assert stats["unique_records"]["SubscriptionEvent"] == 1
    assert stats["upserts"] == 2
