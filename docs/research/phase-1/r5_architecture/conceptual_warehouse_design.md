# Conceptual Data Warehouse & Storage Architecture

**Stream:** R5 — Senior Data Architect & Deployment Strategist  
**Date (UTC):** 2026-12-04  
**Scope:** Medallion storage layout (Raw JSON -> Bronze/Silver/Gold Parquet -> DuckDB analytical views), partitioning, schema evolution, deduplication, lineage, retention, and conceptual dimensional + snapshot schema.

---

## 1. Evidence Classification Legend

- `Verified through live API testing`
- `Verified through official documentation`
- `Inferred from evidence`
- `Recommended design decision`
- `Not verified`

---

## 2. End-to-End Storage Pipeline Assessment

```text
Upstream Public APIs (GitHub, deps.dev, OSV.dev, npm, PyPI)
   │
   ▼  [1. Raw Zone: Immutable Gzipped JSON + HTTP Sidecar Metadata]
raw/{source}/dt=YYYY-MM-DD/run_id={uuid}/{entity_hash}.json.gz
   │
   ▼  [2. Bronze Parquet: Typed Envelope + Raw JSON / Extracted Structs]
bronze/{source}/ecosystem={eco}/snapshot_date=YYYY-MM-DD/*.parquet
   │
   ▼  [3. Silver Parquet: Normalized, Validated, Deduplicated Entities]
silver/{table_name}/ecosystem={eco}/[snapshot_date=YYYY-MM-DD/]*.parquet
   │
   ▼  [4. Gold Parquet: Star Dimensions + Snapshot Facts + Risk Marts]
gold/{mart_table}/ecosystem={eco}/[snapshot_date=YYYY-MM-DD/]*.parquet
   │
   ▼  [5. DuckDB Analytical Views (read-only over Gold/Silver Parquet)]
radar.duckdb (lightweight views + optional materialized UI cache tables)
```

### Layer Rationale
1. **Raw Gzipped JSON (Immutable):** Preserves exact upstream responses verbatim for auditability, parser bug recovery, and schema-drift debugging. Using `gzip` reduces text JSON size significantly (e.g., `npm` packument `lodash` is `247,678` bytes uncompressed, `PyPI` Simple JSON `fastapi` is `395,663` bytes uncompressed — `Verified through live API testing`). (`Recommended design decision`)
2. **Bronze Parquet:** Extracts HTTP provenance envelope columns alongside semi-structured payload columns so DuckDB can scan raw history without re-decompressing thousands of small `.json.gz` files. (`Recommended design decision`)
3. **Silver Parquet:** Enforces canonical naming (`ecosystem` normalized to lowercase `npm` / `pypi`, ISO-8601 UTC timestamps, semver parsing), deduplicates repeated fetches via `payload_sha256` and `fetched_at_utc`, and isolates bad rows to a quarantine table rather than failing the whole batch. (`Recommended design decision`)
4. **Gold Parquet (ZSTD compressed):** Columnar dimensional + snapshot marts optimized for fast analytical scans in DuckDB CLI/Python (`10,000` synthetic rows compressed to `20 KB` using ZSTD in `DuckDB v2.0.0` — `Verified through live API testing`). (`Recommended design decision`)
5. **DuckDB Analytical Views:** DuckDB queries Gold Parquet via `read_parquet(..., hive_partitioning=true, union_by_name=true)` without duplicating storage into monolithic database files, keeping memory and disk footprint minimal. (`Verified through official documentation` / `Recommended design decision`)

---

## 3. Partitioning, Schema Evolution, Deduplication & Lineage

### 3.1 Partitioning Strategy (Hive-Style)
- **Snapshot Fact Tables (`fact_package_daily_snapshot`, `fact_repo_snapshot`, `fact_risk_score_snapshot`):** Partition by `ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`. (`Recommended design decision`)
- **Slowly Changing Dimensions & Event Tables (`dim_package`, `dim_vulnerability`, `fact_release_event`):** Partition by `ecosystem={npm|pypi}/` only (or unpartitioned single Parquet file per table if `< 50 MB`) to avoid the **small-file problem**, which degrades DuckDB metadata planning and hits Cloudflare Pages' `20,000`-file limit if exported statically (`Verified through official documentation`). (`Recommended design decision`)
- **Target Parquet Row Group Size:** Write 1 consolidated Parquet file per `(table, ecosystem, snapshot_date)` partition with `ZSTD` compression and `100,000`–`250,000` row-group sizing (or 1 row group for smaller daily batches). (`Recommended design decision`)

