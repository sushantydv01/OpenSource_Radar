"""Reusable, bounded, provenance-aware HTTP client for Phase 3.2 ingestion."""

from __future__ import annotations

import json
import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from urllib.parse import urlsplit

import httpx

from radar.ingest.cache import ETagCache
from radar.ingest.config import IngestConfig
from radar.ingest.provenance import compute_sha256_bytes, redact_url, sanitize_headers
from radar.ingest.rate_limiter import SourceRateLimiter
from radar.ingest.retry import compute_backoff_seconds, should_retry_status

logger = logging.getLogger("radar.ingest.http")

USER_AGENT = "OpenSource-Radar-Ingest/0.1.0"
GITHUB_API_HOST = "api.github.com"


class HttpOutcome(StrEnum):
    """Canonical HTTP outcome classification."""

    SUCCESS = "SUCCESS"
    NOT_MODIFIED = "NOT_MODIFIED"
    NOT_FOUND = "NOT_FOUND"
    RATE_LIMITED = "RATE_LIMITED"
    RETRYABLE_ERROR = "RETRYABLE_ERROR"
    PERMANENT_ERROR = "PERMANENT_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True)
class HttpFetchResult:
    """Structured result of one bounded HTTP request lifecycle."""

    source: str
    endpoint_category: str
    entity_id: str
    source_url: str
    outcome: HttpOutcome
    http_status: int | None
    attempts: int
    started_at_utc: datetime
    finished_at_utc: datetime
    latency_ms: float
    headers: dict[str, str]
    etag: str | None
    last_modified: str | None
    payload_sha256: str | None
    raw_bytes: bytes | None
    json_data: Any | None
    error_message: str | None = None
    reused_cache_sha256: str | None = None
    reused_cache_raw_path: str | None = None


def _is_json_content_type(content_type: str | None) -> bool:
    if not content_type:
        return True
    lowered = content_type.split(";", 1)[0].strip().lower()
    return lowered in {"application/json", "text/json", "text/plain"} or lowered.endswith("+json")


