"""Tests validating the Phase 1 48-package universe and repository mapping CSVs."""

from __future__ import annotations

from pathlib import Path

from radar.ingest.universe_validator import validate_universe_and_mapping

REPO_ROOT = Path(__file__).resolve().parents[2]
UNIVERSE_CSV = (
    REPO_ROOT / "docs/research/phase-1/r4_package_registries/validated_package_universe.csv"
)
MAPPING_CSV = REPO_ROOT / "docs/research/phase-1/r4_package_registries/repository_mapping.csv"


def test_48_package_universe_and_mapping_consistency() -> None:
    report = validate_universe_and_mapping(UNIVERSE_CSV, MAPPING_CSV)

    assert report.is_valid, f"Validation errors: {report.errors}"
    assert report.total_rows == 51
    assert report.approved_count == 48
    assert report.excluded_count == 3
    assert report.npm_approved_count == 24
    assert report.pypi_approved_count == 24
    assert report.monorepo_count == 10
