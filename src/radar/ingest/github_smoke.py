"""Minimal, reusable GitHub REST API smoke-verification client (Phase 3.1)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

GITHUB_API_BASE_URL = "https://api.github.com"
GITHUB_API_VERSION = "2022-11-28"
USER_AGENT = "OpenSource-Radar-Smoke/0.1.0"

SENSITIVE_HEADER_NAMES = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "x-github-token",
    }
)


class GitHubRateLimitBucket(BaseModel):
    """Individual GitHub rate-limit resource bucket."""

    model_config = ConfigDict(extra="ignore")

    limit: int = Field(ge=0)
    used: int = Field(ge=0)
    remaining: int = Field(ge=0)
    reset: int = Field(ge=0)


class GitHubRateLimitResources(BaseModel):
    """Rate-limit resource buckets returned by GET /rate_limit."""

    model_config = ConfigDict(extra="ignore")

    core: GitHubRateLimitBucket
    search: GitHubRateLimitBucket | None = None
    graphql: GitHubRateLimitBucket | None = None


class GitHubRateLimitResponse(BaseModel):
    """Validated subset of GET /rate_limit response."""

    model_config = ConfigDict(extra="ignore")

    resources: GitHubRateLimitResources


class GitHubLicenseSummary(BaseModel):
    """Nullable license object embedded in GitHub repository metadata."""

    model_config = ConfigDict(extra="ignore")

    key: str
    name: str
    spdx_id: str | None = None
    url: str | None = None


class GitHubOwnerSummary(BaseModel):
    """Owner summary embedded in GitHub repository metadata."""

    model_config = ConfigDict(extra="ignore")

    login: str
    id: int
    type: str


class GitHubRepositoryResponse(BaseModel):
    """Validated public repository contract for GET /repos/{owner}/{repo}."""

    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    full_name: str
    private: bool
    owner: GitHubOwnerSummary
    html_url: str
    description: str | None = None
    fork: bool
    homepage: str | None = None
    language: str | None = None
    stargazers_count: int = Field(ge=0)
    watchers_count: int = Field(ge=0)
    forks_count: int = Field(ge=0)
    open_issues_count: int = Field(ge=0)
    archived: bool
    disabled: bool
    default_branch: str
    license: GitHubLicenseSummary | None = None
    topics: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    pushed_at: datetime | None = None


class SmokeRequestEvidence(BaseModel):
    """Sanitized HTTP and schema-validation evidence for one smoke request."""

    model_config = ConfigDict(extra="forbid")

    endpoint_category: str
    endpoint_path: str
    http_status: int | None = None
    api_version_header: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    ratelimit_limit: int | None = None
    ratelimit_remaining: int | None = None
    ratelimit_reset: int | None = None
    response_time_ms: float = Field(ge=0.0)
    attempts: int = Field(ge=1)
    schema_valid: bool
    schema_error: str | None = None
    error_type: str | None = None
    conditional_used_etag: bool = False
    sanitized_payload: dict[str, Any] | None = None


class SmokeRunSummary(BaseModel):
    """Aggregate machine-readable smoke run report without secrets."""

    model_config = ConfigDict(extra="forbid")

    generated_at_utc: datetime
    auth_mode: str
    total_requests: int
    passed_requests: int
    evidence: list[SmokeRequestEvidence]


def sanitize_headers(headers: httpx.Headers | dict[str, str]) -> dict[str, str]:
    """Return lowercase headers with authentication/cookie headers removed."""
    return {k.lower(): v for k, v in headers.items() if k.lower() not in SENSITIVE_HEADER_NAMES}


def _parse_int_header(headers: dict[str, str], name: str) -> int | None:
    raw = headers.get(name.lower())
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def parse_retry_after_seconds(value: str | None) -> float | None:
    """Parse HTTP Retry-After header (delta-seconds or HTTP-date)."""
    if not value:
        return None
    stripped = value.strip()
    try:
        return max(0.0, float(stripped))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(stripped)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return max(0.0, (dt - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError):
        return None


def sanitize_repository_payload(model: GitHubRepositoryResponse) -> dict[str, Any]:
    """Extract only contract-relevant, sanitized public fields."""
    return model.model_dump(mode="json")


class GitHubSmokeClient:
    """Bounded, retry-aware GitHub REST verification client."""

    def __init__(
        self,
        *,
        token: str | None = None,
        base_url: str = GITHUB_API_BASE_URL,
        timeout_seconds: float = 15.0,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.5,
        max_retry_wait_seconds: float = 10.0,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._token = token
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._base_backoff_seconds = base_backoff_seconds
        self._max_retry_wait_seconds = max_retry_wait_seconds
        self._sleep_fn = sleep_fn
        self._etag_cache: dict[str, str] = {}
        self._client = httpx.Client(
            base_url=self._base_url,
            timeout=self._timeout_seconds,
            transport=transport,
            follow_redirects=True,
        )

    def close(self) -> None:
        """Close the underlying HTTPX client."""
        self._client.close()

    def __enter__(self) -> GitHubSmokeClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def etag_cache(self) -> dict[str, str]:
        """Return a shallow copy of captured ETags for this session."""
        return dict(self._etag_cache)

    def _build_headers(self, *, use_etag_for: str | None = None) -> tuple[dict[str, str], bool]:
        headers: dict[str, str] = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": USER_AGENT,
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        used_etag = False
        if use_etag_for and use_etag_for in self._etag_cache:
            headers["If-None-Match"] = self._etag_cache[use_etag_for]
            used_etag = True
        return headers, used_etag

    def _compute_wait_seconds(self, attempt: int, headers: dict[str, str]) -> float:
        retry_after = parse_retry_after_seconds(headers.get("retry-after"))
        if retry_after is not None:
            return min(retry_after, self._max_retry_wait_seconds)
        backoff = float(self._base_backoff_seconds * (2**attempt))
        return min(backoff, self._max_retry_wait_seconds)

    def request_json(
        self,
        *,
        endpoint_category: str,
        endpoint_path: str,
        schema_model: type[BaseModel] | None = None,
        use_cached_etag: bool = False,
        include_payload: bool = False,
    ) -> SmokeRequestEvidence:
        """Execute a GET request with bounded retries and schema validation."""
        path = endpoint_path if endpoint_path.startswith("/") else f"/{endpoint_path}"
        start = time.perf_counter()
        attempts = 0
        last_error_type: str | None = None
        last_error_msg: str | None = None
        last_status: int | None = None
        last_headers: dict[str, str] = {}
        used_etag = False

        for attempt in range(self._max_retries + 1):
            attempts = attempt + 1
            req_headers, used_etag = self._build_headers(
                use_etag_for=path if use_cached_etag else None
            )
            try:
                resp = self._client.get(path, headers=req_headers)
                last_status = resp.status_code
                last_headers = sanitize_headers(resp.headers)
            except httpx.TimeoutException as exc:
                last_error_type = "timeout"
                last_error_msg = str(exc)
                if attempt < self._max_retries:
                    self._sleep_fn(self._compute_wait_seconds(attempt, {}))
                    continue
                break
            except httpx.RequestError as exc:
                last_error_type = "network_error"
                last_error_msg = str(exc)
                if attempt < self._max_retries:
                    self._sleep_fn(self._compute_wait_seconds(attempt, {}))
                    continue
                break

            if resp.status_code == 304:
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return self._build_evidence(
                    endpoint_category=endpoint_category,
                    endpoint_path=path,
                    status=304,
                    headers=last_headers,
                    elapsed_ms=elapsed_ms,
                    attempts=attempts,
                    schema_valid=True,
                    used_etag=used_etag,
                )

            if resp.status_code == 200:
                etag_val = last_headers.get("etag")
                if etag_val:
                    self._etag_cache[path] = etag_val
                try:
                    raw_data = resp.json()
                except json.JSONDecodeError as exc:
                    elapsed_ms = (time.perf_counter() - start) * 1000.0
                    return self._build_evidence(
                        endpoint_category=endpoint_category,
                        endpoint_path=path,
                        status=200,
                        headers=last_headers,
                        elapsed_ms=elapsed_ms,
                        attempts=attempts,
                        schema_valid=False,
                        schema_error=f"Invalid JSON: {exc}",
                        error_type="invalid_json",
                        used_etag=used_etag,
                    )

                sanitized_payload: dict[str, Any] | None = None
                if schema_model is not None:
                    try:
                        parsed = schema_model.model_validate(raw_data)
                        if include_payload:
                            sanitized_payload = parsed.model_dump(mode="json")
                    except ValidationError as exc:
                        elapsed_ms = (time.perf_counter() - start) * 1000.0
                        return self._build_evidence(
                            endpoint_category=endpoint_category,
                            endpoint_path=path,
                            status=200,
                            headers=last_headers,
                            elapsed_ms=elapsed_ms,
                            attempts=attempts,
                            schema_valid=False,
                            schema_error=str(exc),
                            error_type="schema_validation_error",
                            used_etag=used_etag,
                        )
                elif include_payload and isinstance(raw_data, dict):
                    sanitized_payload = raw_data

                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return self._build_evidence(
                    endpoint_category=endpoint_category,
                    endpoint_path=path,
                    status=200,
                    headers=last_headers,
                    elapsed_ms=elapsed_ms,
                    attempts=attempts,
                    schema_valid=True,
                    used_etag=used_etag,
                    sanitized_payload=sanitized_payload,
                )

            if resp.status_code in {403, 429}:
                remaining = _parse_int_header(last_headers, "x-ratelimit-remaining")
                retry_after = parse_retry_after_seconds(last_headers.get("retry-after"))
                if (
                    retry_after is not None
                    and retry_after <= self._max_retry_wait_seconds
                    and attempt < self._max_retries
                ):
                    self._sleep_fn(retry_after)
                    continue
                last_error_type = "rate_limited" if remaining == 0 else "forbidden_or_throttled"
                last_error_msg = f"HTTP {resp.status_code} (ratelimit_remaining={remaining})"
                break

            if resp.status_code == 404:
                last_error_type = "not_found"
                last_error_msg = "HTTP 404 Not Found"
                break

            if 500 <= resp.status_code < 600:
                last_error_type = "server_error"
                last_error_msg = f"HTTP {resp.status_code}"
                if attempt < self._max_retries:
                    self._sleep_fn(self._compute_wait_seconds(attempt, last_headers))
                    continue
                break

            last_error_type = "unexpected_http_status"
            last_error_msg = f"HTTP {resp.status_code}"
            break

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return self._build_evidence(
            endpoint_category=endpoint_category,
            endpoint_path=path,
            status=last_status,
            headers=last_headers,
            elapsed_ms=elapsed_ms,
            attempts=attempts,
            schema_valid=False,
            schema_error=last_error_msg,
            error_type=last_error_type,
            used_etag=used_etag,
        )

    def _build_evidence(
        self,
        *,
        endpoint_category: str,
        endpoint_path: str,
        status: int | None,
        headers: dict[str, str],
        elapsed_ms: float,
        attempts: int,
        schema_valid: bool,
        schema_error: str | None = None,
        error_type: str | None = None,
        used_etag: bool = False,
        sanitized_payload: dict[str, Any] | None = None,
    ) -> SmokeRequestEvidence:
        return SmokeRequestEvidence(
            endpoint_category=endpoint_category,
            endpoint_path=endpoint_path,
            http_status=status,
            api_version_header=headers.get("x-github-api-version"),
            etag=headers.get("etag"),
            last_modified=headers.get("last-modified"),
            ratelimit_limit=_parse_int_header(headers, "x-ratelimit-limit"),
            ratelimit_remaining=_parse_int_header(headers, "x-ratelimit-remaining"),
            ratelimit_reset=_parse_int_header(headers, "x-ratelimit-reset"),
            response_time_ms=round(elapsed_ms, 2),
            attempts=attempts,
            schema_valid=schema_valid,
            schema_error=schema_error,
            error_type=error_type,
            conditional_used_etag=used_etag,
            sanitized_payload=sanitized_payload,
        )
