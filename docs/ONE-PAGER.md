# Data 360 Ingestion Connector: land clean events reliably

A reference connector that sends made-up subscription and ad-sales events into Salesforce Data 360, with checks and safe retries.

Built by Raghu Ramaraju · [github.com/saradhi0003](https://github.com/saradhi0003)

Fictional data · personal project

Graphic overview: [one-pager.png](one-pager.png) · HTML: [one-pager.html](one-pager.html)

## What it is

A connector for a fictional publisher, Harbor & Pine Media. It creates synthetic events, checks every record against a schema, and loads them through the Data 360 Ingestion API in streaming or bulk mode.

## The idea

A publisher needs a repeatable way to land subscription and ad-sales events without hand-rolling retries, schema checks, or a live org for every local experiment. This project is that path: generate, validate, send, and recover, using sample data only.

## How it works

1. **Generate.** Synthetic subscription and ad-sales events.
2. **Validate.** Each record is checked against a JSON schema.
3. **Send.** Streaming micro-batches or bulk CSV jobs.
4. **Recover.** Failures retry with growing waits; rejects go to a separate file.

## Key features

- **Schema checks.** Bad records never reach Data 360.
- **Two modes.** Streaming and bulk loading.
- **Backoff retries.** Temporary failures are retried safely.
- **Dead-letter file.** Rejected records are kept for review.
- **Local mock.** Works without a live org.
- **End-to-end demo.** One command runs the full path.

## Tech stack

- Python
- JSON Schema
- Data 360 Ingestion API
- pytest

## Demo

Live recorded synthetic run: [https://harbor-pine-ingest.apps.grok.bot](https://harbor-pine-ingest.apps.grok.bot)

The page shows a recorded local run against the mock. It does not call a live org.

## Live vs next

**Live today**

- Connector with tests
- End-to-end demo
- Hosted demo: [https://harbor-pine-ingest.apps.grok.bot](https://harbor-pine-ingest.apps.grok.bot)

**Next**

- Real-app walkthrough recording
