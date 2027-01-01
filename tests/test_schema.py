from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from data360_connector.generator import generate_adsales_event, generate_subscription_event
from data360_connector.schema import SchemaRegistry

import random

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def _registry() -> SchemaRegistry:
    return SchemaRegistry(SCHEMA_DIR)


def test_valid_subscription_event_passes():
    rng = random.Random(7)
    record = generate_subscription_event(rng, datetime(2026, 11, 2, tzinfo=timezone.utc))
    assert _registry().validate("SubscriptionEvent", record) == []


def test_valid_adsales_event_passes():
    rng = random.Random(11)
    record = generate_adsales_event(rng, datetime(2026, 11, 2, tzinfo=timezone.utc))
    assert _registry().validate("AdSalesEvent", record) == []


def test_schema_rejects_missing_required_field():
    rng = random.Random(7)
    record = generate_subscription_event(rng, datetime(2026, 11, 2, tzinfo=timezone.utc))
    record.pop("plan")
    reasons = _registry().validate("SubscriptionEvent", record)
    assert reasons
    assert any("plan" in reason for reason in reasons)


def test_schema_rejects_unknown_event_type():
    rng = random.Random(7)
    record = generate_subscription_event(rng, datetime(2026, 11, 2, tzinfo=timezone.utc))
    record["event_type"] = "refunded"
    reasons = _registry().validate("SubscriptionEvent", record)
    assert any("event_type" in reason for reason in reasons)


def test_schema_rejects_negative_spend():
    rng = random.Random(11)
    record = generate_adsales_event(rng, datetime(2026, 11, 2, tzinfo=timezone.utc))
    record["spend_usd"] = -3
    reasons = _registry().validate("AdSalesEvent", record)
    assert any("spend_usd" in reason for reason in reasons)


def test_partition_separates_invalid_records():
    rng = random.Random(3)
    good = generate_subscription_event(rng, datetime(2026, 11, 2, tzinfo=timezone.utc))
    bad = dict(good)
    bad["amount_usd"] = -1
    accepted, rejected = _registry().partition("SubscriptionEvent", [good, bad])
    assert len(accepted) == 1
    assert len(rejected) == 1
    assert rejected[0].reasons
