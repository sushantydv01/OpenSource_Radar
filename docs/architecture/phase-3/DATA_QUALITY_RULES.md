# OpenSource Radar — Ingestion Data Quality Rules (Phase 3.2)

Implemented in [`src/radar/ingest/validation.py`](../../../src/radar/ingest/validation.py) (`run_bronze_quality_gates`):

| Check | Severity | Rule | Failure Action |
|---|---|---|---|
| `bronze_parquet_readability_and_checksums` | `CRITICAL` | All 8 Bronze ZSTD Parquet files exist, compute valid SHA-256, and match DuckDB `COUNT(*)`. | Abort promotion (`FAILED`) |
| `raw_bronze_observation_reconciliation` | `CRITICAL` | `bronze_source_observation` row count equals total Raw observations written. | Abort promotion (`FAILED`) |
| `package_universe_and_duplicate_check` | `CRITICAL` | Zero duplicate `(ecosystem, canonical_name)`; in `FULL` mode with `npm`+`pypi`, requires `48` total (`24` npm, `24` PyPI). | Abort promotion (`FAILED`) |
| `missing_value_and_sentinel_preservation` | `CRITICAL` | Zero negative `downloads_value` (`-1` sentinel rejected to `NULL`). | Abort promotion (`FAILED`) |
| `repository_duplicate_check` | `CRITICAL` | Zero duplicate `mapped_owner_repo` rows in `bronze_repository`. | Abort promotion (`FAILED`) |
| `source_completion_status` | `WARN` / `CRITICAL` | `WARN` if partial source failure (isolated); `CRITICAL` if all requested sources fail. | Isolate or abort |
