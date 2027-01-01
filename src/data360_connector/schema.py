"""JSON Schema validation for generated ingestion records."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


@dataclass(frozen=True)
class ValidationIssue:
    record_id: str | None
    object_name: str
    reasons: list[str]
    record: dict[str, Any]


class SchemaRegistry:
    def __init__(self, schema_dir: Path):
        self.schema_dir = schema_dir
        self._validators: dict[str, Draft202012Validator] = {}

    def validator_for(self, object_name: str) -> Draft202012Validator:
        if object_name not in self._validators:
            path = self._schema_path(object_name)
            schema = json.loads(path.read_text(encoding="utf-8"))
            self._validators[object_name] = Draft202012Validator(
                schema, format_checker=FormatChecker()
            )
        return self._validators[object_name]

    def _schema_path(self, object_name: str) -> Path:
        mapping = {
            "SubscriptionEvent": "subscription_event.schema.json",
            "AdSalesEvent": "ad_sales_event.schema.json",
        }
        filename = mapping.get(object_name)
        if not filename:
            raise KeyError(f"No schema registered for object {object_name}")
        path = self.schema_dir / filename
        if not path.exists():
            raise FileNotFoundError(path)
        return path

    def validate(self, object_name: str, record: dict[str, Any]) -> list[str]:
        validator = self.validator_for(object_name)
        errors = sorted(validator.iter_errors(record), key=lambda err: list(err.path))
        reasons: list[str] = []
        for error in errors:
            location = ".".join(str(part) for part in error.path) or "(root)"
            reasons.append(f"{location}: {error.message}")
        return reasons

    def partition(
        self, object_name: str, records: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[ValidationIssue]]:
        accepted: list[dict[str, Any]] = []
        rejected: list[ValidationIssue] = []
        for record in records:
            reasons = self.validate(object_name, record)
            if reasons:
                rejected.append(
                    ValidationIssue(
                        record_id=record.get("record_id")
                        if isinstance(record.get("record_id"), str)
                        else None,
                        object_name=object_name,
                        reasons=reasons,
                        record=record,
                    )
                )
            else:
                accepted.append(record)
        return accepted, rejected
