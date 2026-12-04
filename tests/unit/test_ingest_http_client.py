"""Unit tests for shared ingestion HTTP client, retry, cache, and provenance."""

from __future__ import annotations

import logging
import random
from pathlib import Path

import httpx
import pytest

from radar.ingest.cache import CachedResourceState, ETagCache
from radar.ingest.config import IngestConfig
from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.provenance import redact_url, sanitize_headers


def test_http_client_200_304_etag_reuse_and_token_scoping(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    cache_path = tmp_path / "etag_cache.json"
    cache = ETagCache(cache_path)
    seen_auth_headers: list[str | None] = []
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_auth_headers.append(request.headers.get("Authorization"))
        if request.url.host == "api.github.com":
            if calls == 1:
                return httpx.Response(
                    200,
                    json={"id": 1, "name": "react"},
                    headers={
                        "Content-Type": "application/json",
                        "ETag": '"etag-1"',
                        "Last-Modified": "Fri, 04 Dec 2026 10:00:00 GMT",
                        "X-RateLimit-Limit": "1000",
                        "X-RateLimit-Remaining": "999",
                        "X-RateLimit-Reset": "1796385600",
                    },
                )
            assert request.headers.get("If-None-Match") == '"etag-1"'
            return httpx.Response(304, headers={"ETag": '"etag-1"'})
        return httpx.Response(200, json={"name": "zod"})

    cfg = IngestConfig(data_dir=tmp_path)
    with caplog.at_level(logging.INFO, logger="radar.ingest.http"):
        with IngestHttpClient(
            config=cfg,
            github_token="ghs_super_secret_token",
            etag_cache=cache,
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        ) as client:
            r1 = client.request(
                source="github",
                endpoint_category="repo",
                entity_id="react/react",
                url="https://api.github.com/repos/react/react?secret=abc",
            )
            assert r1.outcome == HttpOutcome.SUCCESS
            assert r1.payload_sha256 is not None
            cache.put(
                "https://api.github.com/repos/react/react?secret=abc",
                CachedResourceState(
                    etag=r1.etag,
                    last_modified=r1.last_modified,
                    payload_sha256=r1.payload_sha256,
                    raw_path="raw/github/test.json.gz",
                    captured_at_utc="2026-12-04T10:00:00Z",
                ),
            )
            cache.save()

            r2 = client.request(
                source="github",
                endpoint_category="repo",
                entity_id="react/react",
                url="https://api.github.com/repos/react/react?secret=abc",
            )
            r_npm = client.request(
                source="npm",
                endpoint_category="packument",
                entity_id="zod",
                url="https://registry.npmjs.org/zod",
            )

    assert r2.outcome == HttpOutcome.NOT_MODIFIED
    assert r2.reused_cache_sha256 == r1.payload_sha256
    assert r_npm.outcome == HttpOutcome.SUCCESS
    # Token only sent to api.github.com, never registry.npmjs.org
    assert seen_auth_headers == [
        "Bearer ghs_super_secret_token",
        "Bearer ghs_super_secret_token",
        None,
    ]
    # Logs must never contain token or query string
    log_text = caplog.text
    assert "ghs_super_secret_token" not in log_text
    assert "secret=abc" not in log_text
    assert (
        redact_url("https://api.github.com/repos/a/b?token=123")
        == "https://api.github.com/repos/a/b"
    )
    assert "authorization" not in sanitize_headers({"Authorization": "Bearer x", "ETag": "y"})


def test_http_client_errors_retries_and_validation(tmp_path: Path) -> None:
    sleeps: list[float] = []
    attempts: dict[str, int] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        p = request.url.path
        attempts[p] = attempts.get(p, 0) + 1
        if p == "/403":
            return httpx.Response(
                403,
                json={"message": "rate limit"},
                headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1796385600"},
            )
        if p == "/404":
            return httpx.Response(404, json={"message": "Not Found"})
        if p == "/429":
            if attempts[p] == 1:
                return httpx.Response(429, headers={"Retry-After": "1"})
            return httpx.Response(200, json={"ok": True})
        if p == "/500":
            return httpx.Response(500)
        if p == "/503":
            if attempts[p] == 1:
                return httpx.Response(503, headers={"Retry-After": "2"})
            return httpx.Response(200, json={"ok": True})
        if p == "/timeout":
            raise httpx.ReadTimeout("timeout")
        if p == "/conn":
            raise httpx.ConnectError("dns fail")
        if p == "/bad-json":
            return httpx.Response(
                200, content=b"{bad", headers={"Content-Type": "application/json"}
            )
        if p == "/bad-ct":
            return httpx.Response(
                200, content=b"<html></html>", headers={"Content-Type": "text/html"}
            )
        if p == "/oversized":
            return httpx.Response(200, content=b'{"x": "' + b"a" * 200 + b'"}')
        return httpx.Response(400)

    cfg = IngestConfig(
        data_dir=tmp_path,
        max_retries=1,
        base_backoff_seconds=0.5,
        max_response_bytes=100,
        github_min_interval_seconds=0.0,
    )
    with IngestHttpClient(
        config=cfg,
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
        rng=random.Random(42),  # noqa: S311
    ) as client:
        r403 = client.request(
            source="github", endpoint_category="e", entity_id="1", url="https://example.com/403"
        )
        r404 = client.request(
            source="github", endpoint_category="e", entity_id="2", url="https://example.com/404"
        )
        r429 = client.request(
            source="github", endpoint_category="e", entity_id="3", url="https://example.com/429"
        )
        r500 = client.request(
            source="github", endpoint_category="e", entity_id="4", url="https://example.com/500"
        )
        r503 = client.request(
            source="github", endpoint_category="e", entity_id="5", url="https://example.com/503"
        )
        rto = client.request(
            source="github", endpoint_category="e", entity_id="6", url="https://example.com/timeout"
        )
        rconn = client.request(
            source="github", endpoint_category="e", entity_id="7", url="https://example.com/conn"
        )
        rjson = client.request(
            source="github",
            endpoint_category="e",
            entity_id="8",
            url="https://example.com/bad-json",
        )
        rct = client.request(
            source="github", endpoint_category="e", entity_id="9", url="https://example.com/bad-ct"
        )
        rover = client.request(
            source="github",
            endpoint_category="e",
            entity_id="10",
            url="https://example.com/oversized",
        )

        rl_snap = client.rate_limiter.snapshot()

    assert r403.outcome == HttpOutcome.RATE_LIMITED and r403.attempts == 1
    assert r404.outcome == HttpOutcome.NOT_FOUND and r404.attempts == 1
    assert r429.outcome == HttpOutcome.SUCCESS and r429.attempts == 2
    assert r500.outcome == HttpOutcome.RETRYABLE_ERROR and r500.attempts == 2
    assert r503.outcome == HttpOutcome.SUCCESS and r503.attempts == 2
    assert rto.outcome == HttpOutcome.RETRYABLE_ERROR and rto.attempts == 2
    assert rconn.outcome == HttpOutcome.RETRYABLE_ERROR and rconn.attempts == 2
    assert rjson.outcome == HttpOutcome.INVALID_RESPONSE
    assert rct.outcome == HttpOutcome.INVALID_RESPONSE
    assert rover.outcome == HttpOutcome.INVALID_RESPONSE
    assert rl_snap["github"]["remaining"] == 0
    assert rl_snap["github"]["reset_epoch"] == 1796385600
    assert sleeps[0] == 1.0  # 429 Retry-After
    assert sleeps[2] == 2.0  # 503 Retry-After
