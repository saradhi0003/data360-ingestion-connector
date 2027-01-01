"""Environment-only configuration. No secrets are stored in source."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field, field_validator


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


class Settings(BaseModel):
    instance_url: str
    access_token: str = ""
    connector_name: str = "harbor_pine_ingest"
    subscription_object: str = "SubscriptionEvent"
    adsales_object: str = "AdSalesEvent"
    mode: str = "both"
    event_count: int = Field(default=36, ge=4, le=5000)
    seed: int = 360
    dead_letter_path: Path = Path("out/dead-letter.jsonl")
    report_path: Path = Path("out/run-report.json")
    max_retries: int = Field(default=5, ge=0, le=12)
    backoff_base_seconds: float = Field(default=0.25, ge=0)
    backoff_cap_seconds: float = Field(default=8.0, ge=0)
    timeout_seconds: float = Field(default=15.0, gt=0)
    schema_dir: Path
    sf_access_token: str | None = None

    @field_validator("mode")
    @classmethod
    def _mode_ok(cls, value: str) -> str:
        normalized = value.lower()
        if normalized not in {"streaming", "bulk", "both"}:
            raise ValueError("DATA360_MODE must be streaming, bulk, or both")
        return normalized

    @field_validator("instance_url")
    @classmethod
    def _strip_url(cls, value: str) -> str:
        return value.rstrip("/")

    @classmethod
    def from_env(cls, schema_dir: Path | None = None) -> "Settings":
        instance_url = _env("DATA360_INSTANCE_URL")
        access_token = _env("DATA360_ACCESS_TOKEN") or ""
        sf_access_token = _env("DATA360_SF_ACCESS_TOKEN")
        if not instance_url:
            raise ValueError("DATA360_INSTANCE_URL is required")
        if not access_token and not sf_access_token:
            raise ValueError(
                "Set DATA360_ACCESS_TOKEN or DATA360_SF_ACCESS_TOKEN in the environment"
            )
        root = Path(__file__).resolve().parents[2]
        resolved_schema = schema_dir or Path(
            _env("DATA360_SCHEMA_DIR", str(root / "schemas")) or (root / "schemas")
        )
        return cls(
            instance_url=instance_url,
            access_token=access_token,
            connector_name=_env("DATA360_CONNECTOR_NAME", "harbor_pine_ingest")
            or "harbor_pine_ingest",
            subscription_object=_env("DATA360_SUBSCRIPTION_OBJECT", "SubscriptionEvent")
            or "SubscriptionEvent",
            adsales_object=_env("DATA360_ADSALES_OBJECT", "AdSalesEvent") or "AdSalesEvent",
            mode=_env("DATA360_MODE", "both") or "both",
            event_count=int(_env("DATA360_EVENT_COUNT", "36") or 36),
            seed=int(_env("DATA360_SEED", "360") or 360),
            dead_letter_path=Path(
                _env("DATA360_DEAD_LETTER_PATH", "out/dead-letter.jsonl")
                or "out/dead-letter.jsonl"
            ),
            report_path=Path(
                _env("DATA360_REPORT_PATH", "out/run-report.json") or "out/run-report.json"
            ),
            max_retries=int(_env("DATA360_MAX_RETRIES", "5") or 5),
            backoff_base_seconds=float(_env("DATA360_BACKOFF_BASE_SECONDS", "0.25") or 0.25),
            backoff_cap_seconds=float(_env("DATA360_BACKOFF_CAP_SECONDS", "8.0") or 8.0),
            timeout_seconds=float(_env("DATA360_TIMEOUT_SECONDS", "15") or 15),
            schema_dir=resolved_schema,
            sf_access_token=sf_access_token,
        )
