"""Run the local Data 360 Ingestion API mock."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from mock_server.app import serve


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Data 360 Ingestion API mock")
    parser.add_argument("--host", default=os.environ.get("MOCK_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MOCK_PORT", "8089")))
    parser.add_argument(
        "--schema-dir",
        default=os.environ.get(
            "DATA360_SCHEMA_DIR",
            str(Path(__file__).resolve().parents[1] / "schemas"),
        ),
    )
    args = parser.parse_args()
    token = os.environ.get("DATA360_ACCESS_TOKEN", "local-mock-token")
    fail_first = int(os.environ.get("MOCK_FAIL_FIRST", "0"))
    server = serve(args.host, args.port, Path(args.schema_dir), token, fail_first)
    print(f"mock ingestion api listening on http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
