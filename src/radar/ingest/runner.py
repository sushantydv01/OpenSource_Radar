"""Staged, atomic Phase 3.2 ingestion runner."""

from __future__ import annotations

import os
import resource
import shutil
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

from radar.ingest.bronze import normalize_to_bronze_tables, write_bronze_tables
from radar.ingest.cache import CachedResourceState, ETagCache
from radar.ingest.config import ExecutionMode, IngestConfig, SourceId
from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.manifest import (
    RunManifest,
    RunStatus,
    get_git_commit_sha,
    write_latest_valid_pointer,
    write_manifest_atomic,
)
from radar.ingest.provenance import SnapshotType
from radar.ingest.raw import RawArtifactRecord, RawWriter, current_observation_date_utc
from radar.ingest.registry import CollectionPlan, build_collection_plan
from radar.ingest.sources import (
    DepsDevConnector,
    GitHubConnector,
    NpmConnector,
    OsvConnector,
    PypiConnector,
    SourceConnector,
    SourceObservation,
)
from radar.ingest.validation import run_bronze_quality_gates


def _peak_rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports ru_maxrss in bytes; Linux reports in kilobytes
    if os.uname().sysname == "Darwin":
        return round(usage / (1024.0 * 1024.0), 2)
    return round(usage / 1024.0, 2)


def _promote_tree(src_root: Path, dst_root: Path) -> None:
    """Promote files from staging into target root without deleting earlier dates."""
    if not src_root.exists():
        return
    for src_file in src_root.rglob("*"):
        if src_file.is_dir():
            continue
        rel = src_file.relative_to(src_root)
        dst_file = dst_root / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_dst = dst_file.with_name(dst_file.name + ".promote.tmp")
        shutil.copy2(src_file, tmp_dst)
        tmp_dst.replace(dst_file)


