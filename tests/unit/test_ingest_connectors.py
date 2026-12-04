"""Offline unit tests for all five Phase 3.2 source connectors."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from radar.ingest.config import IngestConfig
from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.registry import PackageTarget, build_collection_plan
from radar.ingest.sources import (
    DepsDevCompleteness,
    DepsDevConnector,
    GitHubConnector,
    NpmConnector,
    OsvConnector,
    PypiConnector,
)

NPM_TARGET = PackageTarget(
    ecosystem="npm",
    package_name="zod",
    canonical_name="zod",
    category="Validation / Schema",
    cohort_decision="INCLUDED",
    github_owner_repo="colinhacks/zod",
    is_monorepo=False,
    monorepo_directory=None,
    mapping_quality="EXACT",
    purl="pkg:npm/zod",
)

PYPI_TARGET = PackageTarget(
    ecosystem="pypi",
    package_name="fastapi",
    canonical_name="fastapi",
    category="Backend Web Framework",
    cohort_decision="INCLUDED",
    github_owner_repo="fastapi/fastapi",
    is_monorepo=False,
    monorepo_directory=None,
    mapping_quality="EXACT",
    purl="pkg:pypi/fastapi",
)


def test_collection_plan_dry_run_and_limited_modes() -> None:
    dry_plan = build_collection_plan(IngestConfig())
    assert len(dry_plan.targets) == 48
    assert dry_plan.excluded_count == 3
    assert dry_plan.estimated_requests_by_source["github"] == 48
    assert dry_plan.estimated_requests_by_source["npm"] == 24
    assert dry_plan.estimated_requests_by_source["pypi"] == 24

    lim_plan = build_collection_plan(IngestConfig(limited_count=4))
    assert len(lim_plan.targets) == 48  # default mode is still DRY_RUN unless mode=LIMITED

    from radar.ingest.config import ExecutionMode

    lim_plan2 = build_collection_plan(IngestConfig(mode=ExecutionMode.LIMITED, limited_count=4))
    assert len(lim_plan2.targets) == 4
    assert sum(1 for t in lim_plan2.targets if t.ecosystem == "npm") == 2
    assert sum(1 for t in lim_plan2.targets if t.ecosystem == "pypi") == 2


def test_github_npm_pypi_connectors_and_null_preservation(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.github.com":
            if request.url.path == "/repos/colinhacks/zod":
                return httpx.Response(
                    200,
                    json={
                        "id": 100,
                        "name": "zod",
                        "full_name": "colinhacks/zod",
                        "private": False,
                        "owner": {"login": "colinhacks", "id": 1, "type": "User"},
                        "html_url": "https://github.com/colinhacks/zod",
                        "description": None,
                        "stargazers_count": 35000,
                        "watchers_count": 35000,
                        "forks_count": 1200,
                        "open_issues_count": 42,
                        "default_branch": "main",
                        "license": None,
                        "created_at": "2020-03-01T00:00:00Z",
                        "updated_at": "2026-12-01T00:00:00Z",
                        "pushed_at": None,
                    },
                )
            return httpx.Response(404, json={"message": "Not Found"})
        if request.url.host == "registry.npmjs.org":
            return httpx.Response(
                200,
                json={
                    "name": "zod",
                    "dist-tags": {"latest": "4.0.0"},
                    "time": {"created": "2020-03-01T00:00:00Z", "4.0.0": "2026-11-01T00:00:00Z"},
                    "versions": {
                        "4.0.0": {
                            "dependencies": {"a": "^1.0.0"},
                            "peerDependencies": {"typescript": ">=5.0"},
                            "optionalDependencies": {"opt": "1.0.0"},
                            "devDependencies": {"vitest": "^3.0.0"},
                        }
                    },
                },
            )
        if request.url.host == "pypi.org":
            return httpx.Response(
                200,
                json={
                    "info": {
                        "name": "FastAPI",
                        "version": "0.165.1",
                        "summary": "FastAPI framework",
                        "downloads": -1,
                        "requires_dist": None,
                        "license_expression": "MIT",
                    },
                    "releases": {
                        "0.165.1": [
                            {"upload_time_iso_8601": "2026-11-20T00:00:00Z", "yanked": False}
                        ]
                    },
                },
            )
        return httpx.Response(404)

    cfg = IngestConfig(
        data_dir=tmp_path,
        github_min_interval_seconds=0.0,
        npm_min_interval_seconds=0.0,
        pypi_min_interval_seconds=0.0,
    )
    targets = (NPM_TARGET, PYPI_TARGET)
    with IngestHttpClient(
        config=cfg, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None
    ) as client:
        gh_res = GitHubConnector().collect(client=client, targets=targets)
        npm_res = NpmConnector().collect(client=client, targets=targets)
        pypi_res = PypiConnector().collect(client=client, targets=targets)

    assert gh_res.attempted_count == 2
    assert gh_res.success_count == 1
    assert gh_res.failed_count == 1
    zod_rec = gh_res.observations[0].parsed_record
    assert zod_rec is not None
    assert zod_rec["license_spdx"] is None
    assert zod_rec["pushed_at_utc"] is None
    assert "open_issues_and_prs_count" in zod_rec

    assert npm_res.success_count == 1
    npm_rec = npm_res.observations[0].parsed_record
    assert npm_rec is not None
    dep_types = {d["dependency_type"] for d in npm_rec["declared_dependencies"]}
    assert dep_types == {"RUNTIME", "PEER", "OPTIONAL", "DEV"}

    assert pypi_res.success_count == 1
    pypi_rec = pypi_res.observations[0].parsed_record
    assert pypi_rec is not None
    assert pypi_rec["downloads_value"] is None
    assert pypi_rec["downloads_rejected_sentinel"] is True
    assert pypi_rec["declared_dependencies"] is None


def test_deps_dev_bounded_graph_and_404_fallback_and_osv_unknown_severity(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "api.deps.dev":
            if path.endswith("/packages/zod"):
                return httpx.Response(
                    200,
                    json={"versions": [{"versionKey": {"version": "4.0.0"}, "isDefault": True}]},
                )
            if path.endswith("/versions/4.0.0:dependencies"):
                return httpx.Response(
                    200,
                    json={
                        "nodes": [
                            {
                                "versionKey": {"system": "NPM", "name": "zod", "version": "4.0.0"},
                                "relation": "SELF",
                            },
                            {
                                "versionKey": {"system": "NPM", "name": "dep1", "version": "1.0.0"},
                                "relation": "DIRECT",
                            },
                            {
                                "versionKey": {"system": "NPM", "name": "dep2", "version": "2.0.0"},
                                "relation": "INDIRECT",
                            },
                            {
                                "versionKey": {"system": "NPM", "name": "dep3", "version": "3.0.0"},
                                "relation": "INDIRECT",
                            },
                        ],
                        "edges": [
                            {"fromNode": 0, "toNode": 1, "requirement": "^1.0.0"},
                            {"fromNode": 1, "toNode": 2, "requirement": "^2.0.0"},
                            {"fromNode": 2, "toNode": 3, "requirement": "^3.0.0"},
                        ],
                    },
                )
            if path.endswith("/packages/fastapi"):
                return httpx.Response(
                    200,
                    json={"versions": [{"versionKey": {"version": "0.165.1"}, "isDefault": True}]},
                )
            if path.endswith(":dependencies"):
                return httpx.Response(404)
            if path.endswith(":requirements"):
                return httpx.Response(200, json={"pypi": {"requiresDist": ["pydantic>=2.0"]}})
        if request.url.host == "api.osv.dev":
            if path == "/v1/querybatch":
                body = json.loads(request.content.decode("utf-8"))
                assert len(body["queries"]) == 2
                return httpx.Response(
                    200,
                    json={"results": [{"vulns": []}, {"vulns": [{"id": "GHSA-0001-0001-0001"}]}]},
                )
            if path == "/v1/vulns/GHSA-0001-0001-0001":
                return httpx.Response(
                    200,
                    json={
                        "id": "GHSA-0001-0001-0001",
                        "aliases": ["CVE-2026-0001"],
                        "published": "2026-01-01T00:00:00Z",
                        "modified": "2026-01-02T00:00:00Z",
                        "affected": [
                            {"ranges": [{"events": [{"introduced": "0"}, {"fixed": "0.165.1"}]}]}
                        ],
                    },
                )
        return httpx.Response(404)

    cfg = IngestConfig(
        data_dir=tmp_path, deps_dev_min_interval_seconds=0.0, osv_min_interval_seconds=0.0
    )
    targets = (NPM_TARGET, PYPI_TARGET)
    with IngestHttpClient(
        config=cfg, transport=httpx.MockTransport(handler), sleep_fn=lambda _: None
    ) as client:
        dd_res = DepsDevConnector(max_depth=2, max_nodes=2500, max_edges=10000).collect(
            client=client, targets=targets
        )
        osv_res = OsvConnector(batch_size=24).collect(client=client, targets=targets)

    # zod: RESOLVED and truncated at depth=2 (dep3 is at depth 3!)
    zod_dep = [o for o in dd_res.observations if o.entity_id == "npm:zod@4.0.0"][0]
    assert zod_dep.parsed_record is not None
    assert zod_dep.parsed_record["completeness_state"] == DepsDevCompleteness.RESOLVED.value
    assert zod_dep.parsed_record["graph_truncated"] is True
    assert len(zod_dep.parsed_record["nodes"]) == 3  # root + depth1 + depth2

    # fastapi: 404 on :dependencies -> DECLARED_ONLY fallback
    fa_req = [o for o in dd_res.observations if o.entity_id == "pypi:fastapi@0.165.1"][0]
    assert fa_req.parsed_record is not None
    assert fa_req.parsed_record["completeness_state"] == DepsDevCompleteness.DECLARED_ONLY.value
    assert len(fa_req.parsed_record["declared_requirements"]) == 1

    # OSV: 1 querybatch + 1 vuln_detail with UNKNOWN severity preserved
    assert osv_res.success_count == 2
    vuln_obs = [o for o in osv_res.observations if o.endpoint_category == "vuln_detail"][0]
    assert vuln_obs.fetch_result.outcome == HttpOutcome.SUCCESS
    assert vuln_obs.parsed_record is not None
    assert vuln_obs.parsed_record["severity_label"] == "UNKNOWN"
    assert vuln_obs.parsed_record["aliases"] == ["CVE-2026-0001"]
    assert vuln_obs.parsed_record["fixed_versions"] == ["0.165.1"]
