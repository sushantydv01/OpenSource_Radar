"""Bounded exponential backoff with jitter and Retry-After parsing."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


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


def should_retry_status(status_code: int) -> bool:
    """Return True only for transient HTTP status codes."""
    return status_code in RETRYABLE_STATUS_CODES


def compute_backoff_seconds(
    *,
    attempt: int,
    base_backoff_seconds: float,
    max_retry_wait_seconds: float,
    retry_after_header: str | None = None,
    jitter_fraction: float = 0.2,
    rng: random.Random | None = None,
) -> float:
    """Compute bounded wait duration honoring Retry-After or jittered exponential backoff."""
    retry_after = parse_retry_after_seconds(retry_after_header)
    if retry_after is not None:
        return min(retry_after, max_retry_wait_seconds)

    raw_delay = float(base_backoff_seconds * (2**attempt))
    if jitter_fraction > 0.0 and raw_delay > 0.0:
        rand_val = rng.random() if rng is not None else random.random()  # noqa: S311
        jitter = raw_delay * jitter_fraction * rand_val
        raw_delay += jitter
    return min(raw_delay, max_retry_wait_seconds)
