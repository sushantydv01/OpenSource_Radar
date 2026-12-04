"""Data-quality validation gates for Raw and Bronze ingestion outputs."""

from __future__ import annotations

from pathlib import Path

import pyarrow.parquet as pq

from radar.ingest.bronze.writer import BronzeWriteArtifact
from radar.ingest.config import ExecutionMode
from radar.ingest.manifest import QualityCheckOutcome
from radar.ingest.provenance import compute_sha256_bytes
from radar.ingest.registry import CollectionPlan
from radar.warehouse.duckdb_config import create_bounded_connection


def run_bronze_quality_gates(
    *,
    plan: CollectionPlan,
    bronze_artifacts: list[BronzeWriteArtifact],
    raw_observation_count: int,
    sources_requested: list[str],
    sources_failed: list[str],
) -> tuple[list[QualityCheckOutcome], dict[str, str], bool]:
    """Run all Bronze data-quality gates and return (outcomes, checksums, passed_critical)."""
    outcomes: list[QualityCheckOutcome] = []
    checksums: dict[str, str] = {}
    by_ds = {a.dataset: a for a in bronze_artifacts}

    # 1. Parquet readability & SHA-256 checksums
    unreadable: list[str] = []
    conn = create_bounded_connection()
    try:
        for art in bronze_artifacts:
            if not art.file_path.exists():
                unreadable.append(art.dataset)
                continue
            checksums[art.dataset] = compute_sha256_bytes(art.file_path.read_bytes())
            try:
                cnt = conn.execute(
                    "SELECT COUNT(*) FROM read_parquet(?)",
                    [art.file_path.as_posix()],
                ).fetchone()
                if cnt is None or int(cnt[0]) != art.row_count:
                    unreadable.append(art.dataset)
            except Exception:
                unreadable.append(art.dataset)
    finally:
        conn.close()

    outcomes.append(
        QualityCheckOutcome(
            check_name="bronze_parquet_readability_and_checksums",
            severity="CRITICAL",
            passed=len(unreadable) == 0 and len(bronze_artifacts) == 8,
            details=(
                "All 8 Bronze ZSTD Parquet files readable with verified checksums"
                if not unreadable and len(bronze_artifacts) == 8
                else f"Unreadable or missing datasets: {unreadable}"
            ),
        )
    )

    # 2. Raw / Bronze observation reconciliation
    obs_art = by_ds.get("bronze_source_observation")
    obs_count = obs_art.row_count if obs_art else -1
    outcomes.append(
        QualityCheckOutcome(
            check_name="raw_bronze_observation_reconciliation",
            severity="CRITICAL",
            passed=obs_count == raw_observation_count,
            details=f"raw_observations={raw_observation_count}, bronze_observations={obs_count}",
        )
    )

    # 3. Package universe & duplicate detection
    pkg_art = by_ds.get("bronze_package")
    pkg_rows = pq.read_table(pkg_art.file_path).to_pylist() if pkg_art else []
    pkg_keys = [(r["ecosystem"], r["canonical_name"]) for r in pkg_rows]
    dup_pkgs = len(pkg_keys) - len(set(pkg_keys))
    npm_cnt = sum(1 for eco, _ in pkg_keys if eco == "npm")
    pypi_cnt = sum(1 for eco, _ in pkg_keys if eco == "pypi")

    if plan.mode == ExecutionMode.FULL and (
        "npm" in sources_requested and "pypi" in sources_requested
    ):
        expected_ok = len(pkg_rows) == 48 and npm_cnt == 24 and pypi_cnt == 24 and dup_pkgs == 0
        severity = "CRITICAL"
    else:
        expected_ok = dup_pkgs == 0
        severity = "CRITICAL" if dup_pkgs > 0 else "INFO"

    outcomes.append(
        QualityCheckOutcome(
            check_name="package_universe_and_duplicate_check",
            severity=severity,
            passed=expected_ok,
            details=f"total={len(pkg_rows)}, npm={npm_cnt}, pypi={pypi_cnt}, duplicates={dup_pkgs}",
        )
    )

    # 4. PyPI downloads sentinel (-1) rejection check
    bad_downloads = [
        r["canonical_name"]
        for r in pkg_rows
        if r.get("downloads_value") is not None and int(r["downloads_value"]) < 0
    ]
    outcomes.append(
        QualityCheckOutcome(
            check_name="missing_value_and_sentinel_preservation",
            severity="CRITICAL",
            passed=len(bad_downloads) == 0,
            details=(
                "Zero negative download sentinels stored"
                if not bad_downloads
                else f"Invalid negative downloads_value for: {bad_downloads}"
            ),
        )
    )

    # 5. Repository duplicate detection
    repo_art = by_ds.get("bronze_repository")
    repo_rows = pq.read_table(repo_art.file_path).to_pylist() if repo_art else []
    repo_keys = [str(r["mapped_owner_repo"]).lower() for r in repo_rows]
    dup_repos = len(repo_keys) - len(set(repo_keys))
    outcomes.append(
        QualityCheckOutcome(
            check_name="repository_duplicate_check",
            severity="CRITICAL",
            passed=dup_repos == 0,
            details=f"repos={len(repo_rows)}, duplicates={dup_repos}",
        )
    )

    # 6. Source failure isolation check
    outcomes.append(
        QualityCheckOutcome(
            check_name="source_completion_status",
            severity="CRITICAL" if len(sources_failed) == len(sources_requested) else "WARN",
            passed=len(sources_failed) == 0,
            details=(
                "All requested sources completed"
                if not sources_failed
                else f"Failed sources: {sources_failed}"
            ),
        )
    )

    passed_critical = all(o.passed for o in outcomes if o.severity == "CRITICAL")
    return outcomes, checksums, passed_critical


def verify_manifest_checksums(
    bronze_dir: Path, snapshot_date: str, checksums: dict[str, str]
) -> list[str]:
    """Recompute SHA-256 for each Bronze Parquet dataset and return any mismatches."""
    mismatches: list[str] = []
    for dataset, expected in checksums.items():
        fpath = bronze_dir / dataset / f"snapshot_date={snapshot_date}" / "part-000.parquet"
        if not fpath.exists():
            mismatches.append(f"{dataset}: missing file {fpath}")
            continue
        actual = compute_sha256_bytes(fpath.read_bytes())
        if actual != expected:
            mismatches.append(f"{dataset}: expected={expected} actual={actual}")
    return mismatches
