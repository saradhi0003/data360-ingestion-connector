"""Command-line entry point for the Harbor & Pine Media ingestion connector."""

from __future__ import annotations

import argparse
import json
import sys

from data360_connector.config import Settings
from data360_connector.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate, validate, and ingest synthetic Harbor & Pine Media events."
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="run",
        choices=["run"],
        help="Run the ingestion pipeline.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    build_parser().parse_args(argv)
    try:
        settings = Settings.from_env()
    except ValueError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    report = run_pipeline(settings)
    print(json.dumps({k: report[k] for k in (
        "generated",
        "accepted",
        "schema_rejected",
        "retried_requests",
        "dead_lettered",
        "streaming_accepted",
        "bulk_accepted",
        "mode",
    )}, indent=2))
    if report["accepted"] <= 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