### 3.2 Schema Evolution Strategy
- **Backward-Compatible Additive Evolution:** New upstream fields are first captured in Raw JSON, optionally surfaced in Silver via nullable columns, and exposed in Gold views using `read_parquet(..., union_by_name=true)` (`Verified through official documentation`). (`Recommended design decision`)
- **Explicit Contract Versioning:** Every Silver/Gold table carries `schema_version` (e.g., `1.0.0`), and schema validation is enforced in Python (`pyarrow` / `pydantic`) before promoting Bronze to Gold. Breaking type changes require a new Gold table version or backfill re-materialization from Raw/Bronze. (`Recommended design decision`)

### 3.3 Deduplication & Idempotency
- **Content-Addressable Skip:** Compute `payload_sha256` on the raw HTTP response body. If `ETag` matches (`304 Not Modified`) or `payload_sha256` equals the prior snapshot for the same natural key, Bronze avoids writing duplicate raw blobs and Silver carries forward state with a lineage pointer. (`Recommended design decision`)
- **Deterministic Silver Compaction:** Within any `(ecosystem, natural_key, snapshot_date)` partition, deduplicate using `ROW_NUMBER() OVER (PARTITION BY natural_key, snapshot_date ORDER BY fetched_at_utc DESC) = 1`. Re-running a failed pipeline on the same `snapshot_date` is idempotent via partition overwrite (`OVERWRITE_OR_IGNORE` / atomic staging directory swap). (`Recommended design decision`)

### 3.4 Mandatory Provenance & Lineage Metadata
Every Raw sidecar, Bronze row, and Silver/Gold lineage table **must** record:

| Column | Type | Purpose | Classification |
| :--- | :--- | :--- | :--- |
| `source_url` | `VARCHAR` | Exact canonical URL queried (no secrets/tokens). | `Recommended design decision` |
| `fetched_at_utc` | `TIMESTAMPTZ` | Exact UTC ISO-8601 timestamp when response completed. | `Recommended design decision` |
| `http_status` | `SMALLINT` | HTTP status code (`200`, `304`, `403`, `404`, `429`). | `Recommended design decision` |
| `etag` | `VARCHAR` | Response `ETag` header (nullable) for conditional polling. | `Verified through live API testing` |
| `payload_sha256` | `CHAR(64)` | SHA-256 hex digest of raw response bytes for dedup/integrity. | `Recommended design decision` |
| `pipeline_run_id` | `UUID` | Foreign key to `dim_pipeline_run` linking job, git SHA, and config. | `Recommended design decision` |

### 3.5 Retention Policy (Storage-Bounded)
- **Raw `.json.gz`:** Retain **30–90 days** locally or in GitHub Release / object archives (content-deduplicated by `payload_sha256` so unchanged packuments are stored once). (`Recommended design decision`)
- **Bronze Parquet:** Retain **180 days** rolling window. (`Recommended design decision`)
- **Silver & Gold Parquet:** Retain **indefinitely** (multi-year history). At 1,000–5,000 tracked packages, daily ZSTD Gold Parquet snapshots remain in the low tens of megabytes per year (`Inferred from evidence` from `DuckDB v2.0.0` `20 KB` per `10,000` row benchmark). (`Recommended design decision`)

---

## 4. Conceptual Dimensional + Snapshot Warehouse Schema

### 4.1 Dimension Tables
1. **`dim_package`**
   - **Grain:** 1 row per canonical package `(ecosystem, package_name)`.
   - **Keys:** PK `package_key` (`SHA256(ecosystem || ':' || normalized_name)`), natural key `(ecosystem, package_name)`.
   - **Attributes:** `repo_key` (FK to `dim_repository`, nullable), `first_published_at_utc`, `homepage_url`, `license_spdx`, `created_at_utc`, `updated_at_utc`.
