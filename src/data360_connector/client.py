"""HTTP client for Data 360 Ingestion API streaming and bulk endpoints."""

from __future__ import annotations

import csv
import io
import json
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

import httpx

from data360_connector.retry import (
    RetryExhausted,
    backoff_seconds,
    is_retryable_status,
    parse_retry_after,
)

STREAMING_MAX_BYTES = 200 * 1024


class IngestionError(Exception):
    def __init__(self, message: str, status_code: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class Data360Client:
    def __init__(
        self,
        instance_url: str,
        access_token: str,
        *,
        timeout: float = 15.0,
        max_retries: int = 5,
        backoff_base: float = 0.25,
        backoff_cap: float = 8.0,
        sleeper: Callable[[float], None] = time.sleep,
        transport: httpx.BaseTransport | None = None,
    ):
        self.instance_url = instance_url.rstrip("/") + "/"
        self.access_token = access_token
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.backoff_cap = backoff_cap
        self.sleeper = sleeper
        self.retry_events: list[dict[str, Any]] = []
        self._client = httpx.Client(timeout=timeout, transport=transport)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Data360Client":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _headers(self, content_type: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": content_type,
            "Accept": "application/json",
        }

    def _url(self, path: str) -> str:
        return urljoin(self.instance_url, path.lstrip("/"))

    def exchange_token(self, salesforce_access_token: str) -> dict[str, Any]:
        response = self._client.post(
            self._url("/services/a360/token"),
            data={
                "grant_type": "urn:salesforce:grant-type:external:cdp",
                "subject_token": salesforce_access_token,
                "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code != 200:
            raise IngestionError(
                f"Token exchange failed with HTTP {response.status_code}",
                status_code=response.status_code,
            )
        payload = response.json()
        self.access_token = payload["access_token"]
        if payload.get("instance_url"):
            instance = payload["instance_url"]
            if not instance.startswith("http"):
                instance = "https://" + instance
            self.instance_url = instance.rstrip("/") + "/"
        return payload

    def request(
        self,
        method: str,
        path: str,
        *,
        content_type: str = "application/json",
        json_body: Any = None,
        content: bytes | None = None,
        expected: set[int] | None = None,
    ) -> httpx.Response:
        expected = expected or {200, 201, 202}
        last_status: int | None = None
        last_body = ""
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.request(
                    method,
                    self._url(path),
                    headers=self._headers(content_type),
                    json=json_body,
                    content=content,
                )
            except httpx.TransportError as exc:
                last_status = None
                last_body = str(exc)
                if attempt >= self.max_retries:
                    raise RetryExhausted(
                        f"{method} {path} failed after transport errors: {exc}",
                        attempts=attempt + 1,
                    ) from exc
                delay = backoff_seconds(attempt, self.backoff_base, self.backoff_cap, jitter=0)
                self.retry_events.append(
                    {
                        "method": method,
                        "path": path,
                        "attempt": attempt + 1,
                        "status_code": None,
                        "reason": "transport_error",
                        "sleep_seconds": delay,
                    }
                )
                self.sleeper(delay)
                continue

            last_status = response.status_code
            last_body = response.text
            if response.status_code in expected:
                return response
            if is_retryable_status(response.status_code) and attempt < self.max_retries:
                retry_after = parse_retry_after(response.headers.get("Retry-After"))
                delay = (
                    retry_after
                    if retry_after is not None
                    else backoff_seconds(attempt, self.backoff_base, self.backoff_cap, jitter=0)
                )
                self.retry_events.append(
                    {
                        "method": method,
                        "path": path,
                        "attempt": attempt + 1,
                        "status_code": response.status_code,
                        "reason": "retryable_status",
                        "sleep_seconds": delay,
                    }
                )
                self.sleeper(delay)
                continue
            if is_retryable_status(response.status_code):
                raise RetryExhausted(
                    f"{method} {path} exhausted retries; last status {response.status_code}: {last_body[:400]}",
                    attempts=attempt + 1,
                    last_status=response.status_code,
                )
            raise IngestionError(
                f"{method} {path} returned HTTP {response.status_code}: {last_body[:400]}",
                status_code=response.status_code,
                retryable=False,
            )
        raise RetryExhausted(
            f"{method} {path} exhausted retries; last status {last_status}: {last_body[:400]}",
            attempts=self.max_retries + 1,
            last_status=last_status,
        )

    def validate_streaming(
        self, connector: str, object_name: str, records: list[dict[str, Any]]
    ) -> httpx.Response:
        return self.request(
            "POST",
            f"/api/v1/ingest/sources/{connector}/{object_name}/actions/test",
            json_body={"data": records},
            expected={200, 202},
        )

    def stream_records(
        self, connector: str, object_name: str, records: list[dict[str, Any]]
    ) -> list[httpx.Response]:
        responses: list[httpx.Response] = []
        for chunk in chunk_records(records, STREAMING_MAX_BYTES):
            responses.append(
                self.request(
                    "POST",
                    f"/api/v1/ingest/sources/{connector}/{object_name}",
                    json_body={"data": chunk},
                    expected={200, 202},
                )
            )
        return responses

    def bulk_upsert(
        self, connector: str, object_name: str, records: list[dict[str, Any]]
    ) -> dict[str, Any]:
        created = self.request(
            "POST",
            "/api/v1/ingest/jobs",
            json_body={
                "object": object_name,
                "sourceName": connector,
                "operation": "upsert",
            },
            expected={200, 201},
        )
        job = created.json()
        job_id = job["id"]
        csv_bytes = records_to_csv(records)
        self.request(
            "PUT",
            f"/api/v1/ingest/jobs/{job_id}/batches",
            content_type="text/csv",
            content=csv_bytes,
            expected={200, 202},
        )
        closed = self.request(
            "PATCH",
            f"/api/v1/ingest/jobs/{job_id}",
            json_body={"state": "UploadComplete"},
            expected={200, 202},
        )
        info = closed.json()
        for _ in range(20):
            if info.get("state") in {"JobComplete", "Failed", "Aborted"}:
                break
            polled = self.request(
                "GET",
                f"/api/v1/ingest/jobs/{job_id}",
                expected={200},
            )
            info = polled.json()
            if info.get("state") in {"JobComplete", "Failed", "Aborted"}:
                break
            self.sleeper(0.05)
        return info


def records_to_csv(records: list[dict[str, Any]]) -> bytes:
    if not records:
        return b""
    fieldnames = list(records[0].keys())
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for record in records:
        writer.writerow(record)
    return buffer.getvalue().encode("utf-8")


def chunk_records(records: list[dict[str, Any]], max_bytes: int) -> list[list[dict[str, Any]]]:
    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for record in records:
        candidate = current + [record]
        size = len(json.dumps({"data": candidate}, separators=(",", ":")).encode("utf-8"))
        if current and size > max_bytes:
            chunks.append(current)
            current = [record]
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks
