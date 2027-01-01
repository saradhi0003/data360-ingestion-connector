from __future__ import annotations

import httpx
import pytest

from data360_connector.client import Data360Client, IngestionError
from data360_connector.retry import RetryExhausted, backoff_seconds, is_retryable_status


def test_backoff_grows_exponentially_and_caps():
    assert backoff_seconds(0, base=0.5, cap=8, jitter=0) == 0.5
    assert backoff_seconds(1, base=0.5, cap=8, jitter=0) == 1.0
    assert backoff_seconds(2, base=0.5, cap=8, jitter=0) == 2.0
    assert backoff_seconds(6, base=0.5, cap=8, jitter=0) == 8.0


def test_retryable_status_codes():
    assert is_retryable_status(429)
    assert is_retryable_status(503)
    assert not is_retryable_status(400)
    assert not is_retryable_status(401)


def test_client_retries_transient_failures_then_succeeds():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] < 3:
            return httpx.Response(429, json={"error": "too_many_requests"})
        return httpx.Response(202, json={"accepted": True})

    sleeps: list[float] = []
    client = Data360Client(
        "http://example.test",
        "local-mock-token",
        max_retries=5,
        backoff_base=0.2,
        backoff_cap=2.0,
        sleeper=sleeps.append,
        transport=httpx.MockTransport(handler),
    )
    try:
        response = client.request(
            "POST",
            "/api/v1/ingest/sources/harbor_pine_ingest/SubscriptionEvent",
            json_body={"data": []},
        )
    finally:
        client.close()

    assert response.status_code == 202
    assert calls["count"] == 3
    assert len(client.retry_events) == 2
    assert sleeps[0] == 0.2
    assert sleeps[1] == 0.4


def test_client_does_not_retry_schema_rejection():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(400, json={"error": "schema_validation_failed"})

    client = Data360Client(
        "http://example.test",
        "local-mock-token",
        max_retries=4,
        sleeper=lambda _: None,
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(IngestionError) as exc:
            client.request(
                "POST",
                "/api/v1/ingest/sources/harbor_pine_ingest/SubscriptionEvent",
                json_body={"data": [{}]},
            )
    finally:
        client.close()

    assert exc.value.status_code == 400
    assert calls["count"] == 1
    assert client.retry_events == []


def test_client_exhausts_retries_on_persistent_500():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "internal"})

    client = Data360Client(
        "http://example.test",
        "local-mock-token",
        max_retries=2,
        backoff_base=0.01,
        sleeper=lambda _: None,
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(RetryExhausted) as exc:
            client.request("GET", "/api/v1/ingest/jobs/missing")
    finally:
        client.close()

    assert exc.value.last_status == 500
    assert len(client.retry_events) == 2
