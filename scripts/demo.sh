#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
export PYTHONPATH="$ROOT/src:$ROOT"
export DATA360_INSTANCE_URL="${DATA360_INSTANCE_URL:-http://127.0.0.1:8089}"
export DATA360_ACCESS_TOKEN="${DATA360_ACCESS_TOKEN:-local-mock-token}"
export DATA360_CONNECTOR_NAME="${DATA360_CONNECTOR_NAME:-harbor_pine_ingest}"
export DATA360_MODE="${DATA360_MODE:-both}"
export DATA360_EVENT_COUNT="${DATA360_EVENT_COUNT:-36}"
export DATA360_SEED="${DATA360_SEED:-360}"
export DATA360_DEAD_LETTER_PATH="${DATA360_DEAD_LETTER_PATH:-out/dead-letter.jsonl}"
export DATA360_REPORT_PATH="${DATA360_REPORT_PATH:-out/run-report.json}"
export DATA360_MAX_RETRIES="${DATA360_MAX_RETRIES:-5}"
export DATA360_BACKOFF_BASE_SECONDS="${DATA360_BACKOFF_BASE_SECONDS:-0.05}"
export DATA360_BACKOFF_CAP_SECONDS="${DATA360_BACKOFF_CAP_SECONDS:-1.0}"
export MOCK_FAIL_FIRST="${MOCK_FAIL_FIRST:-2}"
export MOCK_PORT="${MOCK_PORT:-8089}"
export MOCK_HOST="${MOCK_HOST:-127.0.0.1}"

mkdir -p out

if ! "$PYTHON" -c "import httpx, pydantic, jsonschema" >/dev/null 2>&1; then
  "$PYTHON" -m pip install -e ".[dev]"
fi

"$PYTHON" -m mock_server --host "$MOCK_HOST" --port "$MOCK_PORT" >out/mock.log 2>&1 &
MOCK_PID=$!
cleanup() {
  if kill -0 "$MOCK_PID" >/dev/null 2>&1; then
    kill "$MOCK_PID" >/dev/null 2>&1 || true
    wait "$MOCK_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

for _ in $(seq 1 50); do
  if "$PYTHON" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${MOCK_PORT}/health', timeout=1)" >/dev/null 2>&1; then
    break
  fi
  sleep 0.1
done

if ! "$PYTHON" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${MOCK_PORT}/health', timeout=1)" >/dev/null 2>&1; then
  echo "mock server failed to start" >&2
  cat out/mock.log >&2 || true
  exit 1
fi

echo "Running Harbor & Pine Media ingestion demo against the local mock..."
"$PYTHON" -m data360_connector run
echo
echo "Dead-letter file: $DATA360_DEAD_LETTER_PATH"
echo "Run report: $DATA360_REPORT_PATH"
"$PYTHON" - <<'PY'
import json
from pathlib import Path
report = json.loads(Path("out/run-report.json").read_text())
print(
    f"generated={report['generated']} accepted={report['accepted']} "
    f"schema_rejected={report['schema_rejected']} retried={report['retried_requests']} "
    f"dead_lettered={report['dead_lettered']}"
)
PY
