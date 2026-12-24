"""Focused tests for isolated test providers and CORS-safe httpx upstream error handling."""
from __future__ import annotations

import httpx

from app.core.config import settings
from app.db.store import JsonRepository, get_repo
from app.providers import get_storage
from app.providers.storage_local import LocalStorage


def test_test_environment_uses_local_isolated_providers():
    assert settings.db_provider == "json"
    assert settings.storage_provider == "local"
    assert isinstance(get_repo(), JsonRepository)
    assert isinstance(get_storage(), LocalStorage)


def test_upstream_timeout_returns_503_with_cors(client, monkeypatch):
    def boom(*args, **kwargs):
        raise httpx.ReadTimeout("simulated timeout")

    monkeypatch.setattr(get_repo(), "list_cases", boom)
    r = client.get("/api/cases", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 503
    assert "timed out" in r.json()["detail"].lower()
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_upstream_connect_error_returns_503_with_cors(client, monkeypatch):
    def boom(*args, **kwargs):
        raise httpx.ConnectError("simulated disconnect")

    monkeypatch.setattr(get_repo(), "list_cases", boom)
    r = client.get("/api/cases", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 503
    assert "unreachable" in r.json()["detail"].lower()
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"
