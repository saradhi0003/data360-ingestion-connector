"""Append-only JSONL dead-letter file for rejected or exhausted records."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class DeadLetterFile:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            self.path.unlink()
        self.count = 0

    def write(
        self,
        *,
        reason: str,
        object_name: str,
        record: dict[str, Any] | None,
        details: list[str] | None = None,
        status_code: int | None = None,
        attempts: int | None = None,
    ) -> None:
        payload = {
            "dead_lettered_at": datetime.now(timezone.utc)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z"),
            "reason": reason,
            "object_name": object_name,
            "record_id": (record or {}).get("record_id"),
            "status_code": status_code,
            "attempts": attempts,
            "details": details or [],
            "record": record,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True) + "\n")
        self.count += 1

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows
