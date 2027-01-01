# Contributing

Thanks for looking at the Data 360 Ingestion Connector. This is a reference project that uses synthetic Harbor & Pine Media events only.

## Setup

Python 3.11 or newer is required.

```bash
python3 -m pip install -e ".[dev]"
make lint
make test
make demo
```

`make demo` starts the local mock and runs the connector. It does not need a Salesforce org.

## Guidelines

- Keep sample data fictional. Do not add real customer, employer, or org records.
- Do not commit secrets, tokens, `.env` files, or files under `out/`.
- Match existing module boundaries: generator, schema, client, retry, pipeline, mock server.
- Add or update tests when behavior changes.
- Run `make lint` and `make test` before opening a pull request.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Make the change and keep the diff focused.
3. Confirm lint and tests pass.
4. Open a pull request using the template.

## Reporting issues

Use the bug report or feature request templates. For vulnerabilities, follow [SECURITY.md](SECURITY.md).
