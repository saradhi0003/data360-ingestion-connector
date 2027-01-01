#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
./scripts/demo.sh
cp out/run-report.json demo/run.json
cp out/dead-letter.jsonl demo/dead-letter.jsonl
python3 - <<'PY'
import json
from pathlib import Path
report = json.loads(Path("demo/run.json").read_text())
dead = [json.loads(line) for line in Path("demo/dead-letter.jsonl").read_text().splitlines() if line.strip()]
payload = {"report": report, "dead_letters": dead}
Path("demo/recorded-run.json").write_text(json.dumps(payload, indent=2) + "\n")
print("recorded demo/recorded-run.json")
PY
