from __future__ import annotations

import pytest

from data360_connector.config import Settings


def test_settings_require_instance_url(monkeypatch):
    monkeypatch.delenv("DATA360_INSTANCE_URL", raising=False)
    monkeypatch.setenv("DATA360_ACCESS_TOKEN", "local-mock-token")
    with pytest.raises(ValueError, match="DATA360_INSTANCE_URL"):
        Settings.from_env()


def test_settings_require_a_token(monkeypatch):
    monkeypatch.setenv("DATA360_INSTANCE_URL", "http://127.0.0.1:8089")
    monkeypatch.delenv("DATA360_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("DATA360_SF_ACCESS_TOKEN", raising=False)
    with pytest.raises(ValueError, match="DATA360_ACCESS_TOKEN"):
        Settings.from_env()


def test_settings_read_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA360_INSTANCE_URL", "http://127.0.0.1:8089/")
    monkeypatch.setenv("DATA360_ACCESS_TOKEN", "local-mock-token")
    monkeypatch.setenv("DATA360_MODE", "streaming")
    monkeypatch.setenv("DATA360_EVENT_COUNT", "12")
    settings = Settings.from_env(schema_dir=tmp_path)
    assert settings.instance_url == "http://127.0.0.1:8089"
    assert settings.mode == "streaming"
    assert settings.event_count == 12
