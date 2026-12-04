"""Connector 2: npm public registry packument collector."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.registry import PackageTarget
from radar.ingest.sources.base import ConnectorBatchResult, SourceObservation

NPM_REGISTRY_BASE = "https://registry.npmjs.org"


def _parse_iso_utc(raw: str | None) -> str | None:
    if not raw:
        return None
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()


def _extract_repo_url(repo_field: Any) -> str | None:
    if isinstance(repo_field, str):
        return repo_field.strip() or None
    if isinstance(repo_field, dict):
        url = repo_field.get("url")
        return str(url).strip() or None if url else None
    return None


def _extract_license(lic_field: Any) -> str | None:
    if isinstance(lic_field, str):
        return lic_field.strip() or None
    if isinstance(lic_field, dict):
        val = lic_field.get("type")
        return str(val).strip() or None if val else None
    return None


class NpmConnector:
    """Collect npm package metadata and declared dependency maps (no tarballs)."""

    source_id = "npm"

    def collect(
        self,
        *,
        client: IngestHttpClient,
        targets: tuple[PackageTarget, ...],
    ) -> ConnectorBatchResult:
        result = ConnectorBatchResult(source=self.source_id)

        for target in targets:
            if target.ecosystem != "npm":
                continue
            encoded_pkg = quote(target.canonical_name, safe="@/")
            url = f"{NPM_REGISTRY_BASE}/{encoded_pkg}"
            fetch = client.request(
                source=self.source_id,
                endpoint_category="packument",
                entity_id=target.canonical_name,
                url=url,
                use_cache=True,
            )

            if fetch.outcome == HttpOutcome.NOT_MODIFIED:
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="packument",
                        entity_id=target.canonical_name,
                        ecosystem="npm",
                        fetch_result=fetch,
                        notes="HTTP 304 Not Modified",
                    )
                )
                continue

            if fetch.outcome != HttpOutcome.SUCCESS or not isinstance(fetch.json_data, dict):
                err = fetch.error_message or fetch.outcome.value
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="packument",
                        entity_id=target.canonical_name,
                        ecosystem="npm",
                        fetch_result=fetch,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{target.canonical_name}: {err}")
                continue

            data = fetch.json_data
            pkg_name = str(data.get("name") or "").strip()
            if not pkg_name:
                err = "Missing 'name' field in npm packument"
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="packument",
                        entity_id=target.canonical_name,
                        ecosystem="npm",
                        fetch_result=fetch,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{target.canonical_name}: {err}")
                continue

            raw_dt = data.get("dist-tags")
            dist_tags: dict[str, Any] = raw_dt if isinstance(raw_dt, dict) else {}
            latest_version = str(dist_tags.get("latest") or "").strip() or None
            raw_vers = data.get("versions")
            versions: dict[str, Any] = raw_vers if isinstance(raw_vers, dict) else {}
            raw_time = data.get("time")
            time_map: dict[str, Any] = raw_time if isinstance(raw_time, dict) else {}

            latest_meta = versions.get(latest_version, {}) if latest_version else {}
            if not isinstance(latest_meta, dict):
                latest_meta = {}

            try:
                created_at = _parse_iso_utc(time_map.get("created"))
                modified_at = _parse_iso_utc(time_map.get("modified"))
                latest_pub_at = (
                    _parse_iso_utc(time_map.get(latest_version)) if latest_version else None
                )
            except ValueError as exc:
                err = f"Invalid timestamp in npm packument: {exc}"
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="packument",
                        entity_id=target.canonical_name,
                        ecosystem="npm",
                        fetch_result=fetch,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{target.canonical_name}: {err}")
                continue

            maintainers_raw = data.get("maintainers")
            maintainers = (
                [m.get("name") for m in maintainers_raw if isinstance(m, dict) and m.get("name")]
                if isinstance(maintainers_raw, list)
                else []
            )
            keywords_raw = data.get("keywords") or latest_meta.get("keywords")
            keywords = [str(k) for k in keywords_raw] if isinstance(keywords_raw, list) else []

            # Preserve release timestamps (up to all versions in packument)
            release_records: list[dict[str, Any]] = []
            for ver_str, ver_meta in versions.items():
                if not isinstance(ver_meta, dict):
                    continue
                pub_raw = time_map.get(ver_str)
                try:
                    pub_iso = _parse_iso_utc(pub_raw) if isinstance(pub_raw, str) else None
                except ValueError:
                    pub_iso = None
                release_records.append(
                    {
                        "version": ver_str,
                        "published_at_utc": pub_iso,
                        "is_deprecated": bool(ver_meta.get("deprecated")),
                    }
                )

            declared_deps: list[dict[str, str]] = []
            for dep_type, key_name in (
                ("RUNTIME", "dependencies"),
                ("OPTIONAL", "optionalDependencies"),
                ("PEER", "peerDependencies"),
                ("DEV", "devDependencies"),
            ):
                dep_dict = latest_meta.get(key_name)
                if isinstance(dep_dict, dict):
                    for dep_name, spec in dep_dict.items():
                        declared_deps.append(
                            {
                                "dependency_type": dep_type,
                                "target_name": str(dep_name),
                                "version_spec": str(spec),
                            }
                        )

            record: dict[str, Any] = {
                "ecosystem": "npm",
                "package_name": pkg_name,
                "latest_version": latest_version,
                "description": data.get("description") or latest_meta.get("description"),
                "license_raw": _extract_license(data.get("license") or latest_meta.get("license")),
                "repository_raw": _extract_repo_url(
                    data.get("repository") or latest_meta.get("repository")
                ),
                "homepage_url": data.get("homepage") or latest_meta.get("homepage"),
                "keywords": keywords,
                "maintainers": maintainers,
                "maintainer_count": len(maintainers) if maintainers_raw is not None else None,
                "dist_tags": {str(k): str(v) for k, v in dist_tags.items()},
                "release_count": len(versions),
                "created_at_utc": created_at,
                "modified_at_utc": modified_at,
                "latest_published_at_utc": latest_pub_at,
                "releases": release_records,
                "declared_dependencies": declared_deps,
            }
            result.observations.append(
                SourceObservation(
                    source=self.source_id,
                    endpoint_category="packument",
                    entity_id=target.canonical_name,
                    ecosystem="npm",
                    fetch_result=fetch,
                    parsed_record=record,
                )
            )

        return result
