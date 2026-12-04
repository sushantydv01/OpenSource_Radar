"""Persistent conditional-request ETag / Last-Modified cache."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class CachedResourceState:
    """Last-known-valid HTTP validator and Raw reference for a URL."""

    etag: str | None
    last_modified: str | None
    payload_sha256: str
    raw_path: str
    captured_at_utc: str


class ETagCache:
    """JSON-backed cache mapping source URLs to last valid validators and Raw paths."""

    def __init__(self, cache_path: Path | None = None) -> None:
        self._cache_path = cache_path
        self._entries: dict[str, CachedResourceState] = {}
        if cache_path is not None and cache_path.exists():
            self.load()

    def load(self) -> None:
        """Load cache entries from disk if present."""
        if self._cache_path is None or not self._cache_path.exists():
            return
        raw = json.loads(self._cache_path.read_text(encoding="utf-8"))
        entries = raw.get("entries", {})
        self._entries = {
            url: CachedResourceState(**vals)
            for url, vals in entries.items()
            if isinstance(vals, dict) and "payload_sha256" in vals and "raw_path" in vals
        }

    def save(self) -> None:
        """Persist cache entries atomically to disk."""
        if self._cache_path is None:
            return
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._cache_path.with_suffix(".tmp")
        payload = {"entries": {url: asdict(st) for url, st in sorted(self._entries.items())}}
        tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(self._cache_path)

    def get(self, url: str) -> CachedResourceState | None:
        """Return cached validator state for URL if available."""
        return self._entries.get(url)

    def put(self, url: str, state: CachedResourceState) -> None:
        """Store or update validator state for URL."""
        self._entries[url] = state

    def __len__(self) -> int:
        return len(self._entries)
