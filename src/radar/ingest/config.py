"""Configuration and execution-mode definitions for Phase 3.2 ingestion."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field


class ExecutionMode(StrEnum):
    """Supported ingestion execution modes (defaults to dry_run)."""

    DRY_RUN = "dry_run"
    LIMITED = "limited"
    FULL = "full"


class SourceId(StrEnum):
    """Approved upstream data sources."""

    GITHUB = "github"
    NPM = "npm"
    PYPI = "pypi"
    DEPS_DEV = "deps_dev"
    OSV = "osv"


ALL_SOURCES: tuple[SourceId, ...] = (
    SourceId.GITHUB,
    SourceId.NPM,
    SourceId.PYPI,
    SourceId.DEPS_DEV,
    SourceId.OSV,
)


class IngestConfig(BaseModel):
    """Bounded resource, retry, and storage configuration for ingestion runs."""

    model_config = ConfigDict(extra="forbid")

    mode: ExecutionMode = ExecutionMode.DRY_RUN
    sources: tuple[SourceId, ...] = ALL_SOURCES
    package_subset: tuple[str, ...] = ()
    limited_count: int = Field(default=5, ge=1, le=48)

    data_dir: Path = Path("data")
    universe_csv: Path = Path(
        "docs/research/phase-1/r4_package_registries/validated_package_universe.csv"
    )
    mapping_csv: Path = Path("docs/research/phase-1/r4_package_registries/repository_mapping.csv")

    connect_timeout_seconds: float = Field(default=10.0, gt=0.0, le=60.0)
    read_timeout_seconds: float = Field(default=30.0, gt=0.0, le=120.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    base_backoff_seconds: float = Field(default=0.5, ge=0.0, le=10.0)
    max_retry_wait_seconds: float = Field(default=15.0, gt=0.0, le=60.0)
    max_response_bytes: int = Field(default=60 * 1024 * 1024, gt=0)

    # Graph bounds per Phase 2 ADR-004
    deps_dev_max_depth: int = Field(default=2, ge=1, le=2)
    deps_dev_max_nodes: int = Field(default=2500, ge=1, le=2500)
    deps_dev_max_edges: int = Field(default=10000, ge=1, le=25000)

    # OSV batch bounds
    osv_batch_size: int = Field(default=24, ge=1, le=100)

    # Per-source request pacing (minimum interval seconds)
    github_min_interval_seconds: float = Field(default=0.1, ge=0.0)
    npm_min_interval_seconds: float = Field(default=0.05, ge=0.0)
    pypi_min_interval_seconds: float = Field(default=0.05, ge=0.0)
    deps_dev_min_interval_seconds: float = Field(default=0.05, ge=0.0)
    osv_min_interval_seconds: float = Field(default=0.05, ge=0.0)

    # Hardware-safe concurrency cap (M3 8 GB RAM)
    max_concurrency_per_source: int = Field(default=2, ge=1, le=4)

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def bronze_dir(self) -> Path:
        return self.data_dir / "bronze"

    @property
    def staging_dir(self) -> Path:
        return self.data_dir / "staging"

    @property
    def manifests_dir(self) -> Path:
        return self.data_dir / "manifests"

    @property
    def etag_cache_path(self) -> Path:
        return self.data_dir / "manifests" / "etag_cache.json"
