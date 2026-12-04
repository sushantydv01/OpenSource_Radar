"""Deterministic, null-preserving normalizer from Raw observations to Bronze rows."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from radar.contracts.common import SCHEMA_VERSION, make_surrogate_key
from radar.ingest.http_client import HttpOutcome
from radar.ingest.provenance import SnapshotType, compute_sha256_bytes
from radar.ingest.raw.writer import RawArtifactRecord
from radar.ingest.registry import PackageTarget, build_purl
from radar.ingest.sources.base import SourceObservation


def _parse_ts(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    except ValueError:
        return None


def _base_provenance(
    *,
    obs: SourceObservation,
    raw_rec: RawArtifactRecord,
    run_id: UUID,
    snapshot_type: SnapshotType,
    dq_status: str,
) -> dict[str, Any]:
    fetch = obs.fetch_result
    sha = raw_rec.payload_sha256 or raw_rec.reused_from_sha256 or compute_sha256_bytes(b"")
    return {
        "source_url": fetch.source_url,
        "fetched_at_utc": fetch.finished_at_utc.astimezone(UTC),
        "http_status": fetch.http_status if fetch.http_status is not None else -1,
        "etag": fetch.etag,
        "payload_sha256": sha,
        "pipeline_run_id": str(run_id),
        "schema_version": SCHEMA_VERSION,
        "snapshot_type": snapshot_type.value,
        "dq_status": dq_status,
    }


def normalize_to_bronze_tables(
    *,
    observations_with_raw: list[tuple[SourceObservation, RawArtifactRecord]],
    targets_by_key: dict[tuple[str, str], PackageTarget],
    run_id: UUID,
    snapshot_type: SnapshotType,
) -> dict[str, list[dict[str, Any]]]:
    """Normalize all collected observations into the eight Bronze dataset row lists."""
    tables: dict[str, list[dict[str, Any]]] = {
        "bronze_repository": [],
        "bronze_package": [],
        "bronze_package_release": [],
        "bronze_dependency_declaration": [],
        "bronze_dependency_edge": [],
        "bronze_vulnerability_advisory": [],
        "bronze_source_observation": [],
        "bronze_ingestion_error": [],
    }

    for obs, raw_rec in observations_with_raw:
        fetch = obs.fetch_result
        observed_at = fetch.finished_at_utc.astimezone(UTC)
        is_ok = (
            fetch.outcome in {HttpOutcome.SUCCESS, HttpOutcome.NOT_MODIFIED}
            and obs.validation_error is None
        )
        dq_status = "VALID" if is_ok else "FAILED"
        prov = _base_provenance(
            obs=obs,
            raw_rec=raw_rec,
            run_id=run_id,
            snapshot_type=snapshot_type,
            dq_status=dq_status,
        )

        # Always record source observation audit row
        tables["bronze_source_observation"].append(
            {
                "observation_key": make_surrogate_key(
                    "obs", str(run_id), obs.source, obs.endpoint_category, obs.entity_id
                ),
                "source": obs.source,
                "endpoint_category": obs.endpoint_category,
                "entity_id": obs.entity_id,
                "ecosystem": obs.ecosystem,
                "outcome": fetch.outcome.value,
                "attempts": fetch.attempts,
                "latency_ms": fetch.latency_ms,
                "raw_file_path": raw_rec.raw_file_path,
                "reused_from_sha256": raw_rec.reused_from_sha256,
                "observed_at_utc": observed_at,
                **prov,
            }
        )

        if not is_ok:
            tables["bronze_ingestion_error"].append(
                {
                    "error_key": make_surrogate_key(
                        "err", str(run_id), obs.source, obs.endpoint_category, obs.entity_id
                    ),
                    "source": obs.source,
                    "endpoint_category": obs.endpoint_category,
                    "entity_id": obs.entity_id,
                    "ecosystem": obs.ecosystem,
                    "outcome": fetch.outcome.value,
                    "error_message": obs.validation_error
                    or fetch.error_message
                    or fetch.outcome.value,
                    "observed_at_utc": observed_at,
                    **prov,
                }
            )
            continue

        rec = obs.parsed_record
        if rec is None:
            continue

        if obs.source == "github" and obs.endpoint_category == "repo_core":
            tables["bronze_repository"].append(
                {
                    "bronze_repo_key": make_surrogate_key(
                        "repo", str(run_id), str(rec["mapped_owner_repo"]).lower()
                    ),
                    "mapped_owner_repo": rec["mapped_owner_repo"],
                    "repo_id": rec.get("repo_id"),
                    "full_name": rec.get("full_name"),
                    "owner_login": rec.get("owner_login"),
                    "owner_type": rec.get("owner_type"),
                    "description": rec.get("description"),
                    "visibility": rec.get("visibility"),
                    "is_fork": rec.get("is_fork"),
                    "homepage_url": rec.get("homepage_url"),
                    "primary_language": rec.get("primary_language"),
                    "stargazers_count": rec.get("stargazers_count"),
                    "watchers_count": rec.get("watchers_count"),
                    "forks_count": rec.get("forks_count"),
                    "open_issues_and_prs_count": rec.get("open_issues_and_prs_count"),
                    "repo_size_kb": rec.get("repo_size_kb"),
                    "is_archived": rec.get("is_archived"),
                    "is_disabled": rec.get("is_disabled"),
                    "default_branch": rec.get("default_branch"),
                    "license_spdx": rec.get("license_spdx"),
                    "topics_json": json.dumps(rec.get("topics") or []),
                    "created_at_utc": _parse_ts(rec.get("created_at_utc")),
                    "source_updated_at_utc": _parse_ts(rec.get("updated_at_utc")),
                    "pushed_at_utc": _parse_ts(rec.get("pushed_at_utc")),
                    "observed_at_utc": observed_at,
                    **prov,
                }
            )

        elif obs.source in {"npm", "pypi"}:
            eco = str(rec["ecosystem"])
            pkg_name = str(rec["package_name"])
            target = targets_by_key.get((eco, pkg_name))
            canonical = target.canonical_name if target else pkg_name
            purl = target.purl if target else build_purl(eco, canonical)

            tables["bronze_package"].append(
                {
                    "bronze_package_key": make_surrogate_key("pkg", str(run_id), eco, canonical),
                    "ecosystem": eco,
                    "package_name": pkg_name,
                    "canonical_name": canonical,
                    "purl": purl,
                    "latest_version": rec.get("latest_version"),
                    "description": rec.get("description"),
                    "license_raw": rec.get("license_raw"),
                    "repository_raw": rec.get("repository_raw"),
                    "homepage_url": rec.get("homepage_url"),
                    "keywords_json": json.dumps(rec.get("keywords") or []),
                    "maintainers_json": json.dumps(rec.get("maintainers") or []),
                    "maintainer_count": rec.get("maintainer_count"),
                    "release_count": rec.get("release_count"),
                    "requires_python": rec.get("requires_python"),
                    "downloads_value": rec.get("downloads_value"),
                    "downloads_rejected_sentinel": bool(
                        rec.get("downloads_rejected_sentinel", False)
                    ),
                    "source_updated_at_utc": _parse_ts(rec.get("modified_at_utc")),
                    "latest_published_at_utc": _parse_ts(rec.get("latest_published_at_utc")),
                    "observed_at_utc": observed_at,
                    **prov,
                }
            )

            for rel in rec.get("releases") or []:
                ver = str(rel["version"])
                is_bad = bool(rel.get("is_deprecated") or rel.get("is_yanked"))
                tables["bronze_package_release"].append(
                    {
                        "bronze_release_key": make_surrogate_key(
                            "rel", str(run_id), eco, canonical, ver
                        ),
                        "ecosystem": eco,
                        "canonical_name": canonical,
                        "version": ver,
                        "published_at_utc": _parse_ts(rel.get("published_at_utc")),
                        "is_deprecated_or_yanked": is_bad,
                        "observed_at_utc": observed_at,
                        **prov,
                    }
                )

            decls = rec.get("declared_dependencies")
            if isinstance(decls, list):
                for dep in decls:
                    dep_type = str(dep["dependency_type"])
                    t_name = str(dep["target_name"])
                    v_spec = str(dep["version_spec"])
                    tables["bronze_dependency_declaration"].append(
                        {
                            "bronze_decl_key": make_surrogate_key(
                                "decl", str(run_id), eco, canonical, obs.source, dep_type, t_name
                            ),
                            "ecosystem": eco,
                            "canonical_name": canonical,
                            "package_version": rec.get("latest_version"),
                            "dependency_type": dep_type,
                            "target_name": t_name,
                            "version_spec": v_spec,
                            "declaration_source": obs.source,
                            "observed_at_utc": observed_at,
                            **prov,
                        }
                    )

        elif obs.source == "deps_dev" and obs.endpoint_category in {
            "dependencies",
            "requirements",
        }:
            eco = str(rec["ecosystem"])
            pkg = str(rec["package_name"])
            ver = str(rec.get("version") or "")
            completeness = str(rec["completeness_state"])
            truncated = bool(rec.get("graph_truncated", False))

            if obs.endpoint_category == "requirements":
                for dep in rec.get("declared_requirements") or []:
                    dep_type = str(dep["dependency_type"])
                    t_name = str(dep["target_name"])
                    tables["bronze_dependency_declaration"].append(
                        {
                            "bronze_decl_key": make_surrogate_key(
                                "decl",
                                str(run_id),
                                eco,
                                pkg,
                                "deps_dev_requirements",
                                dep_type,
                                t_name,
                            ),
                            "ecosystem": eco,
                            "canonical_name": pkg,
                            "package_version": ver or None,
                            "dependency_type": dep_type,
                            "target_name": t_name,
                            "version_spec": str(dep["version_spec"]),
                            "declaration_source": "deps_dev_requirements",
                            "observed_at_utc": observed_at,
                            **prov,
                        }
                    )
            else:
                nodes_by_idx = {
                    int(n["node_index"]): n for n in (rec.get("nodes") or []) if "node_index" in n
                }
                for edge in rec.get("edges") or []:
                    from_idx = int(edge["from_node"])
                    to_idx = int(edge["to_node"])
                    to_node = nodes_by_idx.get(to_idx, {})
                    tables["bronze_dependency_edge"].append(
                        {
                            "bronze_edge_key": make_surrogate_key(
                                "edge", str(run_id), eco, pkg, ver, str(from_idx), str(to_idx)
                            ),
                            "ecosystem": eco,
                            "root_package": pkg,
                            "root_version": ver,
                            "completeness_state": completeness,
                            "graph_truncated": truncated,
                            "from_node_idx": from_idx,
                            "to_node_idx": to_idx,
                            "target_name": to_node.get("name"),
                            "target_version": to_node.get("version"),
                            "depth": int(edge.get("depth", 1)),
                            "requirement": edge.get("requirement"),
                            "observed_at_utc": observed_at,
                            **prov,
                        }
                    )

        elif obs.source == "osv" and obs.endpoint_category == "vuln_detail":
            adv_id = str(rec["advisory_id"])
            tables["bronze_vulnerability_advisory"].append(
                {
                    "bronze_advisory_key": make_surrogate_key("adv", str(run_id), adv_id),
                    "advisory_id": adv_id,
                    "aliases_json": json.dumps(rec.get("aliases") or []),
                    "affected_packages_json": json.dumps(rec.get("affected_packages") or []),
                    "severity_label": str(rec.get("severity_label") or "UNKNOWN"),
                    "severity_vectors_json": json.dumps(rec.get("severity_vectors") or []),
                    "fixed_versions_json": json.dumps(rec.get("fixed_versions") or []),
                    "cwe_ids_json": json.dumps(rec.get("cwe_ids") or []),
                    "references_json": json.dumps(rec.get("references") or []),
                    "published_at_utc": _parse_ts(rec.get("published_at_utc")),
                    "source_updated_at_utc": _parse_ts(rec.get("modified_at_utc")),
                    "observed_at_utc": observed_at,
                    **prov,
                }
            )

    return tables
