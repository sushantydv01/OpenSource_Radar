"""Command-line interface (`osr-ingest`) for Phase 3.2 ingestion."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from radar.config.logging import configure_logging
from radar.ingest.config import ALL_SOURCES, ExecutionMode, IngestConfig, SourceId
from radar.ingest.manifest import RunStatus, read_manifest
from radar.ingest.registry import build_collection_plan
from radar.ingest.runner import run_ingestion
from radar.ingest.validation import verify_manifest_checksums


def _parse_sources(raw: str | None) -> tuple[SourceId, ...]:
    if not raw:
        return ALL_SOURCES
    return tuple(SourceId(part.strip()) for part in raw.split(",") if part.strip())


def _parse_packages(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="osr-ingest",
        description="OpenSource Radar Phase 3.2 ingestion CLI (defaults to safe dry-run).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd_name in ("plan", "dry-run"):
        p = sub.add_parser(
            cmd_name, help="Validate universe and print collection plan (no writes)."
        )
        p.add_argument("--sources", default=None, help="Comma-separated source IDs.")
        p.add_argument("--packages", default=None, help="Comma-separated package names.")
        p.add_argument("--data-dir", type=Path, default=Path("data"))

    run_p = sub.add_parser("run", help="Execute dry_run, limited, or full ingestion.")
    run_p.add_argument(
        "--mode",
        choices=[m.value for m in ExecutionMode],
        default=ExecutionMode.DRY_RUN.value,
    )
    run_p.add_argument("--sources", default=None, help="Comma-separated source IDs.")
    run_p.add_argument("--packages", default=None, help="Comma-separated package subset.")
    run_p.add_argument("--limited-count", type=int, default=5)
    run_p.add_argument("--data-dir", type=Path, default=Path("data"))

    val_p = sub.add_parser("validate", help="Verify manifest checksums and Bronze Parquet files.")
    val_p.add_argument("--run-id", required=True)
    val_p.add_argument("--data-dir", type=Path, default=Path("data"))

    insp_p = sub.add_parser("inspect", help="Print a run manifest summary.")
    insp_p.add_argument("--run-id", required=True)
    insp_p.add_argument("--data-dir", type=Path, default=Path("data"))

    return parser


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = build_parser().parse_args(argv)

    if args.command in {"plan", "dry-run"}:
        cfg = IngestConfig(
            mode=ExecutionMode.DRY_RUN,
            sources=_parse_sources(args.sources),
            package_subset=_parse_packages(args.packages),
            data_dir=args.data_dir,
        )
        plan = build_collection_plan(cfg)
        print(
            json.dumps(
                {
                    "mode": plan.mode.value,
                    "approved_targets": len(plan.targets),
                    "excluded_count": plan.excluded_count,
                    "sources": [s.value for s in plan.sources],
                    "estimated_requests_by_source": plan.estimated_requests_by_source,
                    "total_estimated_requests": plan.total_estimated_requests,
                },
                indent=2,
            )
        )
        return 0

    if args.command == "run":
        cfg = IngestConfig(
            mode=ExecutionMode(args.mode),
            sources=_parse_sources(args.sources),
            package_subset=_parse_packages(args.packages),
            limited_count=args.limited_count,
            data_dir=args.data_dir,
        )
        plan, manifest = run_ingestion(cfg)
        print(
            json.dumps(
                {
                    "run_id": manifest.run_id,
                    "mode": manifest.mode,
                    "status": manifest.status.value,
                    "targets": len(plan.targets),
                    "sources_completed": manifest.sources_completed,
                    "sources_failed": manifest.sources_failed,
                    "raw_files_created": manifest.raw_files_created,
                    "bronze_files_created": manifest.bronze_files_created,
                    "total_api_requests": manifest.total_api_requests,
                    "peak_memory_mb": manifest.peak_memory_mb,
                },
                indent=2,
            )
        )
        return (
            0
            if manifest.status in {RunStatus.PLANNED, RunStatus.PUBLISHED, RunStatus.PARTIAL}
            else 1
        )

    if args.command == "validate":
        manifest_path = args.data_dir / "manifests" / "runs" / f"{args.run_id}.json"
        manifest = read_manifest(manifest_path)
        mismatches = verify_manifest_checksums(
            args.data_dir / "bronze", manifest.snapshot_date, manifest.file_checksums
        )
        print(
            json.dumps(
                {
                    "run_id": manifest.run_id,
                    "status": manifest.status.value,
                    "mismatches": mismatches,
                },
                indent=2,
            )
        )
        return 0 if not mismatches else 1

    if args.command == "inspect":
        manifest_path = args.data_dir / "manifests" / "runs" / f"{args.run_id}.json"
        manifest = read_manifest(manifest_path)
        print(manifest.model_dump_json(indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
