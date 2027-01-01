# Security policy

## Scope

This repository is a reference connector for synthetic Harbor & Pine Media events. It is a personal project. Sample and synthetic data only.

## Supported versions

Security fixes are applied on the default branch.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through [GitHub Security Advisories](https://github.com/saradhi0003/data360-ingestion-connector/security/advisories/new).

Do not open a public issue for a vulnerability. Do not include real org credentials, access tokens, or customer data in a report.

## Handling secrets

- Keep tokens in the environment. Do not commit `.env` files or real credentials.
- `.env.example` contains local mock placeholders only.
- `local-mock-token` is a fixture for the local mock, not a production secret.
- Dead-letter files under `out/` can contain generated event payloads. That directory is gitignored.

## Demo data

The live demo at https://harbor-pine-ingest.apps.grok.bot is a recorded synthetic run. It does not connect to a Salesforce org.
