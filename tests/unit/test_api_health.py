"""Tests for minimal FastAPI health endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from radar.api import app
from radar.contracts import SCHEMA_VERSION


def test_api_health_endpoint() -> None:
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["mode"] == "fastapi"
    assert body["schema_version"] == SCHEMA_VERSION
    assert body["duckdb_version"] is not None
