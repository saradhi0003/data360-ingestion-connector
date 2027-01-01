"""Synthetic subscription and ad-sales events for Harbor & Pine Media."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from data360_connector.ids import adsales_record_id, subscription_record_id

SUBSCRIBER_PLANS = ("starter", "plus", "studio")
SUB_EVENTS = ("started", "renewed", "upgraded", "cancelled", "payment_failed")
REGIONS = ("NA", "EMEA", "APAC", "LATAM")
CHANNELS = ("web", "ios", "android", "partner")
PLAN_PRICE = {"starter": 6.99, "plus": 12.99, "studio": 24.99}

AD_EVENTS = ("booked", "delivered", "billed", "credited")
PLACEMENTS = ("homepage", "newsletter", "podcast", "app_feed")
ADVERTISERS = (
    "Northwind Pantry",
    "Cedar & Co. Outfitters",
    "Lumen & Oak Books",
    "Riverbend Cycles",
    "Pebble Street Coffee",
)
CAMPAIGNS = (
    "Spring Pantry Launch",
    "Trail Season Kickoff",
    "Weekend Reader Drive",
    "City Commute Audio",
    "Morning Ritual Flight",
)


def _iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _token(rng: random.Random, prefix: str) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    return prefix + "".join(rng.choice(alphabet) for _ in range(8))


def generate_subscription_event(rng: random.Random, occurred_at: datetime) -> dict[str, Any]:
    subscriber_id = _token(rng, "sub_")
    event_type = rng.choice(SUB_EVENTS)
    plan = rng.choice(SUBSCRIBER_PLANS)
    stamp = _iso(occurred_at)
    amount = 0.0 if event_type == "cancelled" else PLAN_PRICE[plan]
    return {
        "record_id": subscription_record_id(subscriber_id, event_type, plan, stamp),
        "subscriber_id": subscriber_id,
        "event_type": event_type,
        "plan": plan,
        "amount_usd": amount,
        "currency": "USD",
        "occurred_at": stamp,
        "region": rng.choice(REGIONS),
        "channel": rng.choice(CHANNELS),
    }


def generate_adsales_event(rng: random.Random, occurred_at: datetime) -> dict[str, Any]:
    insertion_order_id = _token(rng, "io_")
    event_type = rng.choice(AD_EVENTS)
    placement = rng.choice(PLACEMENTS)
    stamp = _iso(occurred_at)
    impressions = rng.randint(1_000, 250_000)
    spend = round(impressions * rng.uniform(0.004, 0.018), 2)
    if event_type == "credited":
        spend = round(spend * 0.15, 2)
    return {
        "record_id": adsales_record_id(insertion_order_id, event_type, placement, stamp),
        "insertion_order_id": insertion_order_id,
        "campaign_name": rng.choice(CAMPAIGNS),
        "advertiser_name": rng.choice(ADVERTISERS),
        "event_type": event_type,
        "impressions": impressions,
        "spend_usd": spend,
        "occurred_at": stamp,
        "placement": placement,
    }


def _invalid_subscription(
    rng: random.Random, occurred_at: datetime, kind: str | None = None
) -> dict[str, Any]:
    event = generate_subscription_event(rng, occurred_at)
    kind = kind or rng.choice(("missing_plan", "bad_enum", "negative_amount", "bad_id"))
    if kind == "missing_plan":
        event.pop("plan")
    elif kind == "bad_enum":
        event["event_type"] = "refunded"
    elif kind == "negative_amount":
        event["amount_usd"] = -4.5
    else:
        event["subscriber_id"] = "not-a-subscriber"
    return event


def _invalid_adsales(
    rng: random.Random, occurred_at: datetime, kind: str | None = None
) -> dict[str, Any]:
    event = generate_adsales_event(rng, occurred_at)
    kind = kind or rng.choice(("missing_campaign", "bad_enum", "negative_spend", "bad_impressions"))
    if kind == "missing_campaign":
        event.pop("campaign_name")
    elif kind == "bad_enum":
        event["event_type"] = "paused"
    elif kind == "negative_spend":
        event["spend_usd"] = -12.0
    else:
        event["impressions"] = -50
    return event


def generate_batch(
    *,
    count: int,
    seed: int,
    invalid_ratio: float = 0.12,
    start: datetime | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Generate a mixed batch. Invalid records are included so schema checks fire."""
    rng = random.Random(seed)
    origin = start or datetime(2026, 11, 2, 14, 0, tzinfo=timezone.utc)
    subscriptions: list[dict[str, Any]] = []
    adsales: list[dict[str, Any]] = []
    invalid_target = max(2, int(round(count * invalid_ratio)))
    invalid_made = 0
    invalid_slots = set(range(count - invalid_target, count))
    for index in range(count):
        occurred = origin + timedelta(minutes=index * 7)
        make_invalid = invalid_made < invalid_target and index in invalid_slots
        if index % 2 == 0:
            if make_invalid:
                kind = ("missing_plan", "bad_enum", "negative_amount", "bad_id")[invalid_made % 4]
                subscriptions.append(_invalid_subscription(rng, occurred, kind=kind))
                invalid_made += 1
            else:
                subscriptions.append(generate_subscription_event(rng, occurred))
        else:
            if make_invalid:
                kind = ("missing_campaign", "bad_enum", "negative_spend", "bad_impressions")[
                    invalid_made % 4
                ]
                adsales.append(_invalid_adsales(rng, occurred, kind=kind))
                invalid_made += 1
            else:
                adsales.append(generate_adsales_event(rng, occurred))
    return {"SubscriptionEvent": subscriptions, "AdSalesEvent": adsales}
