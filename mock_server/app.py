"""In-memory Data 360 Ingestion API mock used by the demo and tests."""

from __future__ import annotations

import csv
import io
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_FILES = {
    "SubscriptionEvent": "subscription_event.schema.json",
    "AdSalesEvent": "ad_sales_event.schema.json",
}


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class MockState:
    def __init__(self, schema_dir: Path, token: str, fail_first: int):
        self.schema_dir = schema_dir
        self.token = token
        self.fail_first = fail_first
        self.ingest_attempts = 0
        self.lock = threading.Lock()
        self.records: dict[str, dict[str, dict[str, Any]]] = {
            "SubscriptionEvent": {},
            "AdSalesEvent": {},
        }
        self.upserts = 0
        self.jobs: dict[str, dict[str, Any]] = {}
        self.validators = self._load_validators()

    def _load_validators(self) -> dict[str, Draft202012Validator]:
        validators = {}
        for object_name, filename in SCHEMA_FILES.items():
            schema = json.loads((self.schema_dir / filename).read_text(encoding="utf-8"))
            validators[object_name] = Draft202012Validator(
                schema, format_checker=FormatChecker()
            )
        return validators

    def validate_records(self, object_name: str, records: list[dict[str, Any]]) -> list[str]:
        validator = self.validators.get(object_name)
        if validator is None:
            return [f"unknown object {object_name}"]
        reasons: list[str] = []
        for index, record in enumerate(records):
            for error in validator.iter_errors(record):
                location = ".".join(str(part) for part in error.path) or "(root)"
                reasons.append(f"data[{index}].{location}: {error.message}")
        return reasons

    def upsert(self, object_name: str, records: list[dict[str, Any]]) -> None:
        bucket = self.records.setdefault(object_name, {})
        for record in records:
            key = str(record["record_id"])
            bucket[key] = record
            self.upserts += 1

    def stats(self) -> dict[str, Any]:
        unique = {name: len(rows) for name, rows in self.records.items()}
        return {
            "unique_records": unique,
            "unique_total": sum(unique.values()),
            "upserts": self.upserts,
            "jobs": len(self.jobs),
            "ingest_attempts": self.ingest_attempts,
        }


