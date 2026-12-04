"""Connector 4: deps.dev v3 package, version, dependencies, and requirements collector."""

from __future__ import annotations

from collections import deque
from enum import StrEnum
from typing import Any
from urllib.parse import quote

from radar.ingest.http_client import HttpOutcome, IngestHttpClient
from radar.ingest.registry import PackageTarget
from radar.ingest.sources.base import ConnectorBatchResult, SourceObservation

DEPS_DEV_BASE = "https://api.deps.dev/v3"


class DepsDevCompleteness(StrEnum):
    """Mandatory deps.dev completeness states."""

    RESOLVED = "RESOLVED"
    DECLARED_ONLY = "DECLARED_ONLY"
    STALE_RESOLVED = "STALE_RESOLVED"
    UNAVAILABLE = "UNAVAILABLE"


def _deps_dev_system(ecosystem: str) -> str:
    return "NPM" if ecosystem == "npm" else "PYPI"


def _encode_pkg(name: str) -> str:
    return quote(name, safe="")


def _bound_dependency_graph(
    *,
    nodes_raw: list[dict[str, Any]],
    edges_raw: list[dict[str, Any]],
    max_depth: int,
    max_nodes: int,
    max_edges: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Extract bounded, deduplicated subgraph up to max_depth via BFS from root (index 0)."""
    if not nodes_raw:
        return [], [], False

    adj: dict[int, list[tuple[int, str]]] = {}
    for edge in edges_raw:
        if not isinstance(edge, dict):
            continue
        from_idx = edge.get("fromNode")
        to_idx = edge.get("toNode")
        req = str(edge.get("requirement") or "")
        if isinstance(from_idx, int) and isinstance(to_idx, int):
            adj.setdefault(from_idx, []).append((to_idx, req))

    truncated = False
    visited_depth: dict[int, int] = {0: 0}
    queue: deque[tuple[int, int]] = deque([(0, 0)])
    kept_nodes: list[dict[str, Any]] = []
    kept_edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[int, int, str]] = set()

    while queue:
        idx, depth = queue.popleft()
        if idx < 0 or idx >= len(nodes_raw):
            continue
        node = nodes_raw[idx]
        vk = node.get("versionKey") if isinstance(node, dict) else {}
        if not isinstance(vk, dict):
            vk = {}
        kept_nodes.append(
            {
                "node_index": idx,
                "depth": depth,
                "system": vk.get("system"),
                "name": vk.get("name"),
                "version": vk.get("version"),
                "relation": node.get("relation") if isinstance(node, dict) else None,
            }
        )
        if depth >= max_depth:
            if adj.get(idx):
                truncated = True
            continue
        for nxt, req in adj.get(idx, []):
            edge_key = (idx, nxt, req)
            if edge_key not in seen_edges:
                if len(kept_edges) >= max_edges:
                    truncated = True
                    break
                seen_edges.add(edge_key)
                kept_edges.append(
                    {"from_node": idx, "to_node": nxt, "requirement": req, "depth": depth + 1}
                )
            if nxt not in visited_depth:
                if len(visited_depth) >= max_nodes:
                    truncated = True
                    continue
                visited_depth[nxt] = depth + 1
                queue.append((nxt, depth + 1))

    return kept_nodes, kept_edges, truncated


class DepsDevConnector:
    """Collect deps.dev v3 package, bounded dependency graph, and fallback requirements."""

    source_id = "deps_dev"

    def __init__(
        self,
        *,
        max_depth: int = 2,
        max_nodes: int = 2500,
        max_edges: int = 10000,
    ) -> None:
        self._max_depth = max_depth
        self._max_nodes = max_nodes
        self._max_edges = max_edges

    def collect(
        self,
        *,
        client: IngestHttpClient,
        targets: tuple[PackageTarget, ...],
    ) -> ConnectorBatchResult:
        result = ConnectorBatchResult(source=self.source_id)

        for target in targets:
            system = _deps_dev_system(target.ecosystem)
            enc_pkg = _encode_pkg(target.canonical_name)
            pkg_url = f"{DEPS_DEV_BASE}/systems/{system}/packages/{enc_pkg}"

            pkg_fetch = client.request(
                source=self.source_id,
                endpoint_category="package_meta",
                entity_id=target.target_id,
                url=pkg_url,
                use_cache=True,
            )

            if pkg_fetch.outcome == HttpOutcome.NOT_MODIFIED:
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="package_meta",
                        entity_id=target.target_id,
                        ecosystem=target.ecosystem,
                        fetch_result=pkg_fetch,
                        notes="HTTP 304 Not Modified",
                    )
                )
                continue

            if pkg_fetch.outcome != HttpOutcome.SUCCESS or not isinstance(
                pkg_fetch.json_data, dict
            ):
                err = pkg_fetch.error_message or pkg_fetch.outcome.value
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="package_meta",
                        entity_id=target.target_id,
                        ecosystem=target.ecosystem,
                        fetch_result=pkg_fetch,
                        parsed_record={
                            "ecosystem": target.ecosystem,
                            "package_name": target.canonical_name,
                            "version": None,
                            "completeness_state": DepsDevCompleteness.UNAVAILABLE.value,
                            "api_status": pkg_fetch.http_status,
                            "nodes": [],
                            "edges": [],
                            "declared_requirements": [],
                            "graph_truncated": False,
                        },
                        validation_error=err,
                    )
                )
                result.errors.append(f"{target.target_id}: {err}")
                continue

            versions = pkg_fetch.json_data.get("versions")
            default_ver = self._pick_default_version(versions)
            result.observations.append(
                SourceObservation(
                    source=self.source_id,
                    endpoint_category="package_meta",
                    entity_id=target.target_id,
                    ecosystem=target.ecosystem,
                    fetch_result=pkg_fetch,
                    parsed_record={
                        "ecosystem": target.ecosystem,
                        "package_name": target.canonical_name,
                        "default_version": default_ver,
                        "version_count": len(versions) if isinstance(versions, list) else 0,
                    },
                )
            )

            if not default_ver:
                continue

            enc_ver = quote(default_ver, safe="")
            dep_url = (
                f"{DEPS_DEV_BASE}/systems/{system}/packages/{enc_pkg}"
                f"/versions/{enc_ver}:dependencies"
            )
            dep_fetch = client.request(
                source=self.source_id,
                endpoint_category="dependencies",
                entity_id=f"{target.target_id}@{default_ver}",
                url=dep_url,
                use_cache=True,
            )

            if dep_fetch.outcome == HttpOutcome.SUCCESS and isinstance(dep_fetch.json_data, dict):
                nodes_raw = dep_fetch.json_data.get("nodes") or []
                edges_raw = dep_fetch.json_data.get("edges") or []
                nodes, edges, truncated = _bound_dependency_graph(
                    nodes_raw=nodes_raw if isinstance(nodes_raw, list) else [],
                    edges_raw=edges_raw if isinstance(edges_raw, list) else [],
                    max_depth=self._max_depth,
                    max_nodes=self._max_nodes,
                    max_edges=self._max_edges,
                )
                result.observations.append(
                    SourceObservation(
                        source=self.source_id,
                        endpoint_category="dependencies",
                        entity_id=f"{target.target_id}@{default_ver}",
                        ecosystem=target.ecosystem,
                        fetch_result=dep_fetch,
                        parsed_record={
                            "ecosystem": target.ecosystem,
                            "package_name": target.canonical_name,
                            "version": default_ver,
                            "completeness_state": DepsDevCompleteness.RESOLVED.value,
                            "api_status": 200,
                            "max_depth": self._max_depth,
                            "graph_truncated": truncated,
                            "nodes": nodes,
                            "edges": edges,
                            "declared_requirements": [],
                        },
                    )
                )
                continue

            # Lag fallback on 404: fetch :requirements -> DECLARED_ONLY (never treated as resolved!)
            if dep_fetch.outcome == HttpOutcome.NOT_FOUND:
                req_url = (
                    f"{DEPS_DEV_BASE}/systems/{system}/packages/{enc_pkg}"
                    f"/versions/{enc_ver}:requirements"
                )
                req_fetch = client.request(
                    source=self.source_id,
                    endpoint_category="requirements",
                    entity_id=f"{target.target_id}@{default_ver}",
                    url=req_url,
                    use_cache=True,
                )
                if req_fetch.outcome == HttpOutcome.SUCCESS and isinstance(
                    req_fetch.json_data, dict
                ):
                    reqs = self._extract_requirements(target.ecosystem, req_fetch.json_data)
                    result.observations.append(
                        SourceObservation(
                            source=self.source_id,
                            endpoint_category="requirements",
                            entity_id=f"{target.target_id}@{default_ver}",
                            ecosystem=target.ecosystem,
                            fetch_result=req_fetch,
                            parsed_record={
                                "ecosystem": target.ecosystem,
                                "package_name": target.canonical_name,
                                "version": default_ver,
                                "completeness_state": DepsDevCompleteness.DECLARED_ONLY.value,
                                "api_status": 200,
                                "max_depth": 0,
                                "graph_truncated": False,
                                "nodes": [],
                                "edges": [],
                                "declared_requirements": reqs,
                            },
                            notes="deps.dev :dependencies returned 404; fell back to :requirements",
                        )
                    )
                    continue

            result.observations.append(
                SourceObservation(
                    source=self.source_id,
                    endpoint_category="dependencies",
                    entity_id=f"{target.target_id}@{default_ver}",
                    ecosystem=target.ecosystem,
                    fetch_result=dep_fetch,
                    parsed_record={
                        "ecosystem": target.ecosystem,
                        "package_name": target.canonical_name,
                        "version": default_ver,
                        "completeness_state": DepsDevCompleteness.UNAVAILABLE.value,
                        "api_status": dep_fetch.http_status,
                        "max_depth": 0,
                        "graph_truncated": False,
                        "nodes": [],
                        "edges": [],
                        "declared_requirements": [],
                    },
                    validation_error=dep_fetch.error_message or dep_fetch.outcome.value,
                )
            )

        return result

    @staticmethod
    def _pick_default_version(versions: Any) -> str | None:
        if not isinstance(versions, list) or not versions:
            return None
        for entry in versions:
            if isinstance(entry, dict) and entry.get("isDefault"):
                vk = entry.get("versionKey")
                if isinstance(vk, dict) and vk.get("version"):
                    return str(vk["version"])
        last = versions[-1]
        if isinstance(last, dict):
            vk = last.get("versionKey")
            if isinstance(vk, dict) and vk.get("version"):
                return str(vk["version"])
        return None

    @staticmethod
    def _extract_requirements(ecosystem: str, payload: dict[str, Any]) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        if ecosystem == "npm":
            npm_block = payload.get("npm")
            if isinstance(npm_block, dict):
                for section, dep_type in (
                    ("dependencies", "RUNTIME"),
                    ("devDependencies", "DEV"),
                    ("peerDependencies", "PEER"),
                    ("optionalDependencies", "OPTIONAL"),
                ):
                    sec_map = npm_block.get(section)
                    if isinstance(sec_map, dict):
                        for name, spec in sec_map.items():
                            out.append(
                                {
                                    "dependency_type": dep_type,
                                    "target_name": str(name),
                                    "version_spec": str(spec),
                                }
                            )
        else:
            pypi_block = payload.get("pypi")
            if isinstance(pypi_block, dict):
                reqs = pypi_block.get("requiresDist")
                if isinstance(reqs, list):
                    for req in reqs:
                        out.append(
                            {
                                "dependency_type": "RUNTIME",
                                "target_name": str(req).split(";", 1)[0].strip(),
                                "version_spec": str(req),
                            }
                        )
        return out
