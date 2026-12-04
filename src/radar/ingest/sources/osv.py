"""Connector 5: OSV.dev v1 batch query and advisory detail collector."""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.registry import PackageTarget
from radar.ingest.sources.base import ConnectorBatchResult, SourceObservation

OSV_BASE = "https://api.osv.dev/v1"


def _osv_ecosystem(ecosystem: str) -> str:
    return "npm" if ecosystem == "npm" else "PyPI"


def _extract_fixed_versions(affected: list[Any]) -> list[str]:
    fixed: list[str] = []
    for item in affected:
        if not isinstance(item, dict):
            continue
        for rng in item.get("ranges") or []:
            if not isinstance(rng, dict):
                continue
            for evt in rng.get("events") or []:
                if isinstance(evt, dict) and evt.get("fixed"):
                    fixed.append(str(evt["fixed"]))
    return fixed


class OsvConnector:
    """Collect OSV.dev advisories via /v1/querybatch + bounded /v1/vulns/{id}."""

    source_id = "osv"

    def __init__(self, *, batch_size: int = 24, max_vulns_per_run: int = 250) -> None:
        self._batch_size = batch_size
        self._max_vulns_per_run = max_vulns_per_run

    def collect(
        self,
        *,
        client: IngestHttpClient,
        targets: tuple[PackageTarget, ...],
    ) -> ConnectorBatchResult:
        result = ConnectorBatchResult(source=self.source_id)
        if not targets:
            return result

        advisory_targets: dict[str, list[PackageTarget]] = {}

        for start in range(0, len(targets), self._batch_size):
            chunk = targets[start : start + self._batch_size]
            queries = [
                {
                    "package": {
                        "ecosystem": _osv_ecosystem(t.ecosystem),
                        "name": t.canonical_name,
                    }
                }
                for t in chunk
            ]
            batch_id = f"batch_{start}_{start + len(chunk) - 1}"
            fetch = client.request(
                method="POST",
                source=self.source_id,
                endpoint_category="querybatch",
                entity_id=batch_id,
                url=f"{OSV_BASE}/querybatch",
                json_body={"queries": queries},
                use_cache=False,
            )

            if fetch.outcome != HttpOutcome.SUCCESS or not isinstance(fetch.json_data, dict):
                err = fetch.error_message or fetch.outcome.value
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="querybatch",
                        entity_id=batch_id,
                        ecosystem="cross",
                        fetch_result=fetch,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{batch_id}: {err}")
                continue

            results_list = fetch.json_data.get("results")
            if not isinstance(results_list, list):
                err = "Missing 'results' list in OSV querybatch response"
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="querybatch",
                        entity_id=batch_id,
                        ecosystem="cross",
                        fetch_result=fetch,
                        validation_error=err,
                    )
                )
                result.errors.append(f"{batch_id}: {err}")
                continue

            batch_vulns_found = 0
            for tgt, entry in zip(chunk, results_list, strict=False):
                vulns = entry.get("vulns") if isinstance(entry, dict) else None
                if not isinstance(vulns, list):
                    continue
                for v in vulns:
                    if isinstance(v, dict) and v.get("id"):
                        adv_id = str(v["id"])
                        advisory_targets.setdefault(adv_id, []).append(tgt)
                        batch_vulns_found += 1

            result.observations.append(
                SourceObservation(
                    source=self.source_id,
                    endpoint_category="querybatch",
                    entity_id=batch_id,
                    ecosystem="cross",
                    fetch_result=fetch,
                    parsed_record={
                        "batch_id": batch_id,
                        "queried_packages": len(chunk),
                        "advisory_hits": batch_vulns_found,
                    },
                )
            )

        # Fetch full advisory details up to bounded max_vulns_per_run
        for idx, (adv_id, linked_targets) in enumerate(sorted(advisory_targets.items())):
            if idx >= self._max_vulns_per_run:
                result.errors.append(
                    "Advisory detail fetch truncated at "
                    f"max_vulns_per_run={self._max_vulns_per_run}"
                )
                break
            vuln_url = f"{OSV_BASE}/vulns/{quote(adv_id, safe='')}"
            v_fetch = client.request(
                source=self.source_id,
                endpoint_category="vuln_detail",
                entity_id=adv_id,
                url=vuln_url,
                use_cache=True,
            )
            if v_fetch.outcome != HttpOutcome.SUCCESS or not isinstance(v_fetch.json_data, dict):
                err = v_fetch.error_message or v_fetch.outcome.value
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="vuln_detail",
                        entity_id=adv_id,
                        ecosystem=linked_targets[0].ecosystem,
                        fetch_result=v_fetch,
                        validation_error=err,
                    )
                )
                continue

            vdata = v_fetch.json_data
            raw_affected = vdata.get("affected")
            affected: list[Any] = raw_affected if isinstance(raw_affected, list) else []
            raw_sev = vdata.get("severity")
            severity_list: list[Any] = raw_sev if isinstance(raw_sev, list) else []
            raw_db = vdata.get("database_specific")
            db_spec: dict[str, Any] = raw_db if isinstance(raw_db, dict) else {}
            raw_cwes = db_spec.get("cwe_ids")
            cwes: list[Any] = raw_cwes if isinstance(raw_cwes, list) else []
            severity_label = "UNKNOWN"
            if db_spec.get("severity"):
                severity_label = str(db_spec["severity"]).upper()

            primary_target = linked_targets[0]
            result.observations.append(
                SourceObservation(
                    source=self.source_id,
                    endpoint_category="vuln_detail",
                    entity_id=adv_id,
                    ecosystem=primary_target.ecosystem,
                    fetch_result=v_fetch,
                    parsed_record={
                        "advisory_id": str(vdata.get("id") or adv_id),
                        "aliases": [str(a) for a in (vdata.get("aliases") or [])],
                        "affected_packages": [
                            {"ecosystem": t.ecosystem, "package_name": t.canonical_name}
                            for t in linked_targets
                        ],
                        "published_at_utc": vdata.get("published"),
                        "modified_at_utc": vdata.get("modified"),
                        "severity_label": severity_label,
                        "severity_vectors": severity_list,
                        "fixed_versions": _extract_fixed_versions(affected),
                        "cwe_ids": [str(c) for c in cwes],
                        "references": vdata.get("references") or [],
                        "affected": affected,
                    },
                )
            )

        return result
