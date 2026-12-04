"""Provenance, hashing, header sanitization, and snapshot classification helpers."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from enum import StrEnum
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from radar.contracts.common import SCHEMA_VERSION, ProvenanceEnvelope

SENSITIVE_HEADERS: frozenset[str] = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "x-github-token",
        "x-api-key",
    }
)


class SnapshotType(StrEnum):
    """Temporal classification for every observed snapshot."""

    SOURCE_HISTORICAL = "SOURCE_HISTORICAL"
    T0_BASELINE = "T0_BASELINE"
    FORWARD_SNAPSHOT = "FORWARD_SNAPSHOT"


def compute_sha256_bytes(payload: bytes) -> str:
    """Return lowercase 64-char SHA-256 hex digest."""
    return hashlib.sha256(payload).hexdigest()


def compute_entity_hash(source: str, endpoint_category: str, natural_key: str) -> str:
    """Compute deterministic 64-char entity hash for Raw file naming."""
    preimage = f"{source}|{endpoint_category}|{natural_key}"
    return hashlib.sha256(preimage.encode("utf-8")).hexdigest()


def sanitize_headers(headers: dict[str, str] | object) -> dict[str, str]:
    """Strip sensitive headers and normalize header names to lowercase."""
    items = headers.items() if hasattr(headers, "items") else ()
    return {str(k).lower(): str(v) for k, v in items if str(k).lower() not in SENSITIVE_HEADERS}


def redact_url(url: str) -> str:
    """Strip query strings and credentials from URLs before logging."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    netloc = f"{host}:{parts.port}" if parts.port else host
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


def build_provenance_envelope(
    *,
    source_url: str,
    fetched_at_utc: datetime,
    http_status: int,
    etag: str | None,
    payload_sha256: str,
    pipeline_run_id: UUID,
    schema_version: str = SCHEMA_VERSION,
) -> ProvenanceEnvelope:
    """Construct a validated 7-column provenance envelope."""
    utc_ts = (
        fetched_at_utc.replace(tzinfo=UTC)
        if fetched_at_utc.tzinfo is None
        else fetched_at_utc.astimezone(UTC)
    )
    return ProvenanceEnvelope(
        source_url=source_url,
        fetched_at_utc=utc_ts,
        http_status=http_status,
        etag=etag,
        payload_sha256=payload_sha256,
        pipeline_run_id=pipeline_run_id,
        schema_version=schema_version,
    )