class IngestHttpClient:
    """Bounded HTTP client with retries, rate limiting, ETag caching, and size caps."""

    def __init__(
        self,
        *,
        config: IngestConfig,
        github_token: str | None = None,
        etag_cache: ETagCache | None = None,
        rate_limiter: SourceRateLimiter | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> None:
        self._config = config
        self._github_token = github_token
        self._etag_cache = etag_cache if etag_cache is not None else ETagCache()
        self._rate_limiter = (
            rate_limiter
            if rate_limiter is not None
            else SourceRateLimiter(
                min_intervals={
                    "github": config.github_min_interval_seconds,
                    "npm": config.npm_min_interval_seconds,
                    "pypi": config.pypi_min_interval_seconds,
                    "deps_dev": config.deps_dev_min_interval_seconds,
                    "osv": config.osv_min_interval_seconds,
                },
                sleep_fn=sleep_fn,
            )
        )
        self._sleep_fn = sleep_fn
        self._rng = rng
        timeout = httpx.Timeout(
            connect=config.connect_timeout_seconds,
            read=config.read_timeout_seconds,
            write=config.connect_timeout_seconds,
            pool=config.connect_timeout_seconds,
        )
        self._client = httpx.Client(
            timeout=timeout,
            transport=transport,
            follow_redirects=True,
        )
        self._status_counts: dict[str, int] = {}
        self._total_requests = 0
        # Prevent httpx from logging full query strings at INFO level
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)

    def close(self) -> None:
        """Close the underlying HTTPX client."""
        self._client.close()

    def __enter__(self) -> IngestHttpClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def total_requests(self) -> int:
        return self._total_requests

    @property
    def status_counts(self) -> dict[str, int]:
        return dict(self._status_counts)

    @property
    def rate_limiter(self) -> SourceRateLimiter:
        return self._rate_limiter

    def _build_headers(
        self,
        *,
        source: str,
        url: str,
        use_cache: bool,
        extra_headers: dict[str, str] | None = None,
    ) -> dict[str, str]:
        headers: dict[str, str] = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        host = (urlsplit(url).hostname or "").lower()
        if source == "github" and host == GITHUB_API_HOST:
            headers["Accept"] = "application/vnd.github+json"
            headers["X-GitHub-Api-Version"] = "2022-11-28"
            if self._github_token:
                headers["Authorization"] = f"Bearer {self._github_token}"

        if use_cache:
            cached = self._etag_cache.get(url)
            if cached is not None:
                if cached.etag:
                    headers["If-None-Match"] = cached.etag
                if cached.last_modified:
                    headers["If-Modified-Since"] = cached.last_modified

        if extra_headers:
            for k, v in extra_headers.items():
                if k.lower() not in {"authorization", "cookie"}:
                    headers[k] = v
        return headers

    def request(
        self,
        *,
        method: str = "GET",
        source: str,
        endpoint_category: str,
        entity_id: str,
        url: str,
        json_body: Any | None = None,
        use_cache: bool = True,
        max_response_bytes: int | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> HttpFetchResult:
        """Execute a bounded HTTP request and return a classified HttpFetchResult."""
        started = datetime.now(UTC)
        t0 = time.perf_counter()
        redacted = redact_url(url)
        size_limit = max_response_bytes or self._config.max_response_bytes
        attempts = 0
        last_status: int | None = None
        last_headers: dict[str, str] = {}
        last_error: str | None = None
        last_outcome = HttpOutcome.RETRYABLE_ERROR

        for attempt in range(self._config.max_retries + 1):
            attempts = attempt + 1
            self._rate_limiter.wait_if_needed(source)
            req_headers = self._build_headers(
                source=source,
                url=url,
                use_cache=use_cache and method.upper() == "GET",
                extra_headers=extra_headers,
            )
            try:
                self._total_requests += 1
                resp = self._client.request(
                    method=method.upper(),
                    url=url,
                    headers=req_headers,
                    json=json_body,
                )
            except httpx.TimeoutException as exc:
                last_outcome = HttpOutcome.RETRYABLE_ERROR
                last_error = f"Timeout: {exc}"
                self._bump_status("TIMEOUT")
                if attempt < self._config.max_retries:
                    delay = compute_backoff_seconds(
                        attempt=attempt,
                        base_backoff_seconds=self._config.base_backoff_seconds,
                        max_retry_wait_seconds=self._config.max_retry_wait_seconds,
                        rng=self._rng,
                    )
                    self._sleep_fn(delay)
                    continue
                break
            except httpx.RequestError as exc:
                last_outcome = HttpOutcome.RETRYABLE_ERROR
                last_error = f"Network error: {exc}"
                self._bump_status("NETWORK_ERROR")
                if attempt < self._config.max_retries:
                    delay = compute_backoff_seconds(
                        attempt=attempt,
                        base_backoff_seconds=self._config.base_backoff_seconds,
                        max_retry_wait_seconds=self._config.max_retry_wait_seconds,
                        rng=self._rng,
                    )
                    self._sleep_fn(delay)
                    continue
                break

            last_status = resp.status_code
            self._bump_status(str(resp.status_code))
            last_headers = sanitize_headers(resp.headers)
            self._rate_limiter.record_headers(source, last_headers)

            if resp.status_code == 304:
                cached = self._etag_cache.get(url)
                finished = datetime.now(UTC)
                latency = round((time.perf_counter() - t0) * 1000.0, 2)
                logger.info(
                    "source=%s category=%s entity=%s url=%s attempt=%d status=304 "
                    "outcome=NOT_MODIFIED latency_ms=%.2f",
                    source,
                    endpoint_category,
                    entity_id,
                    redacted,
                    attempts,
                    latency,
                )
                return HttpFetchResult(
                    source=source,
                    endpoint_category=endpoint_category,
                    entity_id=entity_id,
                    source_url=redacted,
                    outcome=HttpOutcome.NOT_MODIFIED,
                    http_status=304,
                    attempts=attempts,
                    started_at_utc=started,
                    finished_at_utc=finished,
                    latency_ms=latency,
                    headers=last_headers,
                    etag=last_headers.get("etag") or (cached.etag if cached else None),
                    last_modified=last_headers.get("last-modified")
                    or (cached.last_modified if cached else None),
                    payload_sha256=cached.payload_sha256 if cached else None,
                    raw_bytes=None,
                    json_data=None,
                    reused_cache_sha256=cached.payload_sha256 if cached else None,
                    reused_cache_raw_path=cached.raw_path if cached else None,
                )

            if resp.status_code == 200:
                raw = resp.content
                if len(raw) > size_limit:
                    last_outcome = HttpOutcome.INVALID_RESPONSE
                    last_error = f"Response size {len(raw)} exceeds limit {size_limit}"
                    break
                if not _is_json_content_type(last_headers.get("content-type")):
                    last_outcome = HttpOutcome.INVALID_RESPONSE
                    last_error = f"Unexpected content-type: {last_headers.get('content-type')}"
                    break
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    last_outcome = HttpOutcome.INVALID_RESPONSE
                    last_error = f"Invalid JSON payload: {exc}"
                    break

                sha = compute_sha256_bytes(raw)
                finished = datetime.now(UTC)
                latency = round((time.perf_counter() - t0) * 1000.0, 2)
                logger.info(
                    "source=%s category=%s entity=%s url=%s attempt=%d status=200 "
                    "outcome=SUCCESS latency_ms=%.2f bytes=%d",
                    source,
                    endpoint_category,
                    entity_id,
                    redacted,
                    attempts,
                    latency,
                    len(raw),
                )
                return HttpFetchResult(
                    source=source,
                    endpoint_category=endpoint_category,
                    entity_id=entity_id,
                    source_url=redacted,
                    outcome=HttpOutcome.SUCCESS,
                    http_status=200,
                    attempts=attempts,
                    started_at_utc=started,
                    finished_at_utc=finished,
                    latency_ms=latency,
                    headers=last_headers,
                    etag=last_headers.get("etag"),
                    last_modified=last_headers.get("last-modified"),
                    payload_sha256=sha,
                    raw_bytes=raw,
                    json_data=parsed,
                )

            if resp.status_code == 404:
                last_outcome = HttpOutcome.NOT_FOUND
                last_error = "HTTP 404 Not Found"
                break

            if resp.status_code in {403, 429}:
                remaining = last_headers.get("x-ratelimit-remaining")
                retry_after = last_headers.get("retry-after")
                if (
                    resp.status_code == 429 or retry_after is not None
                ) and attempt < self._config.max_retries:
                    delay = compute_backoff_seconds(
                        attempt=attempt,
                        base_backoff_seconds=self._config.base_backoff_seconds,
                        max_retry_wait_seconds=self._config.max_retry_wait_seconds,
                        retry_after_header=retry_after,
                        rng=self._rng,
                    )
                    if delay <= self._config.max_retry_wait_seconds:
                        self._sleep_fn(delay)
                        continue
                last_outcome = (
                    HttpOutcome.RATE_LIMITED
                    if (resp.status_code == 429 or remaining == "0")
                    else HttpOutcome.PERMANENT_ERROR
                )
                last_error = f"HTTP {resp.status_code} (remaining={remaining})"
                break

            if should_retry_status(resp.status_code):
                last_outcome = HttpOutcome.RETRYABLE_ERROR
                last_error = f"HTTP {resp.status_code}"
                if attempt < self._config.max_retries:
                    delay = compute_backoff_seconds(
                        attempt=attempt,
                        base_backoff_seconds=self._config.base_backoff_seconds,
                        max_retry_wait_seconds=self._config.max_retry_wait_seconds,
                        retry_after_header=last_headers.get("retry-after"),
                        rng=self._rng,
                    )
                    self._sleep_fn(delay)
                    continue
                break

            last_outcome = HttpOutcome.PERMANENT_ERROR
            last_error = f"HTTP {resp.status_code}"
            break

        finished = datetime.now(UTC)
        latency = round((time.perf_counter() - t0) * 1000.0, 2)
        logger.warning(
            "source=%s category=%s entity=%s url=%s attempts=%d status=%s "
            "outcome=%s latency_ms=%.2f error=%s",
            source,
            endpoint_category,
            entity_id,
            redacted,
            attempts,
            last_status,
            last_outcome.value,
            latency,
            last_error,
        )
        return HttpFetchResult(
            source=source,
            endpoint_category=endpoint_category,
            entity_id=entity_id,
            source_url=redacted,
            outcome=last_outcome,
            http_status=last_status,
            attempts=attempts,
            started_at_utc=started,
            finished_at_utc=finished,
            latency_ms=latency,
            headers=last_headers,
            etag=last_headers.get("etag"),
            last_modified=last_headers.get("last-modified"),
            payload_sha256=None,
            raw_bytes=None,
            json_data=None,
            error_message=last_error,
        )

    def _bump_status(self, key: str) -> None:
        self._status_counts[key] = self._status_counts.get(key, 0) + 1