2. **`dim_package_version`**
   - **Grain:** 1 row per immutable published version `(ecosystem, package_name, version)`.
   - **Keys:** PK `version_key`, FK `package_key`.
   - **Attributes:** `version`, `published_at_utc` (Category 1), `is_prerelease`, `is_yanked_or_deprecated` (Category 2 latest observed), `artifact_count`, `requires_python_or_node`.
3. **`dim_repository`**
   - **Grain:** 1 row per canonical source repository `(forge, owner, repo_name)`.
   - **Keys:** PK `repo_key`, natural key `canonical_repo_url`.
   - **Attributes:** `default_branch`, `created_at_utc`, `primary_language`, `license_spdx`, `is_fork`, `is_archived`.
4. **`dim_vulnerability`**
   - **Grain:** 1 row per OSV advisory `vuln_id` (e.g., `GHSA-...`, `CVE-...`, `PYSEC-...`).
   - **Keys:** PK `vuln_id`.
   - **Attributes:** `aliases_json`, `summary`, `cvss_score`, `severity_bucket`, `published_at_utc`, `modified_at_utc`, `withdrawn_at_utc` (Category 1).
5. **`dim_pipeline_run`**
   - **Grain:** 1 row per ingestion/build execution `pipeline_run_id`.
   - **Keys:** PK `pipeline_run_id`.
   - **Attributes:** `started_at_utc`, `finished_at_utc`, `status`, `trigger_type` (`ci_cron`, `manual`), `code_git_sha`, `schema_version`, `records_fetched`, `rate_limit_remaining`.

### 4.2 Event & Bridge Tables
6. **`fact_release_event`**
   - **Grain:** 1 row per `(version_key)` release event (Category 1).
   - **Attributes:** `package_key`, `published_at_utc`, `days_since_prev_release`, `source_url`, `pipeline_run_id`.
7. **`bridge_version_dependency`**
   - **Grain:** 1 row per directed edge `(parent_version_key, child_version_key, snapshot_date)` from `deps.dev :dependencies` (bounded depth <= 2).
   - **Attributes:** `relation_type` (`DIRECT`, `INDIRECT`), `depth` (`1` or `2`), `is_bundled`, `pipeline_run_id`.
8. **`bridge_version_vulnerability`**
   - **Grain:** 1 row per `(version_key, vuln_id)` affected pairing evaluated at `snapshot_date`.
   - **Attributes:** `advisory_published_at_utc`, `fixed_version_available`, `is_active_unwithdrawn`, `pipeline_run_id`.

### 4.3 Point-in-Time Snapshot Fact Tables (Category 3 & 4)
9. **`fact_package_daily_snapshot`**
   - **Grain:** 1 row per `(package_key, snapshot_date)`.
   - **Measures:** `latest_version`, `total_versions_count`, `downloads_last_1d`, `downloads_last_30d`, `direct_dep_count`, `transitive_dep_count_d2`, `active_vuln_count_latest`, `critical_vuln_count_latest`, `is_deprecated_latest`, `payload_sha256`, `fetched_at_utc`, `pipeline_run_id`.
10. **`fact_repo_snapshot`**
    - **Grain:** 1 row per `(repo_key, snapshot_date)`.
    - **Measures:** `stars_count`, `forks_count`, `open_issues_count`, `watchers_count`, `pushed_at_utc`, `openssf_scorecard_overall`, `is_archived`, `fetched_at_utc`, `pipeline_run_id`.
11. **`fact_risk_score_snapshot`**
    - **Grain:** 1 row per `(package_key, snapshot_date, scoring_model_version)`.
    - **Measures:** `security_risk_subscore`, `maintenance_risk_subscore`, `dependency_blast_subscore`, `popularity_health_subscore`, `composite_risk_score`, `risk_tier` (`LOW|MEDIUM|HIGH|CRITICAL`), `pipeline_run_id`.

---

## 5. DuckDB Analytical View Pattern

```sql
CREATE OR REPLACE VIEW v_gold_package_latest AS
SELECT *
FROM read_parquet(
  'gold/fact_package_daily_snapshot/ecosystem=*/snapshot_date=*/*.parquet',
  hive_partitioning = true,
  union_by_name = true
)
QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY snapshot_date DESC) = 1;
```
- **Why Views over Parquet:** Keeps FastAPI / CLI analytics stateless and decoupled from monolithic `.duckdb` write-locks (`Verified through official documentation`). (`Recommended design decision`)
