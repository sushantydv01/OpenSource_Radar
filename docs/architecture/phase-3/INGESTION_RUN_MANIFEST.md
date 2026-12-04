# OpenSource Radar — Ingestion Run Manifest Specification (Phase 3.2)

Run manifests are stored atomically in `data/manifests/runs/{run_id}.json`, with `data/manifests/latest_valid.json` pointing to the latest validated run.

- **Run States (`RunStatus`):** `PLANNED` -> `RUNNING` -> `VALIDATED` -> `PUBLISHED` (or `PARTIAL` / `FAILED`).
- **Key Fields (`RunManifest`):** `run_id`, `mode`, `snapshot_date`, `snapshot_type` (`T0_BASELINE` or `FORWARD_SNAPSHOT`), `started_at_utc`, `finished_at_utc`, `trigger`, `git_commit`, `python_version`, `schema_version`, `package_universe_version`, `sources_requested`, `sources_completed`, `sources_failed`, `records_collected`, `records_rejected`, `raw_files_created`, `bronze_files_created`, `file_checksums` (SHA-256 per Bronze dataset), `total_api_requests`, `http_status_distribution`, `rate_limit_observations`, `validation_results`, `status`, `failure_reason`, `peak_memory_mb`.
- **CLI Inspection & Checksum Verification:**
  - `uv run osr-ingest inspect --run-id <RUN_ID>`
  - `uv run osr-ingest validate --run-id <RUN_ID>`
