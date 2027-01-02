# Data 360 Ingestion Connector

Generate synthetic Harbor & Pine Media events, validate them against JSON Schema, and load them through the Data 360 Ingestion API with retries, idempotent keys, and a local mock.

[![CI](https://github.com/saradhi0003/data360-ingestion-connector/actions/workflows/ci.yml/badge.svg)](https://github.com/saradhi0003/data360-ingestion-connector/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2f5d3a.svg)](LICENSE)
[![Live demo](https://img.shields.io/badge/demo-live-b85c38.svg)](https://harbor-pine-ingest.apps.grok.bot)

**Live demo:** [https://harbor-pine-ingest.apps.grok.bot](https://harbor-pine-ingest.apps.grok.bot) — a recorded synthetic run against the local mock. The page reads `demo/recorded-run.json` and does not call a live org.

## Walkthrough

[![Walkthrough poster](docs/demo/walkthrough-poster.png)](https://github.com/saradhi0003/data360-ingestion-connector/blob/main/docs/demo/walkthrough.mp4)

Recorded from the public demo (synthetic data). It shows a recorded ingestion run with generated, accepted, rejected, retried and dead-lettered events, retries with exponential backoff, and completed bulk jobs.

[![One-page overview](docs/one-pager.png)](docs/ONE-PAGER.md)

## The idea / problem

Harbor & Pine Media is a fictional publisher. Subscription lifecycle events and ad-sales events need a repeatable path into Data 360: schema checks before the network, retries only for transient failures, and a way to experiment without a live org.

This repository is a reference connector for that path. It generates a seeded batch of synthetic events, rejects malformed rows locally, sends valid rows in streaming and/or bulk mode, and writes rejects plus exhausted failures to a dead-letter JSONL file.

## Architecture

```mermaid
flowchart LR
  gen[Synthetic generator] --> schema[JSON Schema validation]
  schema -->|invalid| dlq[Dead-letter JSONL]
  schema -->|valid| route{DATA360_MODE}
  route -->|streaming or first half in both| test["POST .../actions/test"]
  test --> stream["POST /api/v1/ingest/sources/{connector}/{object}"]
  route -->|bulk or second half in both| bulk["POST /jobs → PUT /batches → PATCH UploadComplete → GET job"]
  stream --> retry[Retry 429 / 5xx / transport]
  bulk --> retry
  retry -->|accepted| dest[Data 360 Ingestion API or local mock]
  retry -->|exhausted or non-retryable| dlq
  dest --> probe[Replay one SubscriptionEvent]
```

```mermaid
flowchart TB
  subgraph streaming [Streaming]
    s1[Chunk JSON under 200 KB] --> s2[Validate with actions/test]
    s2 --> s3[POST data array]
    s3 --> s4[HTTP 200 or 202]
  end
  subgraph bulk [Bulk]
    b1[Create upsert job] --> b2[Upload CSV batch]
    b2 --> b3[PATCH state UploadComplete]
    b3 --> b4[Poll until JobComplete, Failed, or Aborted]
  end
```

Key decisions:

1. **Streaming for small batches; bulk for CSV jobs.** Streaming posts a `data` array to `/api/v1/ingest/sources/{connector}/{object}` after a dry-run `.../actions/test` call. The client splits payloads so each JSON body stays under 200 KB. Bulk creates a job, uploads CSV, marks the job `UploadComplete`, and polls job state. `DATA360_MODE=both` sends the first half of each object's valid rows by streaming and the rest by bulk.
2. **Validate before the network.** JSON Schema (draft 2020-12) rejects malformed rows locally and writes them to the dead-letter file with the validator messages. The mock re-validates, matching a connector schema check.
3. **Idempotent primary keys.** `record_id` is the first 32 hex characters of a SHA-256 digest of the object name and natural key. Replaying the same event upserts the same row. After ingest, the pipeline replays one valid `SubscriptionEvent` as an idempotency probe.
4. **Retry only transient failures.** HTTP 429, 500, 502, 503, and 504, plus transport errors, back off exponentially. A numeric `Retry-After` header is honored when present. HTTP 400 schema failures are not retried.
5. **No org required.** A Python mock and a Docker image implement token, streaming, and bulk endpoints. Configuration comes from environment variables.

## Features

- Seeded synthetic `SubscriptionEvent` and `AdSalesEvent` records for Harbor & Pine Media, including a small share of intentionally invalid rows so schema checks fire.
- Local JSON Schema validation with per-field error messages.
- Streaming ingest with 200 KB chunking and a validation test call.
- Bulk CSV upsert jobs with state polling.
- Exponential backoff for retryable HTTP statuses and transport errors.
- Deterministic `record_id` values so replays upsert rather than duplicate.
- Dead-letter JSONL for schema rejects, ingest failures, and bulk jobs that do not reach `JobComplete`.
- Environment-only configuration, including optional Salesforce-to-Data 360 token exchange at `/services/a360/token`.
- Local mock (`python -m mock_server`) and Docker mock (`make mock-docker`) with optional injected HTTP 429 responses.
- Static demo page that renders a recorded synthetic run.

## Quickstart

Python 3.11 or newer is required.

```bash
python3 -m pip install -e ".[dev]"
make demo
```

`make demo` starts the plain-Python mock on `127.0.0.1:8089`, injects two HTTP 429 responses, runs the connector, and prints generated, accepted, rejected, retried, and dead-lettered counts. The script sets mock defaults itself; it does not load `.env`.

A verified local run of that command produced:

```text
generated=36 accepted=32 schema_rejected=4 retried=2 dead_lettered=4
```

Those counts match the recorded live demo.

Plain-Python mock only:

```bash
make mock
```

Docker mock:

```bash
make mock-docker
```

Then, in another shell:

```bash
export DATA360_INSTANCE_URL=http://127.0.0.1:8089
export DATA360_ACCESS_TOKEN=local-mock-token
python3 -m data360_connector run
```

`.env.example` lists the environment variables. Copy it only if you want a local file to edit; export the values before a manual run. To point at a real Data 360 tenant, set `DATA360_INSTANCE_URL` and `DATA360_ACCESS_TOKEN` from the token exchange. Optional `DATA360_SF_ACCESS_TOKEN` exchanges a Salesforce access token at `/services/a360/token`. Do not commit those values.

## Tech stack

- Python 3.11+
- httpx, Pydantic, jsonschema
- JSON Schema draft 2020-12 (`schemas/`)
- pytest
- Ruff (lint)
- Optional Docker Compose mock
- Static HTML demo (`demo/`)

## Testing

```bash
make lint
make test
```

`make test` runs pytest. The suite covers schema rejection, retry and backoff, idempotent streaming and bulk replays, environment configuration, and a pipeline run against the mock. CI also runs `make demo` against the local mock on Python 3.11 and 3.12.

## Security & privacy

- All events are synthetic and belong to the fictional publisher Harbor & Pine Media. Advertiser and campaign names in the generator are fictional.
- The live demo is a recorded synthetic run. It does not connect to a Salesforce org.
- Secrets stay in the environment. `.env.example` contains mock placeholders only.
- The connector source does not print bearer tokens.
- Dead-letter files and run reports stay on local disk under `out/`, which is gitignored.
- The mock token `local-mock-token` is a local fixture, not an org credential.

See [SECURITY.md](SECURITY.md) for reporting.

## Roadmap

- Record a real-app walkthrough and replace the pending marker above.
- Document a run against a real Data 360 tenant after credentials are supplied outside this repository.

## One-pager

- Markdown: [docs/ONE-PAGER.md](docs/ONE-PAGER.md)
- Graphic: [docs/one-pager.png](docs/one-pager.png)
- HTML source: [docs/one-pager.html](docs/one-pager.html)

## License

MIT. See [LICENSE](LICENSE).
