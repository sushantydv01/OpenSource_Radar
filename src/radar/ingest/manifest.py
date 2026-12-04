"""Ingestion run manifest models and atomic latest_valid.json persistence."""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from radar.contracts.common import SCHEMA_VERSION


class RunStatus(StrEnum):
    """Canonical ingestion run lifecycle states."""

    PLANNED = "PLANNED"
    RUNNING = "RUNNING"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    VALIDATED = "VALIDATED"
    PUBLISHED = "PUBLISHED"


class QualityCheckOutcome(BaseModel):
    """Individual data-quality gate evaluation result."""

    model_config = ConfigDict(extra="forbid")

    check_name: str
    severity: str
    passed: bool
    details: str


class RunManifest(BaseModel):
    """Complete provenance, checksum, and quality manifest for an ingestion run."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    mode: str
    snapshot_date: str
    snapshot_type: str
    started_at_utc: datetime
    finished_at_utc: datetime | None = None
    trigger: str
    git_commit: str
    python_version: str = Field(default_factory=platform.python_version)
    schema_version: str = SCHEMA_VERSION
    package_universe_version: str = "48-pkg-phase1-v1"
    sources_requested: list[str]
    sources_completed: list[str] = Field(default_factory=list)
    sources_failed: list[str] = Field(default_factory=list)
    records_collected: dict[str, int] = Field(default_factory=dict)
    records_rejected: dict[str, int] = Field(default_factory=dict)
    raw_files_created: int = 0
    bronze_files_created: int = 0
    file_checksums: dict[str, str] = Field(default_factory=dict)
    total_api_requests: int = 0
    http_status_distribution: dict[str, int] = Field(default_factory=dict)
    rate_limit_observations: dict[str, dict[str, Any]] = Field(default_factory=dict)
    validation_results: list[QualityCheckOutcome] = Field(default_factory=list)
    status: RunStatus = RunStatus.PLANNED
    failure_reason: str | None = None
    peak_memory_mb: float | None = None


def get_git_commit_sha() -> str:
    """Return current HEAD commit SHA, or 'unknown' outside a git repository."""
    git_bin = shutil.which("git")
    if git_bin is None:
        return "unknown"
    try:
        return subprocess.check_output([git_bin, "rev-parse", "HEAD"], text=True).strip()  # noqa: S603
    except subprocess.SubprocessError:
        return "unknown"


def write_manifest_atomic(manifest: RunManifest, path: Path) -> None:
    """Persist a RunManifest JSON file atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(path)


def read_manifest(path: Path) -> RunManifest:
    """Load and validate a RunManifest JSON file."""
    return RunManifest.model_validate_json(path.read_text(encoding="utf-8"))


def write_latest_valid_pointer(
    *,
    pointer_path: Path,
    manifest: RunManifest,
    manifest_rel_path: str,
) -> None:
    """Atomically update latest_valid.json only after full run validation."""
    pointer_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = pointer_path.with_suffix(".json.tmp")
    payload = {
        "run_id": manifest.run_id,
        "mode": manifest.mode,
        "snapshot_date": manifest.snapshot_date,
        "snapshot_type": manifest.snapshot_type,
        "status": manifest.status.value,
        "manifest_path": manifest_rel_path,
        "updated_at_utc": (
            manifest.finished_at_utc.isoformat()
            if manifest.finished_at_utc is not None
            else manifest.started_at_utc.isoformat()
        ),
        "bronze_file_checksums": manifest.file_checksums,
    }
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(pointer_path)
