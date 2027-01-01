from __future__ import annotations

import threading
from pathlib import Path

import pytest

from mock_server.app import serve

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"


@pytest.fixture
def mock_server():
    server = serve("127.0.0.1", 0, SCHEMA_DIR, "local-mock-token", fail_first=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield {
            "url": f"http://{host}:{port}",
            "token": "local-mock-token",
            "state": server.mock_state,
            "server": server,
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.fixture
def flaky_mock_server():
    server = serve("127.0.0.1", 0, SCHEMA_DIR, "local-mock-token", fail_first=2)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield {
            "url": f"http://{host}:{port}",
            "token": "local-mock-token",
            "state": server.mock_state,
            "server": server,
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
