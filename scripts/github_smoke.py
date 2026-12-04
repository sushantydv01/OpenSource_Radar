#!/usr/bin/env python3
"""Controlled GitHub REST API smoke-verification runner (Phase 3.1).

Uses GITHUB_TOKEN from the environment when present (e.g. GitHub Actions)
and never logs, prints, or serializes token values.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from radar.ingest.github_smoke import (
    GitHubRateLimitResponse,
    GitHubRepositoryResponse,
    GitHubSmokeClient,
    SmokeRequestEvidence,
    SmokeRunSummary,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MAPPING_CSV = (
    REPO_ROOT / "docs/research/phase-1/r4_package_registries/repository_mapping.csv"
)

SAMPLE_PACKAGE_KEYS: tuple[tuple[str, str], ...] = (
    ("npm", "react"),
    ("npm", "vite"),
    ("npm", "zod"),
    ("pypi", "fastapi"),
    ("pypi", "pydantic"),
)


def load_sample_repos(mapping_csv: Path) -> list[tuple[str, str, str]]:
    """Resolve the representative sample directly from repository_mapping.csv."""
    with mapping_csv.open("r", encoding="utf-8", newline="") as f:
        rows = {(r["ecosystem"].strip(), r["package_name"].strip()): r for r in csv.DictReader(f)}

    samples: list[tuple[str, str, str]] = []
    for eco, pkg in SAMPLE_PACKAGE_KEYS:
        row = rows[(eco, pkg)]
        owner_repo = row["normalized_github_owner_repo"].strip()
        samples.append((eco, pkg, owner_repo))
    return samples


def run_smoke(
    *,
    mapping_csv: Path,
    output_path: Path | None,
    include_payload: bool,
) -> int:
    """Execute controlled GitHub smoke requests and emit sanitized JSON evidence."""
    token = os.environ.get("GITHUB_TOKEN") or None
    auth_mode = "github_token" if token else "unauthenticated"
    samples = load_sample_repos(mapping_csv)
    evidence: list[SmokeRequestEvidence] = []

    with GitHubSmokeClient(token=token) as client:
        # 1. Rate-limit endpoint
        evidence.append(
            client.request_json(
                endpoint_category="rate_limit",
                endpoint_path="/rate_limit",
                schema_model=GitHubRateLimitResponse,
                include_payload=include_payload,
            )
        )

        # 2. Representative repository endpoints (initial 200)
        for eco, pkg, owner_repo in samples:
            evidence.append(
                client.request_json(
                    endpoint_category=f"repository:{eco}:{pkg}",
                    endpoint_path=f"/repos/{owner_repo}",
                    schema_model=GitHubRepositoryResponse,
                    include_payload=include_payload,
                )
            )

        # 3. Conditional ETag requests for one npm monorepo and one PyPI standalone repo
        for eco, pkg, owner_repo in (samples[1], samples[3]):
            evidence.append(
                client.request_json(
                    endpoint_category=f"repository_conditional:{eco}:{pkg}",
                    endpoint_path=f"/repos/{owner_repo}",
                    schema_model=GitHubRepositoryResponse,
                    use_cached_etag=True,
                    include_payload=False,
                )
            )

        # 4. Controlled negative 404 check
        evidence.append(
            client.request_json(
                endpoint_category="negative_404",
                endpoint_path="/repos/sushantydv01/__nonexistent_radar_probe__",
                schema_model=GitHubRepositoryResponse,
                include_payload=False,
            )
        )

    passed = 0
    for item in evidence:
        if item.endpoint_category == "negative_404":
            if item.http_status == 404:
                passed += 1
        elif item.endpoint_category.startswith("repository_conditional:"):
            if item.http_status in {304, 200} and item.schema_valid:
                passed += 1
        elif item.http_status == 200 and item.schema_valid:
            passed += 1

    summary = SmokeRunSummary(
        generated_at_utc=datetime.now(UTC),
        auth_mode=auth_mode,
        total_requests=len(evidence),
        passed_requests=passed,
        evidence=evidence,
    )

    payload_json = summary.model_dump_json(indent=2)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(payload_json + "\n", encoding="utf-8")

    print(f"GitHub smoke run ({auth_mode}): {passed}/{len(evidence)} checks passed.")
    for item in evidence:
        print(
            f"  - {item.endpoint_category} ({item.endpoint_path}): "
            f"status={item.http_status}, schema_valid={item.schema_valid}, "
            f"etag_present={bool(item.etag)}, remaining={item.ratelimit_remaining}, "
            f"latency_ms={item.response_time_ms}"
        )

    return 0 if passed == len(evidence) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Run controlled GitHub REST API smoke check.")
    parser.add_argument("--mapping-csv", type=Path, default=DEFAULT_MAPPING_CSV)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--include-payload", action="store_true")
    args = parser.parse_args()
    return run_smoke(
        mapping_csv=args.mapping_csv,
        output_path=args.output,
        include_payload=args.include_payload,
    )


if __name__ == "__main__":
    sys.exit(main())
