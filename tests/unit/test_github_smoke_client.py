"""Offline unit tests for GitHubSmokeClient failure modes, retries, and ETag caching."""

from __future__ import annotations

import json
from typing import Any

import httpx

from radar.ingest.github_smoke import (
    GitHubRateLimitResponse,
    GitHubRepositoryResponse,
    GitHubSmokeClient,
    parse_retry_after_seconds,
    sanitize_headers,
)

SAMPLE_REPO_PAYLOAD: dict[str, Any] = {
    "id": 10270250,
    "name": "react",
    "full_name": "react/react",
    "private": False,
    "owner": {"login": "react", "id": 69631, "type": "Organization"},
    "html_url": "https://github.com/react/react",
    "description": None,
    "fork": False,
    "homepage": "https://react.dev",
    "language": "JavaScript",
    "stargazers_count": 230000,
    "watchers_count": 230000,
    "forks_count": 47000,
    "open_issues_count": 900,
    "archived": False,
    "disabled": False,
    "default_branch": "main",
    "license": None,
    "topics": ["react", "ui"],
    "created_at": "2013-05-24T16:15:54Z",
    "updated_at": "2026-12-04T10:00:00Z",
    "pushed_at": "2026-12-04T09:55:00Z",
}


def test_sanitize_headers_strips_auth_and_cookies() -> None:
    headers = httpx.Headers(
        {
            "Authorization": "Bearer secret-token-value",
            "Cookie": "session=abc",
            "ETag": '"abc123"',
            "X-RateLimit-Remaining": "999",
        }
    )
    sanitized = sanitize_headers(headers)
    assert "authorization" not in sanitized
    assert "cookie" not in sanitized
    assert sanitized["etag"] == '"abc123"'
    assert sanitized["x-ratelimit-remaining"] == "999"


def test_repository_200_and_conditional_304_etag_flow() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(
                200,
                json=SAMPLE_REPO_PAYLOAD,
                headers={
                    "ETag": 'W/"etag-v1"',
                    "Last-Modified": "Fri, 04 Dec 2026 10:00:00 GMT",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "X-RateLimit-Limit": "1000",
                    "X-RateLimit-Remaining": "999",
                    "X-RateLimit-Reset": "1796385600",
                },
            )
        assert request.headers.get("If-None-Match") == 'W/"etag-v1"'
        return httpx.Response(
            304,
            headers={
                "ETag": 'W/"etag-v1"',
                "X-GitHub-Api-Version": "2022-11-28",
                "X-RateLimit-Limit": "1000",
                "X-RateLimit-Remaining": "999",
                "X-RateLimit-Reset": "1796385600",
            },
        )

    with GitHubSmokeClient(
        token="ghs_test_token_never_logged",
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    ) as client:
        first = client.request_json(
            endpoint_category="repository",
            endpoint_path="/repos/react/react",
            schema_model=GitHubRepositoryResponse,
            include_payload=True,
        )
        second = client.request_json(
            endpoint_category="repository_conditional",
            endpoint_path="/repos/react/react",
            schema_model=GitHubRepositoryResponse,
            use_cached_etag=True,
        )

    assert first.http_status == 200
    assert first.schema_valid is True
    assert first.etag == 'W/"etag-v1"'
    assert first.sanitized_payload is not None
    assert first.sanitized_payload["full_name"] == "react/react"
    assert "ghs_test_token_never_logged" not in first.model_dump_json()

    assert second.http_status == 304
    assert second.schema_valid is True
    assert second.conditional_used_etag is True


def test_rate_limit_200_and_403_handling() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/rate_limit":
            return httpx.Response(
                200,
                json={
                    "resources": {
                        "core": {
                            "limit": 1000,
                            "used": 1,
                            "remaining": 999,
                            "reset": 1796385600,
                        }
                    }
                },
                headers={"X-RateLimit-Limit": "1000", "X-RateLimit-Remaining": "999"},
            )
        return httpx.Response(
            403,
            json={"message": "API rate limit exceeded"},
            headers={"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "0"},
        )

    with GitHubSmokeClient(
        transport=httpx.MockTransport(handler),
        sleep_fn=lambda _: None,
    ) as client:
        rl = client.request_json(
            endpoint_category="rate_limit",
            endpoint_path="/rate_limit",
            schema_model=GitHubRateLimitResponse,
        )
        blocked = client.request_json(
            endpoint_category="repository",
            endpoint_path="/repos/facebook/react",
            schema_model=GitHubRepositoryResponse,
        )

    assert rl.http_status == 200
    assert rl.schema_valid is True
    assert blocked.http_status == 403
    assert blocked.schema_valid is False
    assert blocked.error_type == "rate_limited"
    assert blocked.ratelimit_remaining == 0
    assert blocked.attempts == 1


def test_404_not_retried_and_5xx_retries_with_retry_after() -> None:
    sleeps: list[float] = []
    attempts_by_path: dict[str, int] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        attempts_by_path[path] = attempts_by_path.get(path, 0) + 1
        if path.endswith("/missing"):
            return httpx.Response(404, json={"message": "Not Found"})
        if attempts_by_path[path] < 3:
            return httpx.Response(503, headers={"Retry-After": "1"})
        return httpx.Response(200, json=SAMPLE_REPO_PAYLOAD)

    with GitHubSmokeClient(
        max_retries=2,
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
    ) as client:
        not_found = client.request_json(
            endpoint_category="negative_404",
            endpoint_path="/repos/org/missing",
            schema_model=GitHubRepositoryResponse,
        )
        recovered = client.request_json(
            endpoint_category="repository",
            endpoint_path="/repos/react/react",
            schema_model=GitHubRepositoryResponse,
        )

    assert not_found.http_status == 404
    assert not_found.attempts == 1
    assert not_found.error_type == "not_found"

    assert recovered.http_status == 200
    assert recovered.attempts == 3
    assert recovered.schema_valid is True
    assert sleeps == [1.0, 1.0]


def test_timeout_network_invalid_json_and_schema_error() -> None:
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/timeout":
            raise httpx.ReadTimeout("timed out")
        if path == "/network":
            raise httpx.ConnectError("dns failure")
        if path == "/bad-json":
            return httpx.Response(200, content=b"{not-json")
        if path == "/bad-schema":
            return httpx.Response(200, content=json.dumps({"id": "wrong-type"}).encode("utf-8"))
        return httpx.Response(500)

    with GitHubSmokeClient(
        max_retries=1,
        base_backoff_seconds=0.25,
        transport=httpx.MockTransport(handler),
        sleep_fn=sleeps.append,
    ) as client:
        timeout_ev = client.request_json(endpoint_category="t", endpoint_path="/timeout")
        network_ev = client.request_json(endpoint_category="n", endpoint_path="/network")
        bad_json_ev = client.request_json(endpoint_category="j", endpoint_path="/bad-json")
        bad_schema_ev = client.request_json(
            endpoint_category="s",
            endpoint_path="/bad-schema",
            schema_model=GitHubRepositoryResponse,
        )

    assert timeout_ev.error_type == "timeout"
    assert timeout_ev.attempts == 2
    assert network_ev.error_type == "network_error"
    assert network_ev.attempts == 2
    assert sleeps == [0.25, 0.25]
    assert bad_json_ev.error_type == "invalid_json"
    assert bad_schema_ev.error_type == "schema_validation_error"
    assert parse_retry_after_seconds("2") == 2.0
