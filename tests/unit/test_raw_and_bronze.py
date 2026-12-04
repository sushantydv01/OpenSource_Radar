"""Unit tests for immutable Raw storage and Bronze ZSTD Parquet normalization."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pyarrow.parquet as pq
import pytest

from radar.ingest.bronze import normalize_to_bronze_tables, write_bronze_tables
from radar.ingest.http_client import HttpFetchResult, HttpOutcome
from radar.ingest.provenance import SnapshotType, compute_sha256_bytes
from radar.ingest.raw import RawWriter, read_meta_sidecar, verify_and_read_raw_gz
from radar.ingest.registry import PackageTarget
from radar.ingest.sources.base import SourceObservation


def test_raw_immutable_write_sha256_and_304_reuse(tmp_path: Path) -> None:
    run_id = uuid4()
    raw_root = tmp_path / "raw"
    writer = RawWriter(raw_root=raw_root, run_id=run_id, observation_date="2026-12-04")

    payload = {"id": 100, "full_name": "colinhacks/zod"}
    raw_bytes = json.dumps(payload).encode("utf-8")
    sha = compute_sha256_bytes(raw_bytes)
    now = datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC)

    obs_200 = SourceObservation(
        source="github",
        endpoint_category="repo_core",
        entity_id="colinhacks/zod",
        ecosystem="npm",
        fetch_result=HttpFetchResult(
            source="github",
            endpoint_category="repo_core",
            entity_id="colinhacks/zod",
            source_url="https://api.github.com/repos/colinhacks/zod",
            outcome=HttpOutcome.SUCCESS,
            http_status=200,
            attempts=1,
            started_at_utc=now,
            finished_at_utc=now,
            latency_ms=12.5,
            headers={"etag": '"e1"'},
            etag='"e1"',
            last_modified=None,
            payload_sha256=sha,
            raw_bytes=raw_bytes,
            json_data=payload,
        ),
    )

    rec1 = writer.write_observation(obs_200)
    assert rec1.raw_file_path is not None
    gz_path = raw_root / rec1.raw_file_path
    meta_path = raw_root / rec1.meta_file_path
    assert gz_path.exists() and meta_path.exists()
    assert verify_and_read_raw_gz(gz_path, expected_sha256=sha) == payload
    assert read_meta_sidecar(meta_path)["payload_sha256"] == sha

    with pytest.raises(ValueError, match="Corrupted Raw payload"):
        verify_and_read_raw_gz(gz_path, expected_sha256="0" * 64)

    # HTTP 304 must NOT create a new .json.gz; it references the previous payload
    run_id_2 = uuid4()
    writer2 = RawWriter(raw_root=raw_root, run_id=run_id_2, observation_date="2026-12-05")
    obs_304 = SourceObservation(
        source="github",
        endpoint_category="repo_core",
        entity_id="colinhacks/zod",
        ecosystem="npm",
        fetch_result=HttpFetchResult(
            source="github",
            endpoint_category="repo_core",
            entity_id="colinhacks/zod",
            source_url="https://api.github.com/repos/colinhacks/zod",
            outcome=HttpOutcome.NOT_MODIFIED,
            http_status=304,
            attempts=1,
            started_at_utc=now,
            finished_at_utc=now,
            latency_ms=8.0,
            headers={"etag": '"e1"'},
            etag='"e1"',
            last_modified=None,
            payload_sha256=sha,
            raw_bytes=None,
            json_data=None,
            reused_cache_sha256=sha,
            reused_cache_raw_path=rec1.raw_file_path,
        ),
    )
    rec2 = writer2.write_observation(obs_304)
    assert rec2.raw_file_path is None
    assert rec2.reused_from_sha256 == sha
    assert rec2.reused_from_raw_path == rec1.raw_file_path


def test_bronze_normalization_zstd_parquet_and_null_preservation(tmp_path: Path) -> None:
    run_id = uuid4()
    raw_root = tmp_path / "raw"
    bronze_root = tmp_path / "bronze"
    writer = RawWriter(raw_root=raw_root, run_id=run_id, observation_date="2026-12-04")
    now = datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC)

    gh_bytes = b'{"id": 100}'
    obs_gh = SourceObservation(
        source="github",
        endpoint_category="repo_core",
        entity_id="colinhacks/zod",
        ecosystem="npm",
        fetch_result=HttpFetchResult(
            source="github",
            endpoint_category="repo_core",
            entity_id="colinhacks/zod",
            source_url="https://api.github.com/repos/colinhacks/zod",
            outcome=HttpOutcome.SUCCESS,
            http_status=200,
            attempts=1,
            started_at_utc=now,
            finished_at_utc=now,
            latency_ms=10.0,
            headers={},
            etag='"e1"',
            last_modified=None,
            payload_sha256=compute_sha256_bytes(gh_bytes),
            raw_bytes=gh_bytes,
            json_data={"id": 100},
        ),
        parsed_record={
            "repo_id": 100,
            "mapped_owner_repo": "colinhacks/zod",
            "full_name": "colinhacks/zod",
            "owner_login": "colinhacks",
            "owner_type": "User",
            "description": None,
            "visibility": "public",
            "is_fork": False,
            "homepage_url": None,
            "primary_language": "TypeScript",
            "stargazers_count": 35000,
            "watchers_count": 35000,
            "forks_count": 1200,
            "open_issues_and_prs_count": 42,
            "repo_size_kb": 1024,
            "is_archived": False,
            "is_disabled": False,
            "default_branch": "main",
            "license_spdx": None,
            "topics": ["zod"],
            "created_at_utc": "2020-03-01T00:00:00Z",
            "updated_at_utc": "2026-12-01T00:00:00Z",
            "pushed_at_utc": None,
        },
    )

    obs_err = SourceObservation(
        source="npm",
        endpoint_category="packument",
        entity_id="broken-pkg",
        ecosystem="npm",
        fetch_result=HttpFetchResult(
            source="npm",
            endpoint_category="packument",
            entity_id="broken-pkg",
            source_url="https://registry.npmjs.org/broken-pkg",
            outcome=HttpOutcome.NOT_FOUND,
            http_status=404,
            attempts=1,
            started_at_utc=now,
            finished_at_utc=now,
            latency_ms=5.0,
            headers={},
            etag=None,
            last_modified=None,
            payload_sha256=None,
            raw_bytes=None,
            json_data=None,
            error_message="HTTP 404 Not Found",
        ),
        validation_error="HTTP 404 Not Found",
    )

    paired = [
        (obs_gh, writer.write_observation(obs_gh)),
        (obs_err, writer.write_observation(obs_err)),
    ]
    target = PackageTarget(
        ecosystem="npm",
        package_name="zod",
        canonical_name="zod",
        category="Validation",
        cohort_decision="INCLUDED",
        github_owner_repo="colinhacks/zod",
        is_monorepo=False,
        monorepo_directory=None,
        mapping_quality="EXACT",
        purl="pkg:npm/zod",
    )
    tables = normalize_to_bronze_tables(
        observations_with_raw=paired,
        targets_by_key={("npm", "zod"): target},
        run_id=run_id,
        snapshot_type=SnapshotType.T0_BASELINE,
    )
    artifacts = write_bronze_tables(
        bronze_root=bronze_root,
        snapshot_date="2026-12-04",
        tables=tables,
    )

    by_ds = {a.dataset: a for a in artifacts}
    assert by_ds["bronze_repository"].row_count == 1
    assert by_ds["bronze_source_observation"].row_count == 2
    assert by_ds["bronze_ingestion_error"].row_count == 1

    # Verify ZSTD compression and null preservation
    repo_meta = pq.read_metadata(by_ds["bronze_repository"].file_path)
    assert repo_meta.row_group(0).column(0).compression == "ZSTD"
    repo_table = pq.read_table(by_ds["bronze_repository"].file_path).to_pylist()[0]
    assert repo_table["license_spdx"] is None
    assert repo_table["pushed_at_utc"] is None
    assert repo_table["snapshot_type"] == "T0_BASELINE"
