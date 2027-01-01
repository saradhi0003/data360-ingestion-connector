"""End-to-end generate, validate, ingest, retry, and dead-letter pipeline."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from data360_connector.client import Data360Client, IngestionError
from data360_connector.config import Settings
from data360_connector.dead_letter import DeadLetterFile
from data360_connector.generator import generate_batch
from data360_connector.retry import RetryExhausted
from data360_connector.schema import SchemaRegistry


def _split_for_modes(
    records: list[dict[str, Any]], mode: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if mode == "streaming":
        return records, []
    if mode == "bulk":
        return [], records
    midpoint = max(1, len(records) // 2) if records else 0
    return records[:midpoint], records[midpoint:]


def run_pipeline(settings: Settings, client: Data360Client | None = None) -> dict[str, Any]:
    registry = SchemaRegistry(settings.schema_dir)
    dead_letter = DeadLetterFile(settings.dead_letter_path)
    generated = generate_batch(count=settings.event_count, seed=settings.seed)

    owns_client = client is None
    if client is None:
        token = settings.access_token
        client = Data360Client(
            settings.instance_url,
            token,
            timeout=settings.timeout_seconds,
            max_retries=settings.max_retries,
            backoff_base=settings.backoff_base_seconds,
            backoff_cap=settings.backoff_cap_seconds,
        )
        if not token and settings.sf_access_token:
            client.exchange_token(settings.sf_access_token)

    report: dict[str, Any] = {
        "company": "Harbor & Pine Media",
        "connector": settings.connector_name,
        "mode": settings.mode,
        "seed": settings.seed,
        "started_at": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "generated": 0,
        "schema_rejected": 0,
        "accepted": 0,
        "retried_requests": 0,
        "dead_lettered": 0,
        "streaming_accepted": 0,
        "bulk_accepted": 0,
        "objects": {},
        "rejections": [],
        "retries": [],
        "jobs": [],
        "idempotency_probe": {},
    }

    try:
        for object_name, records in generated.items():
            report["generated"] += len(records)
            valid, invalid = registry.partition(object_name, records)
            report["schema_rejected"] += len(invalid)
            for issue in invalid:
                dead_letter.write(
                    reason="schema_rejected",
                    object_name=object_name,
                    record=issue.record,
                    details=issue.reasons,
                )
                report["rejections"].append(
                    {
                        "object_name": object_name,
                        "record_id": issue.record_id,
                        "reasons": issue.reasons,
                    }
                )

            streaming_records, bulk_records = _split_for_modes(valid, settings.mode)
            object_stats = {
                "generated": len(records),
                "schema_valid": len(valid),
                "schema_rejected": len(invalid),
                "streaming_accepted": 0,
                "bulk_accepted": 0,
            }

            if streaming_records:
                try:
                    client.validate_streaming(
                        settings.connector_name, object_name, streaming_records
                    )
                    client.stream_records(
                        settings.connector_name, object_name, streaming_records
                    )
                    object_stats["streaming_accepted"] = len(streaming_records)
                    report["streaming_accepted"] += len(streaming_records)
                    report["accepted"] += len(streaming_records)
                except (IngestionError, RetryExhausted) as exc:
                    status = getattr(exc, "status_code", None) or getattr(
                        exc, "last_status", None
                    )
                    attempts = getattr(exc, "attempts", settings.max_retries + 1)
                    for record in streaming_records:
                        dead_letter.write(
                            reason="ingest_failed",
                            object_name=object_name,
                            record=record,
                            details=[str(exc)],
                            status_code=status,
                            attempts=attempts,
                        )

            if bulk_records:
                try:
                    job = client.bulk_upsert(
                        settings.connector_name, object_name, bulk_records
                    )
                    report["jobs"].append(job)
                    if job.get("state") == "JobComplete":
                        object_stats["bulk_accepted"] = len(bulk_records)
                        report["bulk_accepted"] += len(bulk_records)
                        report["accepted"] += len(bulk_records)
                    else:
                        for record in bulk_records:
                            dead_letter.write(
                                reason="bulk_job_failed",
                                object_name=object_name,
                                record=record,
                                details=[f"job state {job.get('state')}"],
                            )
                except (IngestionError, RetryExhausted) as exc:
                    status = getattr(exc, "status_code", None) or getattr(
                        exc, "last_status", None
                    )
                    attempts = getattr(exc, "attempts", settings.max_retries + 1)
                    for record in bulk_records:
                        dead_letter.write(
                            reason="ingest_failed",
                            object_name=object_name,
                            record=record,
                            details=[str(exc)],
                            status_code=status,
                            attempts=attempts,
                        )

            report["objects"][object_name] = object_stats

        # Replay one accepted streaming record to show idempotent upserts.
        probe_object = "SubscriptionEvent"
        valid_subs, _ = registry.partition(
            probe_object, generated.get(probe_object, [])
        )
        if valid_subs and settings.mode in {"streaming", "both"}:
            probe = valid_subs[0]
            client.stream_records(settings.connector_name, probe_object, [probe])
            report["idempotency_probe"] = {
                "object_name": probe_object,
                "record_id": probe["record_id"],
                "replayed": True,
            }

        report["retries"] = list(client.retry_events)
        report["retried_requests"] = len(client.retry_events)
        report["dead_lettered"] = dead_letter.count
        report["finished_at"] = (
            datetime.now(timezone.utc)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        report["dead_letter_path"] = str(settings.dead_letter_path)
        settings.report_path.parent.mkdir(parents=True, exist_ok=True)
        settings.report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return report
    finally:
        if owns_client:
            client.close()
