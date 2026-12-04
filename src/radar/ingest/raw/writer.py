"""Immutable Raw source-capture writer (gzipped JSON + .meta.json sidecar)."""

from __future__ import annotations

import gzip
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from radar.contracts.common import SCHEMA_VERSION
from radar.ingest.http_client import HttpOutcome
from radar.ingest.provenance import compute_entity_hash, compute_sha256_bytes
from radar.ingest.sources.base import SourceObservation


@dataclass(frozen=True)
class RawArtifactRecord:
    """Metadata sidecar recorded for every Raw observation."""

    source: str
    endpoint_category: str
    entity_id: str
    entity_hash: str
    observation_date: str
    captured_at_utc: str
    pipeline_run_id: str
    source_url: str
    http_status: int | None
    outcome: str
    etag: str | None
    last_modified: str | None
    payload_sha256: str | None
    raw_file_path: str | None
    meta_file_path: str
    reused_from_sha256: str | None
    reused_from_raw_path: str | None
    compressed_bytes: int
    uncompressed_bytes: int
    schema_version: str


class RawWriter:
    """Write immutable gzipped JSON payloads and sidecar metadata into staging or raw root."""

    def __init__(self, *, raw_root: Path, run_id: UUID, observation_date: str) -> None:
        self._raw_root = raw_root
        self._run_id = str(run_id)
        self._observation_date = observation_date

    def write_observation(self, obs: SourceObservation) -> RawArtifactRecord:
        """Persist one SourceObservation immutably without overwriting prior captures."""
        fetch = obs.fetch_result
        entity_hash = compute_entity_hash(obs.source, obs.endpoint_category, obs.entity_id)
        part_dir = (
            self._raw_root
            / obs.source
            / f"observation_date={self._observation_date}"
            / f"run_id={self._run_id}"
        )
        part_dir.mkdir(parents=True, exist_ok=True)

        meta_path = part_dir / f"{entity_hash}.meta.json"
        gz_path = part_dir / f"{entity_hash}.json.gz"
        captured_iso = fetch.finished_at_utc.astimezone(UTC).isoformat()

        raw_rel_path: str | None = None
        compressed_size = 0
        uncompressed_size = 0
        payload_sha = fetch.payload_sha256

        if fetch.outcome == HttpOutcome.SUCCESS and fetch.raw_bytes is not None:
            actual_sha = compute_sha256_bytes(fetch.raw_bytes)
            if payload_sha and actual_sha != payload_sha:
                raise ValueError(
                    f"SHA-256 mismatch before Raw write for {obs.entity_id}: "
                    f"{actual_sha} != {payload_sha}"
                )
            payload_sha = actual_sha
            uncompressed_size = len(fetch.raw_bytes)

            if not gz_path.exists():
                gz_bytes = gzip.compress(fetch.raw_bytes, compresslevel=6, mtime=0)
                tmp_gz = gz_path.with_suffix(".gz.tmp")
                tmp_gz.write_bytes(gz_bytes)
                tmp_gz.replace(gz_path)
                compressed_size = len(gz_bytes)
            else:
                compressed_size = gz_path.stat().st_size
            raw_rel_path = gz_path.relative_to(self._raw_root).as_posix()

        record = RawArtifactRecord(
            source=obs.source,
            endpoint_category=obs.endpoint_category,
            entity_id=obs.entity_id,
            entity_hash=entity_hash,
            observation_date=self._observation_date,
            captured_at_utc=captured_iso,
            pipeline_run_id=self._run_id,
            source_url=fetch.source_url,
            http_status=fetch.http_status,
            outcome=fetch.outcome.value,
            etag=fetch.etag,
            last_modified=fetch.last_modified,
            payload_sha256=payload_sha,
            raw_file_path=raw_rel_path,
            meta_file_path=meta_path.relative_to(self._raw_root).as_posix(),
            reused_from_sha256=fetch.reused_cache_sha256,
            reused_from_raw_path=fetch.reused_cache_raw_path,
            compressed_bytes=compressed_size,
            uncompressed_bytes=uncompressed_size,
            schema_version=SCHEMA_VERSION,
        )

        if not meta_path.exists():
            tmp_meta = meta_path.with_suffix(".meta.tmp")
            tmp_meta.write_text(json.dumps(asdict(record), indent=2) + "\n", encoding="utf-8")
            tmp_meta.replace(meta_path)

        return record


def current_observation_date_utc() -> str:
    """Return current UTC calendar date formatted as YYYY-MM-DD."""
    return datetime.now(UTC).strftime("%Y-%m-%d")
