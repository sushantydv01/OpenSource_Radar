"""Validation for the Phase 1 48-package universe and repository mapping CSVs."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

OWNER_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
APPROVED_DECISIONS = frozenset({"INCLUDED", "REPLACEMENT_INCLUDED"})
EXCLUDED_DECISIONS = frozenset({"EXCLUDED_DEPRECATED", "EXCLUDED_PLACEHOLDER"})
VALID_ECOSYSTEMS = frozenset({"npm", "pypi"})


@dataclass(frozen=True)
class UniverseValidationReport:
    """Structured summary of the 48-package universe and repository mapping check."""

    total_rows: int
    approved_count: int
    excluded_count: int
    npm_approved_count: int
    pypi_approved_count: int
    monorepo_count: int
    warnings: tuple[str, ...]
    errors: tuple[str, ...]

    @property
    def is_valid(self) -> bool:
        """Return True when zero validation errors were detected."""
        return len(self.errors) == 0


def validate_universe_and_mapping(
    universe_csv: Path,
    mapping_csv: Path,
) -> UniverseValidationReport:
    """Validate the approved 48-package cohort and its GitHub repository mappings."""
    with universe_csv.open("r", encoding="utf-8", newline="") as f:
        universe_rows = list(csv.DictReader(f))

    with mapping_csv.open("r", encoding="utf-8", newline="") as f:
        mapping_rows = list(csv.DictReader(f))

    errors: list[str] = []
    warnings: list[str] = []

    if len(universe_rows) != len(mapping_rows):
        errors.append(
            f"Row count mismatch: universe={len(universe_rows)}, mapping={len(mapping_rows)}"
        )

    universe_by_key: dict[tuple[str, str], dict[str, str]] = {}
    for row in universe_rows:
        eco = (row.get("ecosystem") or "").strip()
        pkg = (row.get("package_name") or "").strip()
        if eco not in VALID_ECOSYSTEMS:
            errors.append(f"Invalid ecosystem '{eco}' for package '{pkg}'")
        if not pkg:
            errors.append("Empty package_name in universe CSV")
        key = (eco, pkg)
        if key in universe_by_key:
            errors.append(f"Duplicate (ecosystem, package_name) in universe CSV: {key}")
        universe_by_key[key] = row

    mapping_by_key: dict[tuple[str, str], dict[str, str]] = {}
    for row in mapping_rows:
        eco = (row.get("ecosystem") or "").strip()
        pkg = (row.get("package_name") or "").strip()
        key = (eco, pkg)
        if key in mapping_by_key:
            errors.append(f"Duplicate (ecosystem, package_name) in mapping CSV: {key}")
        mapping_by_key[key] = row

    if set(universe_by_key) != set(mapping_by_key):
        errors.append("Package key set mismatch between universe CSV and mapping CSV")

    approved_count = 0
    excluded_count = 0
    npm_approved = 0
    pypi_approved = 0
    monorepo_count = 0
    seen_repos: dict[str, tuple[str, str]] = {}

    for key, u_row in universe_by_key.items():
        eco, pkg = key
        m_row = mapping_by_key.get(key, {})
        decision = (u_row.get("cohort_decision") or "").strip()
        m_decision = (m_row.get("cohort_decision") or "").strip()

        if decision != m_decision:
            errors.append(
                f"Decision mismatch for {key}: universe={decision!r} vs mapping={m_decision!r}"
            )

        if decision in EXCLUDED_DECISIONS:
            excluded_count += 1
            continue

        if decision not in APPROVED_DECISIONS:
            errors.append(f"Unexpected cohort_decision {decision!r} for {key}")
            continue

        approved_count += 1
        if eco == "npm":
            npm_approved += 1
        elif eco == "pypi":
            pypi_approved += 1

        u_repo = (u_row.get("github_owner_repo") or "").strip()
        m_repo = (m_row.get("normalized_github_owner_repo") or "").strip()

        if not u_repo or not m_repo:
            errors.append(f"Missing repository mapping for approved package {key}")
            continue

        if u_repo != m_repo:
            errors.append(
                f"Repository mismatch for {key}: universe={u_repo!r} vs mapping={m_repo!r}"
            )

        if not OWNER_REPO_RE.match(m_repo):
            errors.append(f"Invalid owner/repo format {m_repo!r} for {key}")

        repo_lower = m_repo.lower()
        if repo_lower in seen_repos:
            errors.append(
                f"Repository collision {m_repo!r} shared by {seen_repos[repo_lower]} and {key}"
            )
        else:
            seen_repos[repo_lower] = key

        monorepo_dir = (m_row.get("monorepo_directory") or "").strip()
        mapping_quality = (m_row.get("mapping_quality") or "").strip()
        flags = (u_row.get("flags_and_caveats") or "").strip()

        if monorepo_dir:
            monorepo_count += 1
            if mapping_quality != "MONOREPO":
                errors.append(
                    f"Monorepo directory {monorepo_dir!r} for {key} "
                    f"has mapping_quality={mapping_quality!r}"
                )
            if "MONOREPO(" not in flags:
                warnings.append(f"Monorepo {key} missing MONOREPO(...) flag in universe CSV")
        elif mapping_quality == "MONOREPO":
            errors.append(f"mapping_quality=MONOREPO for {key} but monorepo_directory is empty")

        if "REDIRECT" in flags or "MOVED" in flags:
            warnings.append(f"Redirect/rename note for {key}: {m_repo} ({flags})")

    if approved_count != 48:
        errors.append(f"Expected 48 approved packages, found {approved_count}")
    if npm_approved != 24:
        errors.append(f"Expected 24 approved npm packages, found {npm_approved}")
    if pypi_approved != 24:
        errors.append(f"Expected 24 approved PyPI packages, found {pypi_approved}")

    return UniverseValidationReport(
        total_rows=len(universe_rows),
        approved_count=approved_count,
        excluded_count=excluded_count,
        npm_approved_count=npm_approved,
        pypi_approved_count=pypi_approved,
        monorepo_count=monorepo_count,
        warnings=tuple(warnings),
        errors=tuple(errors),
    )
