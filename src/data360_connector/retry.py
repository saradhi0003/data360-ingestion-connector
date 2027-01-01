"""Retry policy with exponential backoff for transient Ingestion API failures."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from typing import TypeVar

RETRYABLE_STATUS = {429, 500, 502, 503, 504}

T = TypeVar("T")


def backoff_seconds(
    attempt: int,
    base: float = 0.25,
    cap: float = 8.0,
    jitter: float = 0.1,
    rng: random.Random | None = None,
) -> float:
    """Exponential backoff for attempt index 0, 1, 2, ... with optional jitter."""
    delay = min(cap, base * (2**attempt))
    if jitter <= 0:
        return delay
    source = rng or random.Random()
    return delay + source.uniform(0, jitter)


def is_retryable_status(status_code: int) -> bool:
    return status_code in RETRYABLE_STATUS


def parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        return max(0.0, float(header_value))
    except ValueError:
        return None


class RetryExhausted(Exception):
    def __init__(self, message: str, attempts: int, last_status: int | None = None):
        super().__init__(message)
        self.attempts = attempts
        self.last_status = last_status


def call_with_retry(
    operation: Callable[[], T],
    *,
    max_retries: int,
    backoff_base: float,
    backoff_cap: float,
    sleeper: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
    retry_on: Callable[[BaseException], bool] | None = None,
) -> tuple[T, int]:
    """Run operation, retrying transient failures. Returns (result, retries_used)."""
    retries_used = 0
    last_error: BaseException | None = None
    for attempt in range(max_retries + 1):
        try:
            return operation(), retries_used
        except Exception as exc:  # noqa: BLE001 - classified by retry_on
            last_error = exc
            should_retry = retry_on(exc) if retry_on else True
            if not should_retry or attempt >= max_retries:
                raise
            retries_used += 1
            sleeper(backoff_seconds(attempt, backoff_base, backoff_cap, rng=rng))
    raise RetryExhausted(str(last_error), retries_used)
