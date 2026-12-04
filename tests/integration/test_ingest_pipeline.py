"""End-to-end offline integration tests for Phase 3.2 ingestion orchestration."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from radar.ingest.cli import main as cli_main
from radar.ingest.config import ExecutionMode, IngestConfig, SourceId
from radar.ingest.manifest import RunStatus
from radar.ingest.provenance import SnapshotType
from radar.ingest.runner import run_ingestion
from radar.ingest.validation import verify_manifest_checksums


def _mock_all_sources_transport(fail_github: bool = False) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        path = request.url.path
        if host == "api.github.com":
            if fail_github:
                return httpx.Response(500)
            parts = path.strip("/").split("/")
            owner_repo = f"{parts[1]}/{parts[2]}"
            return httpx.Response(
                200,
                json={
                    "id": abs(hash(owner_repo)) % 100000,
                    "name": parts[2],
                    "full_name": owner_repo,
                    "private": False,
                    "owner": {"login": parts[1], "id": 1, "type": "Organization"},
                    "html_url": f"https://github.com/{owner_repo}",
                    "description": "Mocked repo",
                    "stargazers_count": 1000,
                    "watchers_count": 1000,
                    "forks_count": 100,
                    "open_issues_count": 5,
                    "default_branch": "main",
                    "license": {"key": "mit", "name": "MIT", "spdx_id": "MIT"},
                    "created_at": "2020-01-01T00:00:00Z",
                    "updated_at": "2026-12-01T00:00:00Z",
                    "pushed_at": "2026-12-01T00:00:00Z",
                },
                headers={"ETag": f'"{owner_repo}"', "X-RateLimit-Remaining": "4999"},
            )
        if host == "registry.npmjs.org":
            pkg = path.lstrip("/").replace("%40", "@").replace("%2F", "/").replace("%2f", "/")
            return httpx.Response(
                200,
                json={
                    "name": pkg,
                    "dist-tags": {"latest": "1.0.0"},
                    "time": {"created": "2020-01-01T00:00:00Z", "1.0.0": "2026-11-01T00:00:00Z"},
                    "versions": {"1.0.0": {"dependencies": {"dep-a": "^1.0.0"}}},
                },
            )
        if host == "pypi.org":
            pkg = path.strip("/").split("/")[1]
            return httpx.Response(
                200,
                json={
                    "info": {
                        "name": pkg,
                        "version": "2.0.0",
                        "summary": "Mocked PyPI",
                        "downloads": -1,
                        "requires_dist": ["typing-extensions>=4.0"],
                    },
                    "releases": {
                        "2.0.0": [{"upload_time_iso_8601": "2026-11-01T00:00:00Z", "yanked": False}]
                    },
                },
            )
        if host == "api.deps.dev":
            if path.endswith(":dependencies"):
                return httpx.Response(404)
            if path.endswith(":requirements"):
                return httpx.Response(200, json={"npm": {"dependencies": {"dep-a": "^1.0.0"}}})
            return httpx.Response(
                200,
                json={"versions": [{"versionKey": {"version": "1.0.0"}, "isDefault": True}]},
            )
        if host == "api.osv.dev":
            if path == "/v1/querybatch":
                body = json.loads(request.content.decode("utf-8"))
                return httpx.Response(
                    200, json={"results": [{"vulns": []} for _ in body["queries"]]}
                )
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_dry_run_makes_no_writes(tmp_path: Path) -> None:
    cfg = IngestConfig(mode=ExecutionMode.DRY_RUN, data_dir=tmp_path)
    plan, manifest = run_ingestion(cfg, transport=_mock_all_sources_transport())
    assert manifest.status == RunStatus.PLANNED
    assert len(plan.targets) == 48
    assert not (tmp_path / "raw").exists()
    assert not (tmp_path / "bronze").exists()
    assert not (tmp_path / "manifests").exists()


def test_full_run_48_packages_and_forward_snapshot_and_failure_isolation(tmp_path: Path) -> None:
    cfg_full = IngestConfig(
        mode=ExecutionMode.FULL,
        data_dir=tmp_path,
        github_min_interval_seconds=0.0,
        npm_min_interval_seconds=0.0,
        pypi_min_interval_seconds=0.0,
        deps_dev_min_interval_seconds=0.0,
        osv_min_interval_seconds=0.0,
    )
    _, m1 = run_ingestion(
        cfg_full,
        trigger="pytest",
        transport=_mock_all_sources_transport(),
        observation_date="2026-12-04",
    )
    assert m1.status == RunStatus.PUBLISHED
    assert m1.snapshot_type == SnapshotType.T0_BASELINE.value
    assert m1.bronze_files_created == 8
    assert m1.records_collected["npm"] == 24
    assert m1.records_collected["pypi"] == 24
    assert m1.records_collected["github"] == 48
    assert verify_manifest_checksums(tmp_path / "bronze", "2026-12-04", m1.file_checksums) == []

    latest_ptr = tmp_path / "manifests" / "latest_valid.json"
    assert latest_ptr.exists()
    first_ptr = json.loads(latest_ptr.read_text(encoding="utf-8"))
    assert first_ptr["run_id"] == m1.run_id

    # Second run -> FORWARD_SNAPSHOT; partial source failure (github 500) isolates failure
    cfg_limited = IngestConfig(
        mode=ExecutionMode.LIMITED,
        limited_count=2,
        data_dir=tmp_path,
        max_retries=0,
        github_min_interval_seconds=0.0,
        npm_min_interval_seconds=0.0,
        pypi_min_interval_seconds=0.0,
        deps_dev_min_interval_seconds=0.0,
        osv_min_interval_seconds=0.0,
    )
    _, m2 = run_ingestion(
        cfg_limited,
        trigger="pytest",
        transport=_mock_all_sources_transport(fail_github=True),
        observation_date="2026-12-05",
    )
    assert m2.snapshot_type == SnapshotType.FORWARD_SNAPSHOT.value
    assert "github" in m2.sources_failed
    assert "npm" in m2.sources_completed

    # Critical failure when ALL sources fail -> FAILED, latest_valid.json unchanged
    cfg_fail = IngestConfig(
        mode=ExecutionMode.LIMITED,
        sources=(SourceId.GITHUB,),
        limited_count=2,
        data_dir=tmp_path,
        max_retries=0,
        github_min_interval_seconds=0.0,
    )
    _, m3 = run_ingestion(
        cfg_fail,
        trigger="pytest",
        transport=_mock_all_sources_transport(fail_github=True),
        observation_date="2026-12-06",
    )
    assert m3.status == RunStatus.FAILED
    assert not (tmp_path / "bronze" / "bronze_repository" / "snapshot_date=2026-12-06").exists()

    # CLI validate & inspect on m1
    assert cli_main(["validate", "--run-id", m1.run_id, "--data-dir", str(tmp_path)]) == 0
    assert cli_main(["inspect", "--run-id", m1.run_id, "--data-dir", str(tmp_path)]) == 0
