# data360-ingestion-connector

[![One-page overview](docs/one-pager.png)](docs/one-pager.png)

A reference connector that generates synthetic Harbor & Pine Media events, validates them, and loads them through the Data 360 Ingestion API.

[![License: MIT](https://img.shields.io/badge/License-MIT-2f5d3a.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-1e3d27.svg)](pyproject.toml)
[![Demo](https://img.shields.io/badge/demo-recorded%20run-b85c38.svg)](demo/index.html)

## Problem

Harbor & Pine Media, a fictional publisher, needs a repeatable way to land subscription and ad-sales events in Data 360 without hand-rolling retries, schema checks, or a live org for every local experiment.

## Architecture

```mermaid
flowchart LR
  gen[Synthetic generator] --> schema[JSON Schema validation]
  schema -->|valid| route{Mode}
  schema -->|invalid| dlq[Dead-letter JSONL]
  route -->|micro-batch JSON| stream["POST /api/v1/ingest/sources/{connector}/{object}"]
  route -->|CSV job| bulk["POST /jobs → PUT /batches → PATCH UploadComplete"]
  stream --> retry[Retry with exponential backoff]
  bulk --> retry
  retry -->|accepted| mock[Data 360 Ingestion API or local mock]
  retry -->|exhausted| dlq
```

```mermaid
flowchart TB
  subgraph streaming [Streaming]
    s1[JSON payload under 200 KB] --> s2[Near-real-time micro-batches]
    s2 --> s3[HTTP 202 Accepted]
  end
  subgraph bulk [Bulk]
    b1[Create job] --> b2[Upload CSV up to 150 MB]
    b2 --> b3[Close job and poll state]
  end
```

Key decisions:

1. **Streaming for small, frequent batches; bulk for larger CSV loads.** Streaming posts a `data` array to `/api/v1/ingest/sources/{connector}/{object}` and expects HTTP 202. Bulk creates a job, uploads CSV, then marks the job `UploadComplete`. The demo uses both so the split is visible in one run.
2. **Validate before the network.** JSON Schema rejects malformed rows locally and writes them to the dead-letter file with the validator messages. The mock also re-validates, matching a real connector schema check.
3. **Idempotent primary keys.** `record_id` is a SHA-256 digest of the object name and natural key. Replaying the same event upserts the same row.
4. **Retry only transient failures.** HTTP 429 and 5xx, plus transport errors, back off exponentially. HTTP 400 schema failures are not retried.
5. **No org required.** A Python mock and a Docker image implement the token, streaming, and bulk endpoints. Configuration comes only from environment variables.

## Quickstart

Python 3.11 or newer is required.

```bash
python3 -m pip install -e ".[dev]"
cp .env.example .env
make demo
```

`make demo` starts the plain-Python mock on `127.0.0.1:8089`, injects two HTTP 429 responses, runs the connector, and prints generated, accepted, rejected, retried, and dead-lettered counts.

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

To point at a real Data 360 tenant, set `DATA360_INSTANCE_URL` and `DATA360_ACCESS_TOKEN` from the token exchange. Optional `DATA360_SF_ACCESS_TOKEN` exchanges a Salesforce access token at `/services/a360/token`. Do not commit those values.

## Tests

```bash
make test
```

The suite covers schema rejection, retry and backoff, idempotent replays, environment configuration, and a pipeline run against the mock.

## Demo

Recorded synthetic run: [demo page](demo/index.html).

Live preview: a Grok Build publish of the `demo/` folder is proposed as `harbor-pine-ingest`. Confirm it on the publish card in the agent chat to put the page online. Vercel project creation was blocked for this account, so the preview is hosted on Grok Build.

The page shows events generated, accepted, rejected with reasons, retried, and dead-lettered from a recorded local run against the mock.

## Security and guardrails

- All events are synthetic and belong to the fictional publisher Harbor & Pine Media.
- Secrets stay in the environment. `.env.example` contains mock placeholders only.
- The connector never logs bearer tokens.
- Dead-letter files stay on local disk under `out/`, which is gitignored.
- The mock token `local-mock-token` is a local fixture, not an org credential.

## License

MIT. See [LICENSE](LICENSE).