def run_ingestion(
    config: IngestConfig,
    *,
    trigger: str = "cli",
    github_token: str | None = None,
    transport: httpx.BaseTransport | None = None,
    observation_date: str | None = None,
) -> tuple[CollectionPlan, RunManifest]:
    """Execute dry-run, limited-run, or full-run ingestion with atomic promotion."""
    plan = build_collection_plan(config)
    run_uuid = uuid4()
    run_id = str(run_uuid)
    obs_date = observation_date or current_observation_date_utc()
    started = datetime.now(UTC)

    latest_pointer = config.manifests_dir / "latest_valid.json"
    snapshot_type = (
        SnapshotType.FORWARD_SNAPSHOT if latest_pointer.exists() else SnapshotType.T0_BASELINE
    )

    manifest = RunManifest(
        run_id=run_id,
        mode=config.mode.value,
        snapshot_date=obs_date,
        snapshot_type=snapshot_type.value,
        started_at_utc=started,
        trigger=trigger,
        git_commit=get_git_commit_sha(),
        sources_requested=[s.value for s in config.sources],
        status=RunStatus.PLANNED,
    )

    if config.mode == ExecutionMode.DRY_RUN:
        manifest.finished_at_utc = datetime.now(UTC)
        manifest.peak_memory_mb = _peak_rss_mb()
        return plan, manifest

    run_manifest_path = config.manifests_dir / "runs" / f"{run_id}.json"
    staging_run_dir = config.staging_dir / run_id
    staging_raw_dir = staging_run_dir / "raw"
    staging_bronze_dir = staging_run_dir / "bronze"
    staging_raw_dir.mkdir(parents=True, exist_ok=True)
    staging_bronze_dir.mkdir(parents=True, exist_ok=True)

    manifest.status = RunStatus.RUNNING
    write_manifest_atomic(manifest, run_manifest_path)

    etag_cache = ETagCache(config.etag_cache_path)
    raw_writer = RawWriter(raw_root=staging_raw_dir, run_id=run_uuid, observation_date=obs_date)
    observations_with_raw: list[tuple[SourceObservation, RawArtifactRecord]] = []

    token = github_token if github_token is not None else (os.environ.get("GITHUB_TOKEN") or None)

    connectors: dict[SourceId, SourceConnector] = {
        SourceId.GITHUB: GitHubConnector(),
        SourceId.NPM: NpmConnector(),
        SourceId.PYPI: PypiConnector(),
        SourceId.DEPS_DEV: DepsDevConnector(
            max_depth=config.deps_dev_max_depth,
            max_nodes=config.deps_dev_max_nodes,
            max_edges=config.deps_dev_max_edges,
        ),
        SourceId.OSV: OsvConnector(batch_size=config.osv_batch_size),
    }

    raw_files_created = 0
    with IngestHttpClient(
        config=config,
        github_token=token,
        etag_cache=etag_cache,
        transport=transport,
    ) as client:
        for src_id in config.sources:
            connector = connectors[src_id]
            try:
                batch = connector.collect(client=client, targets=plan.targets)
                manifest.records_collected[src_id.value] = batch.success_count
                manifest.records_rejected[src_id.value] = batch.failed_count
                if batch.failed_count > 0 and batch.success_count == 0:
                    manifest.sources_failed.append(src_id.value)
                else:
                    manifest.sources_completed.append(src_id.value)

                for obs in batch.observations:
                    raw_rec = raw_writer.write_observation(obs)
                    observations_with_raw.append((obs, raw_rec))
                    if raw_rec.raw_file_path is not None:
                        raw_files_created += 1
                        if (
                            obs.fetch_result.outcome == HttpOutcome.SUCCESS
                            and raw_rec.payload_sha256
                        ):
                            etag_cache.put(
                                obs.fetch_result.source_url,
                                CachedResourceState(
                                    etag=raw_rec.etag,
                                    last_modified=raw_rec.last_modified,
                                    payload_sha256=raw_rec.payload_sha256,
                                    raw_path=raw_rec.raw_file_path,
                                    captured_at_utc=raw_rec.captured_at_utc,
                                ),
                            )
            except Exception as exc:
                manifest.sources_failed.append(src_id.value)
                manifest.records_collected[src_id.value] = 0
                manifest.records_rejected[src_id.value] = len(plan.targets)
                manifest.failure_reason = f"Connector {src_id.value} crashed: {exc}"

        manifest.total_api_requests = client.total_requests
        manifest.http_status_distribution = client.status_counts
        manifest.rate_limit_observations = client.rate_limiter.snapshot()

    targets_by_key = {(t.ecosystem, t.canonical_name): t for t in plan.targets}
    bronze_tables = normalize_to_bronze_tables(
        observations_with_raw=observations_with_raw,
        targets_by_key=targets_by_key,
        run_id=run_uuid,
        snapshot_type=snapshot_type,
    )
    bronze_artifacts = write_bronze_tables(
        bronze_root=staging_bronze_dir,
        snapshot_date=obs_date,
        tables=bronze_tables,
    )

    dq_outcomes, checksums, passed_critical = run_bronze_quality_gates(
        plan=plan,
        bronze_artifacts=bronze_artifacts,
        raw_observation_count=len(observations_with_raw),
        sources_requested=[s.value for s in config.sources],
        sources_failed=manifest.sources_failed,
    )

    manifest.raw_files_created = raw_files_created
    manifest.bronze_files_created = len(bronze_artifacts)
    manifest.file_checksums = checksums
    manifest.validation_results = dq_outcomes
    manifest.finished_at_utc = datetime.now(UTC)
    manifest.peak_memory_mb = _peak_rss_mb()

    if passed_critical and len(manifest.sources_completed) > 0:
        manifest.status = RunStatus.VALIDATED
        _promote_tree(staging_raw_dir, config.raw_dir)
        _promote_tree(staging_bronze_dir, config.bronze_dir)
        etag_cache.save()
        manifest.status = RunStatus.PUBLISHED if not manifest.sources_failed else RunStatus.PARTIAL
        write_manifest_atomic(manifest, run_manifest_path)
        if manifest.status == RunStatus.PUBLISHED or config.mode == ExecutionMode.LIMITED:
            write_latest_valid_pointer(
                pointer_path=latest_pointer,
                manifest=manifest,
                manifest_rel_path=run_manifest_path.relative_to(config.data_dir).as_posix(),
            )
    else:
        manifest.status = RunStatus.FAILED
        if not manifest.failure_reason:
            failed_checks = [o.check_name for o in dq_outcomes if not o.passed]
            manifest.failure_reason = f"Failed quality gates: {failed_checks}"
        write_manifest_atomic(manifest, run_manifest_path)

    return plan, manifest
