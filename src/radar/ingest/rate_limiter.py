"""Per-source rate limiter tracking pacing intervals and quota headers."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class RateLimitState:
    """Observed upstream rate-limit metadata for a source."""

    limit: int | None = None
    remaining: int | None = None
    reset_epoch: int | None = None


class SourceRateLimiter:
    """Simple per-source pacing and reset-window tracker."""

    def __init__(
        self,
        *,
        min_intervals: dict[str, float] | None = None,
        clock_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._min_intervals = dict(min_intervals or {})
        self._clock_fn = clock_fn
        self._sleep_fn = sleep_fn
        self._last_request_at: dict[str, float] = {}
        self._states: dict[str, RateLimitState] = {}

    def wait_if_needed(self, source: str) -> None:
        """Sleep only if minimum pacing interval for source has not elapsed."""
        min_interval = self._min_intervals.get(source, 0.0)
        if min_interval <= 0.0:
            self._last_request_at[source] = self._clock_fn()
            return
        now = self._clock_fn()
        last = self._last_request_at.get(source)
        if last is not None:
            elapsed = now - last
            if elapsed < min_interval:
                self._sleep_fn(min_interval - elapsed)
        self._last_request_at[source] = self._clock_fn()

    def record_headers(self, source: str, headers: dict[str, str]) -> RateLimitState:
        """Update and return rate-limit state from sanitized lowercase headers."""
        state = self._states.setdefault(source, RateLimitState())
        for hdr, attr in (
            ("x-ratelimit-limit", "limit"),
            ("x-ratelimit-remaining", "remaining"),
            ("x-ratelimit-reset", "reset_epoch"),
        ):
            raw = headers.get(hdr)
            if raw is not None:
                try:
                    setattr(state, attr, int(raw))
                except ValueError:
                    pass
        return state

    def snapshot(self) -> dict[str, dict[str, int | None]]:
        """Return serializable rate-limit observations per source."""
        return {
            src: {
                "limit": st.limit,
                "remaining": st.remaining,
                "reset_epoch": st.reset_epoch,
            }
            for src, st in self._states.items()
        }
