"""Offline source-contract tests backed by real & synthetic GitHub fixtures."""

from __future__ import annotations

import json
from datetime import UTC
from pathlib import Path
from typing import Any

import httpx

from radar.ingest.github_smoke import (
    GitHubRateLimitResponse,
    GitHubRepositoryResponse,
    GitHubSmokeClient,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
MANIFEST_PATH = FIXTURES_DIR / "manifest.json"


def _load_fixture(rel_path: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES_DIR / rel_path).read_text(encoding="utf-8"))
    return data


def test_fixture_manifest_provenance_and_directory_separation() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == "1.0.0"
    entries = manifest["fixtures"]
    assert len(entries) >= 6

    for entry in entries:
        rel_path = entry["path"]
        fixture_path = FIXTURES_DIR / rel_path
        assert fixture_path.exists(), f"Missing fixture: {rel_path}"
        provenance = entry["provenance"]
        assert provenance in {"real", "synthetic"}
        if provenance == "real":
            assert "/real/" in rel_path
        else:
            assert "/synthetic/" in rel_path
        payload = _load_fixture(rel_path)
        assert payload["provenance"] == provenance
        assert entry["schema_version"] == "1.0.0"
        assert entry["sanitization_performed"]


def test_real_rate_limit_200_and_403_fixtures() -> None:
    rl_200 = _load_fixture("github/real/rate_limit_200.json")
    rl_403 = _load_fixture("github/real/rate_limit_403.json")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/rate_limit":
            return httpx.Response(200, json=rl_200["body"], headers=rl_200["headers"])
        return httpx.Response(403, json=rl_403["body"], headers=rl_403["headers"])

    with GitHubSmokeClient(
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    ) as client:
        ok = client.request_json(
            endpoint_category="rate_limit",
            endpoint_path="/rate_limit",
            schema_model=GitHubRateLimitResponse,
        )
        limited = client.request_json(
            endpoint_category="repository",
            endpoint_path="/repos/facebook/react",
            schema_model=GitHubRepositoryResponse,
        )

    assert ok.http_status == 200
    assert ok.schema_valid is True
    assert ok.ratelimit_limit == 60
    assert limited.http_status == 403
    assert limited.error_type == "rate_limited"
    assert limited.ratelimit_remaining == 0


def test_synthetic_repo_200_304_404_5xx_and_nullable_fields() -> None:
    f200 = _load_fixture("github/synthetic/repository_200.json")
    f304 = _load_fixture("github/synthetic/repository_304.json")
    f404 = _load_fixture("github/synthetic/repository_404.json")
    f5xx = _load_fixture("github/synthetic/repository_5xx.json")

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if request.url.path == "/repos/vitejs/vite":
            calls += 1
            if calls == 1:
                return httpx.Response(200, json=f200["body"], headers=f200["headers"])
            if calls == 2:
                assert request.headers.get("If-None-Match") == f200["headers"]["etag"]
                return httpx.Response(304, headers=f304["headers"])
            if calls == 3:
                return httpx.Response(503, json=f5xx["body"], headers=f5xx["headers"])
            return httpx.Response(200, json=f200["body"], headers=f200["headers"])
        return httpx.Response(404, json=f404["body"], headers=f404["headers"])

    sleeps: list[float] = []
    with GitHubSmokeClient(
        max_retries=1,
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
    ) as client:
        ev200 = client.request_json(
            endpoint_category="repository",
            endpoint_path="/repos/vitejs/vite",
            schema_model=GitHubRepositoryResponse,
            include_payload=True,
        )
        ev304 = client.request_json(
            endpoint_category="repository_conditional",
            endpoint_path="/repos/vitejs/vite",
            schema_model=GitHubRepositoryResponse,
            use_cached_etag=True,
        )
        ev503_recovered = client.request_json(
            endpoint_category="repository_retry",
            endpoint_path="/repos/vitejs/vite",
            schema_model=GitHubRepositoryResponse,
        )
        ev404 = client.request_json(
            endpoint_category="negative_404",
            endpoint_path="/repos/sushantydv01/__nonexistent_radar_probe__",
            schema_model=GitHubRepositoryResponse,
        )

    assert ev200.http_status == 200
    assert ev200.schema_valid is True
    assert ev304.http_status == 304
    assert ev304.conditional_used_etag is True
    assert ev503_recovered.http_status == 200
    assert ev503_recovered.attempts == 2
    assert sleeps == [1.0]
    assert ev404.http_status == 404
    assert ev404.error_type == "not_found"

    # Verify nullable optional fields and UTC timestamp parsing
    minimal_body = dict(f200["body"])
    minimal_body["description"] = None
    minimal_body["homepage"] = None
    minimal_body["language"] = None
    minimal_body["license"] = None
    minimal_body["pushed_at"] = None
    minimal_body.pop("topics", None)
    parsed = GitHubRepositoryResponse.model_validate(minimal_body)
    assert parsed.created_at.tzinfo == UTC
    assert parsed.topics == []