def make_handler(state: MockState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A003
            if os.environ.get("MOCK_QUIET", "1") == "1":
                return
            super().log_message(format, *args)

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length", "0") or 0)
            return self.rfile.read(length) if length else b""

        def _send(self, status: int, payload: Any, content_type: str = "application/json") -> None:
            if isinstance(payload, (dict, list)):
                body = json.dumps(payload).encode("utf-8")
            elif isinstance(payload, bytes):
                body = payload
            else:
                body = str(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _unauthorized(self) -> bool:
            auth = self.headers.get("Authorization", "")
            if auth != f"Bearer {state.token}":
                self._send(401, {"error": "unauthorized"})
                return True
            return False

        def _maybe_fail(self) -> bool:
            with state.lock:
                state.ingest_attempts += 1
                if state.ingest_attempts <= state.fail_first:
                    self.send_response(429)
                    body = json.dumps({"error": "too_many_requests"}).encode("utf-8")
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Retry-After", "0")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return True
            return False

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/health":
                self._send(200, {"status": "ok"})
                return
            if path == "/_mock/stats":
                with state.lock:
                    self._send(200, state.stats())
                return
            if path.startswith("/api/v1/ingest/jobs/"):
                if self._unauthorized():
                    return
                job_id = path.rsplit("/", 1)[-1]
                with state.lock:
                    job = state.jobs.get(job_id)
                if not job:
                    self._send(404, {"error": "job_not_found"})
                    return
                self._send(200, job)
                return
            self._send(404, {"error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            body = self._read_body()
            if path == "/services/a360/token":
                self._send(
                    200,
                    {
                        "access_token": state.token,
                        "instance_url": self.headers.get("Host", "127.0.0.1"),
                        "token_type": "Bearer",
                        "expires_in": 7196,
                    },
                )
                return
            if path == "/services/oauth2/token":
                self._send(
                    200,
                    {
                        "access_token": "local-salesforce-token",
                        "instance_url": f"http://{self.headers.get('Host', '127.0.0.1')}/services/a360/token",
                        "token_type": "Bearer",
                    },
                )
                return
            if self._unauthorized():
                return
            if path == "/api/v1/ingest/jobs":
                payload = json.loads(body.decode("utf-8") or "{}")
                if payload.get("operation") not in {"upsert", "delete"}:
                    self._send(400, {"error": "operation must be upsert or delete"})
                    return
                if payload.get("object") not in SCHEMA_FILES:
                    self._send(400, {"error": "unknown object"})
                    return
                job_id = str(uuid.uuid4())
                job = {
                    "id": job_id,
                    "operation": payload["operation"],
                    "object": payload["object"],
                    "sourceName": payload.get("sourceName"),
                    "createdDate": _utcnow(),
                    "systemModstamp": _utcnow(),
                    "state": "Open",
                    "contentType": "CSV",
                    "apiVersion": "v1",
                    "contentUrl": f"api/v1/ingest/jobs/{job_id}/batches",
                    "retries": 0,
                    "totalProcessingTime": 0,
                    "_rows": [],
                }
                with state.lock:
                    state.jobs[job_id] = job
                public = {k: v for k, v in job.items() if not k.startswith("_")}
                self._send(201, public)
                return
            if path.startswith("/api/v1/ingest/sources/"):
                parts = path.strip("/").split("/")
                # api v1 ingest sources {connector} {object} [actions test]
                if len(parts) < 6:
                    self._send(404, {"error": "not_found"})
                    return
                object_name = parts[5]
                is_test = len(parts) >= 8 and parts[6] == "actions" and parts[7] == "test"
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._send(400, {"error": "invalid_json"})
                    return
                records = payload.get("data")
                if not isinstance(records, list):
                    self._send(400, {"error": "body must contain a data array"})
                    return
                encoded = json.dumps(payload).encode("utf-8")
                if len(encoded) > 200 * 1024:
                    self._send(400, {"error": "payload exceeds 200 KB"})
                    return
                reasons = state.validate_records(object_name, records)
                if reasons:
                    self._send(400, {"error": "schema_validation_failed", "details": reasons})
                    return
                if is_test:
                    self._send(202, {"accepted": True, "validated": len(records)})
                    return
                if self._maybe_fail():
                    return
                with state.lock:
                    state.upsert(object_name, records)
                self._send(202, {"accepted": True})
                return
            self._send(404, {"error": "not_found"})

        def do_PUT(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            body = self._read_body()
            if self._unauthorized():
                return
            if path.startswith("/api/v1/ingest/jobs/") and path.endswith("/batches"):
                job_id = path.split("/")[5]
                with state.lock:
                    job = state.jobs.get(job_id)
                    if not job:
                        self._send(404, {"error": "job_not_found"})
                        return
                    if job["state"] != "Open":
                        self._send(409, {"error": "job_not_open"})
                        return
                if self._maybe_fail():
                    return
                text = body.decode("utf-8")
                reader = csv.DictReader(io.StringIO(text))
                rows = list(reader)
                coerced = [_coerce_row(job["object"], row) for row in rows]
                reasons = state.validate_records(job["object"], coerced)
                if reasons:
                    self._send(400, {"error": "schema_validation_failed", "details": reasons})
                    return
                with state.lock:
                    job["_rows"].extend(coerced)
                    job["systemModstamp"] = _utcnow()
                self._send(202, {"accepted": True})
                return
            self._send(404, {"error": "not_found"})

        def do_PATCH(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            body = self._read_body()
            if self._unauthorized():
                return
            if path.startswith("/api/v1/ingest/jobs/"):
                job_id = path.rsplit("/", 1)[-1]
                payload = json.loads(body.decode("utf-8") or "{}")
                desired = payload.get("state")
                with state.lock:
                    job = state.jobs.get(job_id)
                    if not job:
                        self._send(404, {"error": "job_not_found"})
                        return
                    if desired == "Aborted":
                        job["state"] = "Aborted"
                        job["_rows"] = []
                    elif desired == "UploadComplete":
                        if job["state"] != "Open":
                            self._send(409, {"error": "job_not_open"})
                            return
                        state.upsert(job["object"], job["_rows"])
                        job["state"] = "JobComplete"
                        job["systemModstamp"] = _utcnow()
                    else:
                        self._send(400, {"error": "unsupported_state"})
                        return
                    public = {k: v for k, v in job.items() if not k.startswith("_")}
                self._send(200, public)
                return
            self._send(404, {"error": "not_found"})

    return Handler


def _coerce_row(object_name: str, row: dict[str, str]) -> dict[str, Any]:
    coerced: dict[str, Any] = dict(row)
    if object_name == "SubscriptionEvent" and "amount_usd" in coerced:
        coerced["amount_usd"] = float(coerced["amount_usd"])
    if object_name == "AdSalesEvent":
        if "impressions" in coerced:
            coerced["impressions"] = int(float(coerced["impressions"]))
        if "spend_usd" in coerced:
            coerced["spend_usd"] = float(coerced["spend_usd"])
    return coerced


def serve(host: str, port: int, schema_dir: Path, token: str, fail_first: int) -> ThreadingHTTPServer:
    state = MockState(schema_dir, token, fail_first)
    server = ThreadingHTTPServer((host, port), make_handler(state))
    server.mock_state = state  # type: ignore[attr-defined]
    return server
