from __future__ import annotations

from pathlib import Path

import httpx

from data360_connector.client import Data360Client
from data360_connector.config import Settings
from data360_connector.pipeline import run_pipeline

ROOT = Path(__file__).resolve().parents[1]


def _settings(tmp_path: Path, url: str, mode: str = "both") -> Settings:
    return Settings(
        instance_url=url,
        access_token="local-mock-token",
        mode=mode,
        event_count=20,
        seed=360,
        dead_letter_path=tmp_path / "dead-letter.jsonl",
        report_path=tmp_path / "run-report.json",
        max_retries=4,
        backoff_base_seconds=0.0,
        backoff_cap_seconds=0.0,
        schema_dir=ROOT / "schemas",
    )


def test_pipeline_rejects_invalid_records_to_dead_letter(mock_server, tmp_path):
    settings = _settings(tmp_path, mock_server["url"])
    client = Data360Client(
        settings.instance_url,
        settings.access_token,
        sleeper=lambda _: None,
        max_retries=settings.max_retries,
        backoff_base=0.0,
    )
    try:
        report = run_pipeline(settings, client=client)
    finally:
        client.close()

    assert report["generated"] == 20
    assert report["schema_rejected"] >= 2
    assert report["accepted"] > 0
    assert report["dead_lettered"] == report["schema_rejected"]
    rows = (tmp_path / "dead-letter.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(rows) == report["schema_rejected"]
    assert all("schema_rejected" in row for row in rows)
    stats = httpx.get(f"{mock_server['url']}/_mock/stats", timeout=5).json()
    assert stats["unique_total"] == report["accepted"]


def test_pipeline_retries_against_flaky_mock(flaky_mock_server, tmp_path):
    settings = _settings(tmp_path, flaky_mock_server["url"], mode="streaming")
    client = Data360Client(
        settings.instance_url,
        settings.access_token,
        sleeper=lambda _: None,
        max_retries=5,
        backoff_base=0.0,
        backoff_cap=0.0,
    )
    try:
        report = run_pipeline(settings, client=client)
    finally:
        client.close()

    assert report["retried_requests"] >= 2
    assert report["accepted"] > 0
    assert report["streaming_accepted"] == report["accepted"]
