"""Reader and integrity verifier for immutable Raw artifacts."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from radar.ingest.provenance import compute_sha256_bytes


def verify_and_read_raw_gz(gz_path: Path, expected_sha256: str | None = None) -> Any:
    """Decompress a Raw .json.gz artifact, verify SHA-256, and parse JSON."""
    raw_bytes = gzip.decompress(gz_path.read_bytes())
    if expected_sha256 is not None:
        actual = compute_sha256_bytes(raw_bytes)
        if actual != expected_sha256:
            raise ValueError(
                f"Corrupted Raw payload {gz_path}: expected sha256={expected_sha256}, got {actual}"
            )
    return json.loads(raw_bytes.decode("utf-8"))


def read_meta_sidecar(meta_path: Path) -> dict[str, Any]:
    """Read a Raw .meta.json sidecar file."""
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {meta_path}")
    return data
