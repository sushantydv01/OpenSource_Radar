"""Connector 3: PyPI public JSON API collector."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.registry import PackageTarget, canonicalize_pypi_name
from radar.ingest.sources.base import ConnectorBatchResult, SourceObservation

PYPI_BASE = "https://pypi.org/pypi"


def _parse_iso_utc(raw: str | None) -> str | None:
    if not raw:
        return None
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()


class PypiConnector:
    """Collect PyPI package metadata via /pypi/{pkg}/json (no wheel/sdist downloads)."""

    source_id = "pypi"

    def collect(
        self,
        *,
        client: IngestHttpClient,
        targets: tuple[PackageTarget, ...],
    ) -> ConnectorBatchResult:
        result = ConnectorBatchResult(source=self.source_id)

        for target in targets:
            if target.ecosystem != "pypi":
                continue
            url = f"{PYPI_BASE}/{target.canonical_name}/json"
            fetch = client.request(
                source=self.source_id,
                endpoint_category="project_json",
                entity_id=target.canonical_name,
                url=url,
                use_cache=True,
            )

            if fetch.outcome == HttpOutcome.NOT_MODIFIED:
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="project_json",
                        entity_id=target.canonical_name,
                        ecosystem="pypi",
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
                        endpoint_category="project_json",
                        entity_id=target.canonical_name,
                        ecosystem="pypi",
                        fetch_result=fetch,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{target.canonical_name}: {err}")
                continue

            data = fetch.json_data
            info = data.get("info")
            if not isinstance(info, dict) or not str(info.get("name") or "").strip():
                err = "Missing or invalid 'info.name' in PyPI JSON"
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="project_json",
                        entity_id=target.canonical_name,
                        ecosystem="pypi",
                        fetch_result=fetch,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{target.canonical_name}: {err}")
                continue

            # Reject info.downloads = -1 per ADR-003 (never treat -1 as 0)
            raw_downloads = info.get("downloads")
            downloads_rejected = False
            if isinstance(raw_downloads, int) and raw_downloads == -1:
                downloads_rejected = True
            elif isinstance(raw_downloads, dict) and raw_downloads.get("last_month") == -1:
                downloads_rejected = True

            latest_version = str(info.get("version") or "").strip() or None
            raw_releases = data.get("releases")
            releases_raw: dict[str, Any] = raw_releases if isinstance(raw_releases, dict) else {}

            release_records: list[dict[str, Any]] = []
            latest_pub_iso: str | None = None
            for ver_str, files in releases_raw.items():
                if not isinstance(files, list) or not files:
                    release_records.append(
                        {"version": ver_str, "published_at_utc": None, "is_yanked": False}
                    )
                    continue
                first_file = files[0] if isinstance(files[0], dict) else {}
                upload_raw = first_file.get("upload_time_iso_8601") or first_file.get("upload_time")
                try:
                    pub_iso = _parse_iso_utc(upload_raw) if isinstance(upload_raw, str) else None
                except ValueError:
                    pub_iso = None
                is_yanked = all(bool(f.get("yanked", False)) for f in files if isinstance(f, dict))
                if ver_str == latest_version and pub_iso:
                    latest_pub_iso = pub_iso
                release_records.append(
                    {"version": ver_str, "published_at_utc": pub_iso, "is_yanked": is_yanked}
                )

            requires_dist_raw = info.get("requires_dist")
            declared_deps: list[dict[str, str]] | None
            if requires_dist_raw is None:
                # Preserve absent metadata vs empty list []
                declared_deps = None
            elif isinstance(requires_dist_raw, list):
                declared_deps = []
                for req in requires_dist_raw:
                    req_str = str(req).strip()
                    dep_type = "OPTIONAL" if "extra ==" in req_str else "RUNTIME"
                    dep_name = req_str.split(";", 1)[0].split("[", 1)[0]
                    for sep in ("==", ">=", "<=", "~=", "!=", ">", "<", " "):
                        dep_name = dep_name.split(sep, 1)[0]
                    declared_deps.append(
                        {
                            "dependency_type": dep_type,
                            "target_name": canonicalize_pypi_name(dep_name)
                            if dep_name
                            else req_str,
                            "version_spec": req_str,
                        }
                    )
            else:
                declared_deps = None

            license_val = info.get("license_expression") or info.get("license")
            if isinstance(license_val, str) and len(license_val) > 200:
                # Full license text in info.license; keep truncated summary indicator
                license_val = license_val.splitlines()[0].strip()[:200]

            record: dict[str, Any] = {
                "ecosystem": "pypi",
                "package_name": canonicalize_pypi_name(str(info["name"])),
                "raw_name": str(info["name"]),
                "latest_version": latest_version,
                "description": info.get("summary"),
                "author": info.get("author"),
                "maintainer": info.get("maintainer"),
                "license_raw": license_val or None,
                "project_urls": info.get("project_urls")
                if isinstance(info.get("project_urls"), dict)
                else None,
                "homepage_url": info.get("home_page"),
                "classifiers": info.get("classifiers")
                if isinstance(info.get("classifiers"), list)
                else None,
                "requires_python": info.get("requires_python"),
                "downloads_value": None,
                "downloads_rejected_sentinel": downloads_rejected,
                "release_count": len(releases_raw),
                "latest_published_at_utc": latest_pub_iso,
                "releases": release_records,
                "declared_dependencies": declared_deps,
            }
            result.observations.append(
                SourceObservation(
                    source=self.source_id,
                    endpoint_category="project_json",
                    entity_id=target.canonical_name,
                    ecosystem="pypi",
                    fetch_result=fetch,
                    parsed_record=record,
                )
            )

        return result
