"""Universe loader and collection-plan builder for the 48-package cohort."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

from radar.ingest.config import ExecutionMode, IngestConfig, SourceId
from radar.ingest.universe_validator import APPROVED_DECISIONS, validate_universe_and_mapping


def canonicalize_pypi_name(raw_name: str) -> str:
    """Apply PEP 503 PyPI name normalization."""
    return re.sub(r"[-_.]+", "-", raw_name.strip()).lower()


def build_purl(ecosystem: str, canonical_name: str) -> str:
    """Construct canonical Package URL (pURL) without version."""
    if ecosystem == "npm":
        if canonical_name.startswith("@"):
            scope, pkg = canonical_name.split("/", 1)
            return f"pkg:npm/{scope.replace('@', '%40')}/{pkg}"
        return f"pkg:npm/{canonical_name}"
    return f"pkg:pypi/{canonical_name}"


@dataclass(frozen=True)
class PackageTarget:
    """Approved package target with validated GitHub repository mapping."""

    ecosystem: str
    package_name: str
    canonical_name: str
    category: str
    cohort_decision: str
    github_owner_repo: str
    is_monorepo: bool
    monorepo_directory: str | None
    mapping_quality: str
    purl: str

    @property
    def target_id(self) -> str:
        return f"{self.ecosystem}:{self.package_name}"


@dataclass(frozen=True)
class CollectionPlan:
    """Deterministic execution plan produced before any network I/O."""

    mode: ExecutionMode
    sources: tuple[SourceId, ...]
    targets: tuple[PackageTarget, ...]
    excluded_count: int
    estimated_requests_by_source: dict[str, int]

    @property
    def total_estimated_requests(self) -> int:
        return sum(self.estimated_requests_by_source.values())


def load_approved_targets(
    universe_csv: Path,
    mapping_csv: Path,
) -> tuple[list[PackageTarget], int]:
    """Validate CSVs and return the 48 approved PackageTarget records."""
    report = validate_universe_and_mapping(universe_csv, mapping_csv)
    if not report.is_valid:
        raise ValueError(f"Universe validation failed: {'; '.join(report.errors)}")

    with universe_csv.open("r", encoding="utf-8", newline="") as f:
        u_rows = {(r["ecosystem"].strip(), r["package_name"].strip()): r for r in csv.DictReader(f)}

    with mapping_csv.open("r", encoding="utf-8", newline="") as f:
        m_rows = {(r["ecosystem"].strip(), r["package_name"].strip()): r for r in csv.DictReader(f)}

    targets: list[PackageTarget] = []
    for key, u_row in u_rows.items():
        eco, pkg = key
        decision = (u_row.get("cohort_decision") or "").strip()
        if decision not in APPROVED_DECISIONS:
            continue
        m_row = m_rows[key]
        raw_canonical = (u_row.get("canonical_name") or pkg).strip()
        canonical = canonicalize_pypi_name(raw_canonical) if eco == "pypi" else raw_canonical
        monorepo_dir = (m_row.get("monorepo_directory") or "").strip() or None
        targets.append(
            PackageTarget(
                ecosystem=eco,
                package_name=pkg,
                canonical_name=canonical,
                category=(u_row.get("category") or "").strip(),
                cohort_decision=decision,
                github_owner_repo=(m_row.get("normalized_github_owner_repo") or "").strip(),
                is_monorepo=monorepo_dir is not None,
                monorepo_directory=monorepo_dir,
                mapping_quality=(m_row.get("mapping_quality") or "").strip(),
                purl=build_purl(eco, canonical),
            )
        )

    return targets, report.excluded_count


def select_targets(targets: list[PackageTarget], config: IngestConfig) -> tuple[PackageTarget, ...]:
    """Select targets according to execution mode and optional package_subset."""
    if config.package_subset:
        wanted = {s.strip() for s in config.package_subset if s.strip()}
        selected = [t for t in targets if t.target_id in wanted or t.package_name in wanted]
        if not selected:
            raise ValueError(f"No approved targets matched package_subset={config.package_subset}")
        return tuple(selected)

    if config.mode == ExecutionMode.LIMITED:
        # Balanced sample across npm & PyPI
        npm_targets = [t for t in targets if t.ecosystem == "npm"]
        pypi_targets = [t for t in targets if t.ecosystem == "pypi"]
        half = max(1, config.limited_count // 2)
        chosen: list[PackageTarget] = []
        chosen.extend(npm_targets[:half])
        chosen.extend(pypi_targets[: config.limited_count - len(chosen)])
        return tuple(chosen[: config.limited_count])

    return tuple(targets)


def build_collection_plan(config: IngestConfig) -> CollectionPlan:
    """Validate universe and build deterministic request plan without network I/O."""
    all_targets, excluded_count = load_approved_targets(config.universe_csv, config.mapping_csv)
    selected = select_targets(all_targets, config)
    n_total = len(selected)
    n_npm = sum(1 for t in selected if t.ecosystem == "npm")
    n_pypi = sum(1 for t in selected if t.ecosystem == "pypi")

    estimates: dict[str, int] = {}
    for src in config.sources:
        if src == SourceId.GITHUB:
            estimates[src.value] = n_total
        elif src == SourceId.NPM:
            estimates[src.value] = n_npm
        elif src == SourceId.PYPI:
            estimates[src.value] = n_pypi
        elif src == SourceId.DEPS_DEV:
            estimates[src.value] = n_total * 2  # package + dependencies/requirements
        elif src == SourceId.OSV:
            batches = (n_total + config.osv_batch_size - 1) // config.osv_batch_size
            estimates[src.value] = max(1, batches) if n_total > 0 else 0

    return CollectionPlan(
        mode=config.mode,
        sources=config.sources,
        targets=selected,
        excluded_count=excluded_count,
        estimated_requests_by_source=estimates,
    )
