"""Deterministic record identifiers so retries and replays upsert the same row."""

from __future__ import annotations

import hashlib


def record_id(*parts: str) -> str:
    """Return a stable hex digest for the given natural-key parts."""
    material = "|".join(part.strip() for part in parts)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:32]


def subscription_record_id(
    subscriber_id: str, event_type: str, plan: str, occurred_at: str
) -> str:
    return record_id("SubscriptionEvent", subscriber_id, event_type, plan, occurred_at)


def adsales_record_id(
    insertion_order_id: str, event_type: str, placement: str, occurred_at: str
) -> str:
    return record_id("AdSalesEvent", insertion_order_id, event_type, placement, occurred_at)
