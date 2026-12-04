# OpenSource Radar — Raw & Bronze Data Dictionary (Phase 3.2)

## 1. Raw Layer (`data/raw/`)

- **Layout:** `data/raw/{source}/observation_date=YYYY-MM-DD/run_id={run_id}/{entity_hash}.json.gz` + `{entity_hash}.meta.json`.
- **Immutability:** Append-only; existing `.json.gz` and `.meta.json` files are never overwritten.
- **HTTP 304 Handling:** Writes `.meta.json` referencing `reused_from_sha256` and `reused_from_raw_path` without fabricating a new `.json.gz`.

## 2. Bronze Datasets (`data/bronze/{dataset}/snapshot_date=YYYY-MM-DD/part-000.parquet`)

All 8 datasets use **ZSTD (level 3)** Parquet compression, `pa.timestamp('us', tz='UTC')` timestamps, and the mandatory provenance envelope (`source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `pipeline_run_id`, `schema_version`, `snapshot_type`, `dq_status`), defined in [`src/radar/ingest/bronze/schemas.py`](../../../src/radar/ingest/bronze/schemas.py):

1. `bronze_repository` (`bronze_repo_key`, `mapped_owner_repo`, `repo_id`, `stargazers_count`, `open_issues_and_prs_count`, `license_spdx`, `created_at_utc`, `source_updated_at_utc`, `pushed_at_utc`, `observed_at_utc`)
2. `bronze_package` (`bronze_package_key`, `ecosystem`, `canonical_name`, `purl`, `latest_version`, `downloads_value`, `downloads_rejected_sentinel`, `observed_at_utc`)
3. `bronze_package_release` (`bronze_release_key`, `ecosystem`, `canonical_name`, `version`, `published_at_utc`, `is_deprecated_or_yanked`)
4. `bronze_dependency_declaration` (`bronze_decl_key`, `ecosystem`, `canonical_name`, `dependency_type`, `target_name`, `version_spec`, `declaration_source`)
5. `bronze_dependency_edge` (`bronze_edge_key`, `ecosystem`, `root_package`, `root_version`, `completeness_state`, `graph_truncated`, `depth`, `target_name`, `target_version`)
6. `bronze_vulnerability_advisory` (`bronze_advisory_key`, `advisory_id`, `aliases_json`, `affected_packages_json`, `severity_label`, `fixed_versions_json`, `cwe_ids_json`)
7. `bronze_source_observation` (`observation_key`, `source`, `endpoint_category`, `entity_id`, `outcome`, `attempts`, `latency_ms`, `raw_file_path`, `reused_from_sha256`)
8. `bronze_ingestion_error` (`error_key`, `source`, `endpoint_category`, `entity_id`, `outcome`, `error_message`)

Inspect any Bronze Parquet file with DuckDB (`memory_limit='1GB'`, `threads=4`):
```bash
uv run python -c "from radar.warehouse.duckdb_config import create_bounded_connection; c=create_bounded_connection(); print(c.execute(\"SELECT COUNT(*) FROM read_parquet('data/bronze/bronze_package/*/*.parquet')\").fetchone())"
```
