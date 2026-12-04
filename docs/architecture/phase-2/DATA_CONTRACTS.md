# OpenSource Radar — Medallion Data Contracts & Schemas (Phase 2)

**Stream:** A2 — Canonical Data Model & Warehouse Contracts  
**Status:** Phase 2 Architecture Specification (Design Only — Zero Production Code)  
**Companion Document:** [`CANONICAL_DATA_MODEL.md`](./CANONICAL_DATA_MODEL.md)  
**Runtime & Storage Targets:** Python `3.12`/`3.13` (`uv`), PyArrow, Pydantic v2, DuckDB (`v2.0+`), ZSTD Parquet  
**Hardware & Hosting Guardrails:** Apple M3 8 GB (`memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`); Cloudflare Pages static assets `< 25 MiB`/file & `< 20,000` total files; zero MacBook runtime dependency.

---

## 1. End-to-End Storage Lifecycle Overview

```text
Upstream APIs (npm, PyPI, pypistats.org, deps.dev v3, OSV.dev v1, GitHub REST)
   │
   ▼  [Stage 0: Raw Zone — Immutable Gzipped JSON + Sidecar Metadata]
   │  raw/{source_code}/dt=YYYY-MM-DD/run_id={uuid}/{entity_hash}.json.gz (+ .meta.json)
   │
   ▼  [Stage 1: Bronze Parquet — Typed HTTP Envelope + Semi-Structured JSON]
   │  bronze/{dataset}/ecosystem={npm|pypi|cross}/snapshot_date=YYYY-MM-DD/part-000.parquet
   │
   ▼  [Stage 2: Silver Parquet — Normalized, Validated, Deduplicated Entities]
   │  silver/{table_name}/[ecosystem={npm|pypi}/][snapshot_date=YYYY-MM-DD/]part-000.parquet
   │  (Failed critical rows -> silver/quarantine/{table_name}/dt=YYYY-MM-DD/)
   │
   ▼  [Stage 3: Gold Parquet & DuckDB Views — Analytical Marts + Static Exports]
   │  gold/{mart_table}/[ecosystem={npm|pypi}/][snapshot_date=YYYY-MM-DD/]part-000.parquet
   │  radar.duckdb (stateless views: read_parquet(..., hive_partitioning=true, union_by_name=true))
   │  dist/data/*.json (< 25 MiB/file) + releases/*.xlsx (LibreOffice-validated)
```

### 1.1 Stage-by-Stage Operational Contract Summary

| Attribute | Stage 0: Raw | Stage 1: Bronze | Stage 2: Silver | Stage 3: Gold & DuckDB |
|---|---|---|---|---|
| **Dataset Purpose** | Verbatim upstream audit trail for parser recovery & schema-drift debugging. | Queryable columnar HTTP envelope + raw JSON payload without re-decompressing `.json.gz`. | Canonicalized, deduplicated, type-enforced dimensions, events, graphs, bridges, and snapshots. | Pre-joined analytical marts, deterministic risk/selection scores, DuckDB views, static UI JSON & `.xlsx`. |
| **File Format & Compression** | `.json.gz` (RFC 1952 gzip) + `.meta.json` sidecar | Apache Parquet (`ZSTD`, level 3) | Apache Parquet (`ZSTD`, level 3) | Apache Parquet (`ZSTD`, level 3) + DuckDB views (`radar.duckdb`) |
| **Row-Group / File Sizing** | 1 file per HTTP response (content-deduped) | 1 consolidated file per partition; `100,000` row-group target | 1 consolidated file per partition; `100,000–250,000` row-group target | 1 file per partition; strictly `< 25 MiB`/file; `< 20,000` total files |
| **Partitioning Strategy** | `dt=YYYY-MM-DD/run_id={uuid}/` | `ecosystem={npm\|pypi\|cross}/snapshot_date=YYYY-MM-DD/` | Snapshot facts: `ecosystem={npm\|pypi}/snapshot_date=YYYY-MM-DD/` (or `snapshot_date=` for cross-eco); Events/Large Dims: `ecosystem={npm\|pypi}/`; Small Dims: unpartitioned single file | Snapshot marts: `ecosystem={npm\|pypi}/snapshot_date=YYYY-MM-DD/` (or `snapshot_date=`); Adoption daily: `ecosystem={npm\|pypi}/`; Config dims: unpartitioned |
| **Update Semantics** | **Append-only immutable** (never mutated or overwritten). | **Content-deduplicated append** (skip identical `payload_sha256` within same `snapshot_date`; `304` emits lightweight envelope referencing prior `payload_sha256`). | **Atomic partition overwrite** via staging temp dir swap (`OVERWRITE_OR_IGNORE`) after `ROW_NUMBER() ... ORDER BY fetched_at_utc DESC = 1` compaction. | **Atomic partition overwrite** per `(snapshot_date, scoring_model_version)` only after all Silver critical DQ gates pass. |
| **Retention Policy** | **30–90 days** rolling (local + GitHub Release archive, deduped by `payload_sha256`). | **180 days** rolling window. | **Indefinite** (multi-year longitudinal history). | **Indefinite** (multi-year longitudinal marts). |
| **Validation Stack** | HTTP status & SHA-256 checksum verification; UTF-8 JSON parse check. | **Pydantic v2** envelope validation + non-empty body / valid JSON check. | **Pandera / PyArrow** schema enforcement + **DuckDB SQL** uniqueness, FK, and `missing != zero` assertions. | **DuckDB SQL** mart reconciliation (cohort count = 48, criteria weights sum = `1.0000`, no `-1` downloads, non-null tiers). |
| **Failure Handling** | Transient `429`/`5xx` retried with exponential backoff + jitter; persistent failure logged in `dim_ingestion_run` & carried-forward downstream. | Malformed JSON or envelope mismatch -> `silver/quarantine/` + `CRITICAL` DQ row -> **abort promotion**. | `CRITICAL` check failure -> **abort Silver->Gold promotion** for affected run/partition; `WARN` row (e.g., `:dependencies` `404`, missing Scorecard) promoted with explicit status enum. | Any `CRITICAL` mart assertion failure -> **block atomic swap** so last-known-good Gold partition remains live for UI/Excel. |

---

## 2. Standard Type Mapping & Provenance Envelope

### 2.1 DuckDB <-> PyArrow Canonical Type Dictionary

| Logical Concept | DuckDB SQL Type | PyArrow Type | Notes |
|---|---|---|---|
| Deterministic Surrogate Key | `CHAR(64)` | `pa.string()` | Lowercase 64-char hex SHA-256 (`^[0-9a-f]{64}$`). |
| Pipeline Run Identifier | `UUID` | `pa.string()` | Canonical hyphenated UUIDv4 string (`36` chars). |
| UTC Timestamp | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | Always normalized to UTC; never naive timestamps. |
| Calendar Date | `DATE` | `pa.date32()` | UTC calendar date (`YYYY-MM-DD`). |
| Short Code / Enum / URL | `VARCHAR` | `pa.string()` | UTF-8 string; empty strings normalized to `NULL` unless semantically distinct. |
| Counts / Downloads | `BIGINT` | `pa.int64()` | Nullable; never `-1` for downloads. |
| Small Counts / HTTP Status | `INTEGER` / `SMALLINT` | `pa.int32()` / `pa.int16()` | `http_status` uses `SMALLINT` (`-1` reserved for synthetic carry-forward). |
| Scores / Shares / Ratios | `DOUBLE` | `pa.float64()` | Nullable (`NULL` when unknown, never `0.0`). |
| Exact Weights | `DECIMAL(6,4)` | `pa.decimal128(6, 4)` | Used for `dim_selection_criteria.weight`. |
| Flags | `BOOLEAN` | `pa.bool_()` | Non-null where semantic state is binary; nullable if unknown. |
| Semi-structured JSON | `VARCHAR` | `pa.string()` | Validated JSON string (avoids schema-drift failures across DuckDB/Arrow versions). |

### 2.2 Mandatory 7-Column Provenance Envelope (Shared Across Bronze, Silver Facts, Gold Marts)

Every table tagged **"[+ Provenance Envelope]"** in Section 4 MUST include these exact 7 columns:

| Column | DuckDB Type | PyArrow Type | Nullable | Validation Rule |
|---|---|---|---|---|
| `source_url` | `VARCHAR` | `pa.string()` | `NO` | Must start with `https://` or `derived://gold/` (for pure Gold derived rows); zero auth tokens. |
| `fetched_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `NO` | ISO-8601 UTC timestamp `<= CURRENT_TIMESTAMP + INTERVAL '5 minutes'`. |
| `http_status` | `SMALLINT` | `pa.int16()` | `NO` | Valid HTTP code (`100–599`) or `-1` (carried-forward / Gold-derived). |
| `etag` | `VARCHAR` | `pa.string()` | `YES` | Raw response `ETag` header if provided by upstream CDN/API. |
| `payload_sha256` | `CHAR(64)` | `pa.string()` | `NO` | Lowercase SHA-256 hex digest of raw body (or deterministic input digest in Gold). |
| `pipeline_run_id` | `UUID` | `pa.string()` | `NO` | FK -> `dim_ingestion_run.ingestion_run_id`. |
| `schema_version` | `VARCHAR` | `pa.string()` | `NO` | SemVer string matching contract version (e.g., `'1.0.0'`). |

---

## 3. Freshness Expectations & Source SLAs

| Source / Domain | Expected Refresh Cadence | Source-Native Lag / Retention Caveat (Phase 1 Verified) | Freshness SLA & Staleness Policy |
|---|---|---|---|
| **npm Registry (`registry.npmjs.org`)** | Daily (`02:00 UTC`) | Cloudflare CDN `max-age=300`; `ETag` -> `304`. Full `prisma` packument = `42.23 MiB` raw / `5.44 MiB` gzip. | **SLA: <= 26h**. Use `Accept-Encoding: gzip` + `If-None-Match`. |
| **npm Downloads (`api.npmjs.org`)** | Daily (`02:00 UTC`) | **1–3 day** S3 map-reduce lag; **18-month** max window; bulk fails (`400`) on scoped pkgs. | **SLA: <= 96h** on `metric_date`. Query scoped pkgs individually. |
| **PyPI Metadata (`pypi.org`)** | Daily (`02:00 UTC`) | Fastly CDN `max-age=900`; `ETag` -> `304`. Legacy `releases` deprecated -> use PEP 691 `/simple/` + `/pypi/{pkg}/json`. | **SLA: <= 26h**. Hard-reject `info.downloads = -1`. |
| **PyPI Downloads (`pypistats.org`)** | Daily (`02:00 UTC`) | **180-day** rolling window only; third-party wrapper over Linehaul. | **SLA: <= 72h** on `metric_date`. On outage, retain prior cached daily rows + emit `SOURCE_UNAVAILABLE` on snapshot. |
| **deps.dev v3 (`api.deps.dev`)** | Daily (Pkg/Ver/Req); Weekly (`:dependencies` & Projects) | **`:dependencies` ~3+ week lag** (`404` observed after `2026-11-10`); Scorecard missing or >100d stale. | **SLA: <= 26h** for `GetVersion`/`:requirements`; **tolerate `:dependencies` `404`** as `UNAVAILABLE_404` (`WARN`, never `FAIL`). |
| **OSV.dev v1 (`api.osv.dev`)** | Daily (`02:00 UTC`) | `/querybatch` returns `{id, modified}`; zero rate limits; `2.00x` PyPI GHSA+PYSEC overlap. | **SLA: <= 26h**. Hydrate `/v1/vulns/{id}` only when `modified` advances. |
| **GitHub REST (`api.github.com`)** | Daily Core (`/repos/{o}/{r}`); Weekly Enrichment | `60 req/hr` unauth exhausted (`403`) in Phase 1; Actions `GITHUB_TOKEN` = `1,000 req/hr` + rate-exempt `304`. Live `200`/`304` repo responses `Not verified` in Phase 1. | **SLA: <= 26h** (Core) / **<= 8d** (Enrichment). On `403`/`429`, carry forward prior valid snapshot (`is_carried_forward=TRUE`) + `WARN`. |

---

## 4. Explicit Data Contracts Across All 8 Required Domains

### 4.0 Stage 0 & Stage 1 Generic Raw/Bronze Contracts (Applies to All Domains)

#### Stage 0: Raw Sidecar Metadata (`.meta.json` paired with `{entity_hash}.json.gz`)
- **Path:** `raw/{source_code}/dt=YYYY-MM-DD/run_id={uuid}/{entity_hash}.meta.json`
- **Pydantic v2 Contract Fields:** `source_code` (`str`), `ecosystem` (`Literal['npm','pypi','cross']`), `entity_natural_key` (`str`), `source_url` (`HttpUrl`), `http_method` (`Literal['GET','POST']`), `request_body_sha256` (`str|None`), `fetched_at_utc` (`datetime`), `http_status` (`int`), `etag` (`str|None`), `content_encoding` (`str|None`), `raw_byte_length` (`int >= 0`), `compressed_byte_length` (`int >= 0`), `payload_sha256` (`CHAR(64)`), `pipeline_run_id` (`UUID`), `is_not_modified_304` (`bool`).

#### Stage 1: Bronze Parquet Envelope (`bronze/{source_dataset}/ecosystem={eco}/snapshot_date=YYYY-MM-DD/part-000.parquet`)
Every Bronze dataset (`bronze_github_repo_core`, `bronze_github_repo_enrichment`, `bronze_depsdev_project`, `bronze_npm_packument`, `bronze_pypi_project_json`, `bronze_pypi_simple_pep691`, `bronze_depsdev_package`, `bronze_depsdev_requirements`, `bronze_depsdev_dependencies`, `bronze_osv_querybatch`, `bronze_osv_vuln`, `bronze_npm_downloads`, `bronze_pypistats_recent`) conforms to this typed Bronze envelope:

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `bronze_record_id` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('bronze:v1|' || source_dataset || '|' || entity_natural_key || '|' || payload_sha256 || '|' || CAST(fetched_at_utc AS VARCHAR))`. |
| `source_dataset` | `VARCHAR` | `pa.string()` | `NO` | Bronze dataset identifier (e.g., `'bronze_npm_packument'`). |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Partition key: `'npm'`, `'pypi'`, or `'cross'`. |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Partition key: UTC date `YYYY-MM-DD`. |
| `entity_natural_key` | `VARCHAR` | `pa.string()` | `NO` | Canonical target key (e.g., `'npm:@angular/core'`, `'github:vuejs/core'`, `'osv:GHSA-...'`). |
| `raw_blob_path` | `VARCHAR` | `pa.string()` | `NO` | Relative path to immutable `.json.gz` (or prior path when `http_status = 304`). |
| `payload_json` | `VARCHAR` | `pa.string()` | `YES` | Decompressed UTF-8 JSON text (`NULL` on `304` or `404` plain-text error; `error_body_text` captures plain text). |
| `error_body_text` | `VARCHAR` | `pa.string()` | `YES` | Captured non-JSON error body (e.g., deps.dev `404` `'dependencies not found'`). |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `pipeline_run_id`, `schema_version`. |

---

### 4.1 Domain 1: Repository Metrics

**Source Bronze Datasets:** `bronze_github_repo_core` (`/repos/{owner}/{repo}`), `bronze_github_repo_enrichment` (`/languages`, `/releases`, `/commits?since=7d`, `/contributors?anon=1`, `/tags`), `bronze_depsdev_project` (`/v3/projects/{id}`).  
**Silver/Gold Tables:** `dim_repository`, `fact_repository_snapshot`.

#### `dim_repository` (Silver & Gold)
- **Partitioning:** Unpartitioned single Parquet file (`silver/dim_repository/part-000.parquet`, `gold/dim_repository/part-000.parquet`; `<= 48` rows initially, `< 50 KB`).
- **Primary Key:** `repo_key` (`CHAR(64)`). **Natural Key:** `(forge, LOWER(canonical_owner_repo))`.
- **Update Semantics:** Atomic full-table overwrite on each run.

| Column | DuckDB Type | PyArrow Type | Nullable | Description & Rules |
|---|---|---|---|---|
| `repo_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('repo:v1\|' || forge || '\|' || LOWER(canonical_owner_repo))`. |
| `forge` | `VARCHAR` | `pa.string()` | `NO` | `'github'` (Phase 1–2 scope). |
| `canonical_owner_repo` | `VARCHAR` | `pa.string()` | `NO` | Live-verified `owner/repo` slug (e.g., `'react/react'`, `'prisma/prisma-cli'`). |
| `owner_login` | `VARCHAR` | `pa.string()` | `NO` | GitHub owner/org (`'react'`). |
| `repo_name` | `VARCHAR` | `pa.string()` | `NO` | GitHub repo name (`'react'`). |
| `canonical_html_url` | `VARCHAR` | `pa.string()` | `NO` | `'https://github.com/' || canonical_owner_repo`. |
| `redirected_from_owner_repo` | `VARCHAR` | `pa.string()` | `YES` | Populated if `301`/`302` redirect observed (e.g., `'facebook/react'`). |
| `default_branch` | `VARCHAR` | `pa.string()` | `YES` | From GitHub `/repos` (`NULL` if GitHub `403` and not yet hydrated). |
| `created_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `YES` | Cat 1 repository creation timestamp. |
| `primary_language` | `VARCHAR` | `pa.string()` | `YES` | Dominant GitHub Linguist language. |
| `license_spdx` | `VARCHAR` | `pa.string()` | `YES` | `license.spdx_id` (`NULL` if `'NOASSERTION'` or missing). |
| `topics_json` | `VARCHAR` | `pa.string()` | `YES` | JSON array of GitHub repository topics. |
| `is_fork` | `BOOLEAN` | `pa.bool_()` | `YES` | GitHub `fork` flag. |
| `is_archived` | `BOOLEAN` | `pa.bool_()` | `YES` | GitHub `archived` flag (risk signal). |
| `is_disabled` | `BOOLEAN` | `pa.bool_()` | `YES` | GitHub `disabled` flag. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

#### `fact_repository_snapshot` (Silver & Gold — Cat 3 Forward-Only)
- **Partitioning:** `snapshot_date=YYYY-MM-DD/` (cross-ecosystem because repos are shared across packages; `gold/fact_repository_snapshot/snapshot_date=YYYY-MM-DD/part-000.parquet`).
- **Primary Key:** `repo_snapshot_key` (`CHAR(64)`). **Natural Key:** `(repo_key, snapshot_date)`.
- **Validation Rules:** `stars_count >= 0 OR stars_count IS NULL`; `0.0 <= openssf_scorecard_overall <= 10.0 OR openssf_scorecard_overall IS NULL`; `0.0 <= top_1_contributor_share <= 1.0 OR top_1_contributor_share IS NULL`; reject any ingestion attempting to populate `snapshot_date < T0`.

| Column | DuckDB Type | PyArrow Type | Nullable | Description & Rules |
|---|---|---|---|---|
| `repo_snapshot_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('rsnap:v1\|' || repo_key || '\|' || snapshot_date)`. |
| `repo_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_repository.repo_key`. |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Partition key (Cat 3 UTC date `>= T0`). |
| `stars_count` | `BIGINT` | `pa.int64()` | `YES` | GitHub `stargazers_count` (`NULL` if unavailable, never `0` on error). |
| `forks_count` | `BIGINT` | `pa.int64()` | `YES` | GitHub `forks_count`. |
| `open_issues_count` | `BIGINT` | `pa.int64()` | `YES` | GitHub `open_issues_count` (includes open PRs per GitHub REST semantics). |
| `subscribers_count` | `BIGINT` | `pa.int64()` | `YES` | True watchers (`subscribers_count`, NOT legacy `watchers_count`). |
| `last_pushed_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `YES` | GitHub `pushed_at` (Cat 1/2). |
| `commits_7d` | `INTEGER` | `pa.int32()` | `YES` | Count from weekly `/commits?since=7d` (`NULL` on non-enrichment day unless carried forward). |
| `commits_30d` | `INTEGER` | `pa.int32()` | `YES` | Rolling 30-day commit count from weekly snapshots. |
| `contributors_sampled_count` | `INTEGER` | `pa.int32()` | `YES` | From `/contributors?per_page=10&anon=1`. |
| `top_1_contributor_share` | `DOUBLE` | `pa.float64()` | `YES` | Share `[0.0, 1.0]` of top contributor across sampled top-10/total. |
| `top_3_contributor_share` | `DOUBLE` | `pa.float64()` | `YES` | Share `[0.0, 1.0]` of top 3 contributors (bus-factor proxy). |
| `languages_json` | `VARCHAR` | `pa.string()` | `YES` | JSON `{language: bytes}` from `/languages`. |
| `openssf_scorecard_overall` | `DOUBLE` | `pa.float64()` | `YES` | `deps.dev` `GetProject.scorecard.overallScore` (`NULL` if absent). |
| `openssf_scorecard_date` | `DATE` | `pa.date32()` | `YES` | `scorecard.date` (`NULL` if absent). |
| `scorecard_status` | `VARCHAR` | `pa.string()` | `NO` | `'FRESH'` (`<=90d`) \| `'STALE'` (`>90d`) \| `'UNAVAILABLE'`. |
| `repo_fetch_status` | `VARCHAR` | `pa.string()` | `NO` | `'OK_200'` \| `'OK_304_NOT_MODIFIED'` \| `'CARRIED_FORWARD_RATE_LIMIT'` \| `'NOT_FOUND_404'` \| `'UNAVAILABLE'`. |
| `is_carried_forward` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` when `304` or rate-limited fallback carried forward prior valid values. |
| `carried_forward_from_run_id` | `UUID` | `pa.string()` | `YES` | Source `ingestion_run_id` of carried-forward metrics. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

### 4.2 Domain 2: Package Metadata

**Source Bronze Datasets:** `bronze_npm_packument`, `bronze_pypi_project_json`, `bronze_pypi_simple_pep691`, `bronze_depsdev_package`.  
**Silver/Gold Tables:** `dim_ecosystem`, `dim_technology_category`, `dim_benchmark_group`, `dim_package`, `fact_package_snapshot`.

#### `dim_ecosystem` (Silver & Gold — Unpartitioned, 2 Rows)
| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('eco:v1\|' || ecosystem_code)`. |
| `ecosystem_code` | `VARCHAR` | `pa.string()` | `NO` | UK: `'npm'` \| `'pypi'`. |
| `display_name` | `VARCHAR` | `pa.string()` | `NO` | `'npm'` \| `'PyPI'`. |
| `osv_ecosystem_name` | `VARCHAR` | `pa.string()` | `NO` | Case-sensitive OSV parameter: `'npm'` \| `'PyPI'`. |
| `deps_dev_system` | `VARCHAR` | `pa.string()` | `NO` | `'NPM'` \| `'PYPI'`. |
| `version_scheme` | `VARCHAR` | `pa.string()` | `NO` | `'SEMVER_2_0_0'` \| `'PEP_440'`. |
| `downloads_source_name` | `VARCHAR` | `pa.string()` | `NO` | `'api.npmjs.org'` \| `'pypistats.org'`. |
| `downloads_retention_days` | `INTEGER` | `pa.int32()` | `NO` | `548` (18 months) \| `180` (180 days). |

#### `dim_technology_category` (Silver & Gold — Unpartitioned)
| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `technology_category_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('cat:v1\|' || category_slug)`. |
| `category_slug` | `VARCHAR` | `pa.string()` | `NO` | UK: e.g., `'frontend_ui'`, `'backend_web_framework'`, `'machine_learning'`. |
| `category_name` | `VARCHAR` | `pa.string()` | `NO` | Display label matching `validated_package_universe.csv`. |
| `category_domain` | `VARCHAR` | `pa.string()` | `NO` | `'web_frontend'` \| `'backend_api'` \| `'data_ml'` \| `'devtools_testing'`. |
| `description` | `VARCHAR` | `pa.string()` | `NO` | Category scope definition. |

#### `dim_benchmark_group` (Silver & Gold — Unpartitioned)
| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `benchmark_group_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('bgrp:v1\|' || group_slug)`. |
| `group_slug` | `VARCHAR` | `pa.string()` | `NO` | UK: e.g., `'npm_frontend_ui'`, `'pypi_data_ml'`, `'cross_eco_backend_web'`. |
| `group_name` | `VARCHAR` | `pa.string()` | `NO` | Human-readable cohort label. |
| `ecosystem_scope` | `VARCHAR` | `pa.string()` | `NO` | `'NPM_ONLY'` \| `'PYPI_ONLY'` \| `'CROSS_ECOSYSTEM'`. |
| `cohort_size_target` | `INTEGER` | `pa.int32()` | `NO` | Expected peer package count in group. |
| `description` | `VARCHAR` | `pa.string()` | `NO` | Benchmarking rationale. |

#### `dim_package` (Silver & Gold — Partitioned by `ecosystem={npm|pypi}/`)
- **Primary Key:** `package_key` (`CHAR(64)`). **Natural Key:** `(ecosystem_code, canonical_name)`.
- **Validation Rules:** `COUNT(*) WHERE cohort_status = 'ACTIVE'` MUST equal `48` (`24 npm` + `24 PyPI`) for seed release; `repo_mapping_confidence IN ('EXACT','SHORTHAND_NORMALIZED','SUBPATH_STRIPPED','REDIRECT_FOLLOWED','MONOREPO','MISSING')`; if `is_monorepo = TRUE`, `monorepo_directory IS NOT NULL`.

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('pkg:v1\|' || ecosystem_code || '\|' || canonical_name)`. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key: `'npm'` \| `'pypi'`. |
| `technology_category_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_technology_category.technology_category_key`. |
| `benchmark_group_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_benchmark_group.benchmark_group_key`. |
| `repo_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `dim_repository.repo_key` (`NULL` iff `repo_mapping_confidence = 'MISSING'`). |
| `canonical_name` | `VARCHAR` | `pa.string()` | `NO` | Exact case for npm (`'@angular/core'`); PEP 503 for PyPI (`'scikit-learn'`, `'torch'`). |
| `display_name` | `VARCHAR` | `pa.string()` | `NO` | Registry display name (`'SQLAlchemy'`, `'Django'`, `'@nestjs/core'`). |
| `is_scoped` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` for `@scope/name` npm packages; `FALSE` otherwise. |
| `npm_scope` | `VARCHAR` | `pa.string()` | `YES` | Scope prefix (`'@angular'`) or `NULL`. |
| `purl` | `VARCHAR` | `pa.string()` | `NO` | Canonical Package URL (`pkg:npm/%40angular/core`, `pkg:pypi/torch`). |
| `cohort_status` | `VARCHAR` | `pa.string()` | `NO` | `'ACTIVE'` \| `'EXCLUDED_DEPRECATED'` \| `'EXCLUDED_PLACEHOLDER'`. |
| `replaced_by_package_key` | `CHAR(64)` | `pa.string()` | `YES` | Self-FK for excluded placeholders (`angular -> @angular/core`, `nestjs -> @nestjs/core`, `pytorch -> torch`). |
| `repo_mapping_confidence` | `VARCHAR` | `pa.string()` | `NO` | `'EXACT'` \| `'SHORTHAND_NORMALIZED'` \| `'SUBPATH_STRIPPED'` \| `'REDIRECT_FOLLOWED'` \| `'MONOREPO'` \| `'MISSING'`. |
| `raw_repository_url` | `VARCHAR` | `pa.string()` | `YES` | Exact raw repository URL/shorthand from registry. |
| `is_monorepo` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` for `10/24` npm packages with `monorepo_directory`. |
| `monorepo_directory` | `VARCHAR` | `pa.string()` | `YES` | Subpath inside repo (e.g., `'packages/core'`, `'packages/vite'`). |
| `homepage_url` | `VARCHAR` | `pa.string()` | `YES` | Normalized homepage URL. |
| `first_published_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `YES` | Cat 1 earliest release timestamp. |
| `license_spdx` | `VARCHAR` | `pa.string()` | `YES` | Normalized SPDX expression (never raw multi-line license text). |
| `license_source` | `VARCHAR` | `pa.string()` | `NO` | `'NPM_LICENSE'` \| `'PYPI_PEP639_EXPRESSION'` \| `'PYPI_INFO_LICENSE_NORMALIZED'` \| `'PYPI_CLASSIFIER_FALLBACK'` \| `'MISSING'`. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

#### `fact_package_snapshot` (Silver & Gold — Partitioned by `ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`)
- **Primary Key:** `package_snapshot_key` (`CHAR(64)`). **Natural Key:** `(package_key, snapshot_date)`.
- **Validation Rules:** `downloads_last_1d >= 0 OR downloads_last_1d IS NULL`; `downloads_last_30d >= 0 OR downloads_last_30d IS NULL`; strictly forbid `-1` in download columns.

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `package_snapshot_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('psnap:v1\|' || package_key || '\|' || snapshot_date)`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `repo_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `dim_repository.repo_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key (`'npm'` \| `'pypi'`). |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Hive partition key (`>= T0`). |
| `latest_tag_version` | `VARCHAR` | `pa.string()` | `NO` | Registry `dist-tags.latest` (npm) or `info.version` (PyPI). |
| `latest_stable_version` | `VARCHAR` | `pa.string()` | `YES` | Highest non-prerelease, non-yanked, non-deprecated version. |
| `is_latest_tag_prerelease` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` when registry `latest` is RC/alpha/beta (e.g., `prisma@8.0.0-rc.40`). |
| `is_latest_deprecated` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` if latest version carries npm `deprecated` string. |
| `total_versions_count` | `INTEGER` | `pa.int32()` | `NO` | Count of versions in registry metadata. |
| `yanked_versions_count` | `INTEGER` | `pa.int32()` | `YES` | PyPI yanked version count (`NULL` or `0` for npm). |
| `downloads_last_1d` | `BIGINT` | `pa.int64()` | `YES` | Latest daily download count (`NULL` if unavailable, NEVER `-1`). |
| `downloads_last_7d` | `BIGINT` | `pa.int64()` | `YES` | Latest 7-day download count (`api.npmjs.org` / `pypistats.org`). |
| `downloads_last_30d` | `BIGINT` | `pa.int64()` | `YES` | Latest 30-day download count. |
| `downloads_status` | `VARCHAR` | `pa.string()` | `NO` | `'OK'` \| `'SOURCE_UNAVAILABLE'` \| `'STALE_CARRIED_FORWARD'`. |
| `pypi_project_status` | `VARCHAR` | `pa.string()` | `YES` | PEP 792 status (`'active'`, etc.) from `deps.dev` (`NULL` for npm). |
| `is_carried_forward` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` if `ETag` `304 Not Modified` carried forward prior snapshot. |
| `carried_forward_from_run_id` | `UUID` | `pa.string()` | `YES` | Prior `ingestion_run_id` if carried forward. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

### 4.3 Domain 3: Releases

**Source Bronze Datasets:** `bronze_npm_packument` (`time` + `versions`), `bronze_pypi_simple_pep691` + `bronze_pypi_project_json`, `bronze_depsdev_package`.  
**Silver/Gold Table:** `fact_package_release` (Partitioned by `ecosystem={npm|pypi}/`).

- **Primary Key:** `release_key` (`CHAR(64)`). **Natural Key:** `(package_key, version_canonical)`.
- **Validation Rules:** `version_scheme IN ('SEMVER_2_0_0','PEP_440','LEGACY_UNPARSED')`; `days_since_prev_release >= 0 OR days_since_prev_release IS NULL`; `artifact_count >= 0 OR artifact_count IS NULL`.

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `release_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('rel:v1\|' || package_key || '\|' || version_canonical)`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key (`'npm'` \| `'pypi'`). |
| `version_raw` | `VARCHAR` | `pa.string()` | `NO` | Exact upstream version string. |
| `version_canonical` | `VARCHAR` | `pa.string()` | `NO` | SemVer 2.0.0 or PEP 440 canonical string. |
| `version_scheme` | `VARCHAR` | `pa.string()` | `NO` | `'SEMVER_2_0_0'` \| `'PEP_440'` \| `'LEGACY_UNPARSED'`. |
| `version_epoch` | `INTEGER` | `pa.int32()` | `NO` | PEP 440 epoch (default `0`). |
| `version_major` | `INTEGER` | `pa.int32()` | `YES` | Numeric major (`NULL` if `LEGACY_UNPARSED`). |
| `version_minor` | `INTEGER` | `pa.int32()` | `YES` | Numeric minor. |
| `version_patch` | `INTEGER` | `pa.int32()` | `YES` | Numeric patch. |
| `is_prerelease` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` for `-rc`, `-alpha`, `a1`, `b2`, `rc1`, etc. |
| `is_postrelease` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` for PyPI `.postN` (`FALSE` for npm). |
| `is_devrelease` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` for PyPI `.devN` (`FALSE` for npm). |
| `version_sort_key` | `VARCHAR` | `pa.string()` | `NO` | Zero-padded lexicographically sortable canonical tuple string. |
| `published_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `YES` | Cat 1 upload/publish time (`NULL` only on legacy 2012 PyPI files lacking `upload-time`). |
| `is_registry_latest_tag` | `BOOLEAN` | `pa.bool_()` | `NO` | Matches current `dist-tags.latest` / `info.version`. |
| `is_latest_stable` | `BOOLEAN` | `pa.bool_()` | `NO` | Highest non-prerelease, non-yanked, non-deprecated version. |
| `is_deprecated` | `BOOLEAN` | `pa.bool_()` | `NO` | Cat 2 observed deprecation flag (npm `deprecated` or deps.dev `isDeprecated`). |
| `deprecation_reason` | `VARCHAR` | `pa.string()` | `YES` | Deprecation text if present. |
| `is_yanked` | `BOOLEAN` | `pa.bool_()` | `NO` | Cat 2 observed PyPI `yanked` flag (`FALSE` for npm). |
| `yanked_reason` | `VARCHAR` | `pa.string()` | `YES` | Yanked reason string if provided. |
| `artifact_count` | `INTEGER` | `pa.int32()` | `YES` | `1` tarball for npm; wheel + sdist count for PyPI. |
| `integrity_digest` | `VARCHAR` | `pa.string()` | `YES` | npm SRI `sha512-...` or PyPI primary artifact `sha256:...`. |
| `has_build_attestation` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` if `deps.dev` `slsaProvenances[]` or `attestations[]` (`verified=true`) exists. |
| `attestation_type` | `VARCHAR` | `pa.string()` | `YES` | e.g., `'SLSA_PROVENANCE_V1'`, `'PYPI_TRUSTED_PUBLISHER_V1'`. |
| `days_since_prev_release` | `DOUBLE` | `pa.float64()` | `YES` | Cat 4 delta from prior published release (`NULL` for first release or missing timestamp). |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

### 4.4 Domain 4: Dependency Declarations

**Source Bronze Datasets:** `bronze_depsdev_requirements`, `bronze_npm_packument` (version manifests), `bronze_pypi_project_json` (`info.requires_dist`).  
**Silver Table:** `fact_dependency_declaration` (Partitioned by `ecosystem={npm|pypi}/`).

- **Primary Key:** `declaration_key` (`CHAR(64)`).  
- **Natural Key:** `(release_key, scope_type, target_name_canonical, COALESCE(extra_name, '<NULL>'))`.
- **Purpose:** Preserves **declared unresolved manifest constraints** including npm `devDependencies` / `peerDependencies` and PyPI `extra == "..."` optional dependencies (all excluded by `deps.dev :dependencies`), and serves as the fallback source when `:dependencies` returns `404`.

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `declaration_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('decl:v1\|' || release_key || '\|' || scope_type || '\|' || target_name_canonical || '\|' || COALESCE(extra_name,'<NULL>'))`. |
| `release_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `fact_package_release.release_key`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key (`'npm'` \| `'pypi'`). |
| `scope_type` | `VARCHAR` | `pa.string()` | `NO` | `'RUNTIME'` \| `'DEV'` \| `'PEER'` \| `'OPTIONAL'` \| `'BUNDLED'` \| `'EXTRA_GATED'`. |
| `target_name_raw` | `VARCHAR` | `pa.string()` | `NO` | Raw declared dependency name. |
| `target_name_canonical` | `VARCHAR` | `pa.string()` | `NO` | Case-preserved (npm) or PEP 503 normalized (PyPI). |
| `target_package_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `dim_package.package_key` if target is in tracked universe (`NULL` otherwise). |
| `version_requirement` | `VARCHAR` | `pa.string()` | `YES` | SemVer range (`'^19.0.0'`) or PEP 440 specifier (`'>=2.0,<3'`). |
| `environment_marker` | `VARCHAR` | `pa.string()` | `YES` | PEP 508 marker (`'python_version < "3.11"'`, `NULL` for npm). |
| `extra_name` | `VARCHAR` | `pa.string()` | `YES` | Extracted PyPI extra (`'standard'`, `'torch'`, `NULL` if unconditional). |
| `is_optional` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` for `OPTIONAL`, `PEER`, or `EXTRA_GATED`. |
| `source_origin` | `VARCHAR` | `pa.string()` | `NO` | `'DEPS_DEV_REQUIREMENTS'` \| `'REGISTRY_MANIFEST'`. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

### 4.5 Domain 5: Resolved Dependencies

**Source Bronze Dataset:** `bronze_depsdev_dependencies` (`GET /v3/systems/{sys}/packages/{encoded_pkg}/versions/{ver}:dependencies`).  
**Silver/Gold Tables:** `fact_dependency_graph_snapshot`, `fact_resolved_dependency_edge`.

#### `fact_dependency_graph_snapshot` (Silver & Gold — Partitioned by `ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`)
- **Primary Key:** `graph_snapshot_key` (`CHAR(64)`). **Natural Key:** `(package_key, target_version_canonical, snapshot_date)`.
- **Validation Rules:**
  - If `graph_status = 'UNAVAILABLE_404'` -> `total_nodes IS NULL AND direct_dep_count IS NULL AND indirect_dep_count IS NULL`.
  - If `graph_status = 'RESOLVED_EMPTY_LEAF'` -> `total_nodes = 1 AND direct_dep_count = 0 AND indirect_dep_count = 0`.
  - `depth_cap_applied = 2`; `total_nodes <= 2500` (bounded local M3 guardrail).

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `graph_snapshot_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('gsnap:v1\|' || package_key || '\|' || target_version_canonical || '\|' || snapshot_date)`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `release_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `fact_package_release.release_key`. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key (`'npm'` \| `'pypi'`). |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Hive partition key (`>= T0`). |
| `target_version_canonical` | `VARCHAR` | `pa.string()` | `NO` | Evaluated version (latest/default or prior resolved fallback). |
| `graph_status` | `VARCHAR` | `pa.string()` | `NO` | `'RESOLVED_WITH_EDGES'` \| `'RESOLVED_EMPTY_LEAF'` \| `'UNAVAILABLE_404'` \| `'ERROR'`. |
| `resolution_context` | `VARCHAR` | `pa.string()` | `NO` | `'NPM_LINUX64_NO_PEER_DEV'` \| `'PYPI_LINUX64_NO_EXTRAS'`. |
| `is_fallback_to_requirements` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` when `:dependencies` returned `404` and declared `:requirements` / prior version was surfaced instead. |
| `fallback_prior_version` | `VARCHAR` | `pa.string()` | `YES` | Most recent prior version with `200` resolved graph (if fetched on `404`). |
| `total_nodes` | `INTEGER` | `pa.int32()` | `YES` | Total nodes including `SELF` (`NULL` on `UNAVAILABLE_404`). |
| `direct_dep_count` | `INTEGER` | `pa.int32()` | `YES` | Count of `relation = 'DIRECT'` nodes (`NULL` on `404`). |
| `indirect_dep_count` | `INTEGER` | `pa.int32()` | `YES` | Count of `relation = 'INDIRECT'` nodes (`NULL` on `404`, bounded depth `<= 2`). |
| `bundled_node_count` | `INTEGER` | `pa.int32()` | `YES` | Count of `bundled = TRUE` nodes (`>`-encoded npm bundled deps). |
| `total_edges` | `INTEGER` | `pa.int32()` | `YES` | Edge count within bounded depth (`<= 2`). |
| `max_depth_observed` | `SMALLINT` | `pa.int16()` | `YES` | `0` (leaf), `1`, or `2` (capped). |
| `depth_cap_applied` | `SMALLINT` | `pa.int16()` | `NO` | Fixed `2` per 8 GB M3 hardware constraint. |
| `resolver_errors_json` | `VARCHAR` | `pa.string()` | `YES` | Top-level `error` or `nodes[].errors[]` from deps.dev response. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

#### `fact_resolved_dependency_edge` (Silver — Partitioned by `ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`)
- **Primary Key:** `edge_key` (`CHAR(64)`). **Natural Key:** `(graph_snapshot_key, parent_node_key, child_node_key, edge_ordinal)`.
- **Validation Rules:** `depth IN (1, 2)`; `relation_type IN ('DIRECT','INDIRECT')`; if `is_bundled = TRUE`, `bundled_containment_path IS NOT NULL` (never pass raw `>`-encoded containment paths directly to `GetVersion`).

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `edge_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('edge:v1\|' || graph_snapshot_key || '\|' || parent_node_key || '\|' || child_node_key || '\|' || edge_ordinal)`. |
| `graph_snapshot_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `fact_dependency_graph_snapshot.graph_snapshot_key`. |
| `root_package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key (`'npm'` \| `'pypi'`). |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Hive partition key (`>= T0`). |
| `parent_node_key` | `CHAR(64)` | `pa.string()` | `NO` | Deterministic node hash `SHA256('node:v1\|' || eco || '\|' || parent_name || '\|' || parent_ver)`. |
| `child_node_key` | `CHAR(64)` | `pa.string()` | `NO` | Deterministic node hash for child node. |
| `edge_ordinal` | `INTEGER` | `pa.int32()` | `NO` | Zero-based deterministic edge ordinal within graph. |
| `relation_type` | `VARCHAR` | `pa.string()` | `NO` | `'DIRECT'` (`depth=1`) \| `'INDIRECT'` (`depth=2`). |
| `depth` | `SMALLINT` | `pa.int16()` | `NO` | `1` or `2` (cycle-detected BFS cap). |
| `is_bundled` | `BOOLEAN` | `pa.bool_()` | `NO` | From deps.dev `nodes[].bundled`. |
| `bundled_containment_path` | `VARCHAR` | `pa.string()` | `YES` | Raw `>`-delimited containment string when `is_bundled = TRUE`. |
| `child_ecosystem_code` | `VARCHAR` | `pa.string()` | `NO` | `'npm'` \| `'pypi'`. |
| `child_name_canonical` | `VARCHAR` | `pa.string()` | `NO` | Stripped/canonical child package name. |
| `child_version_canonical` | `VARCHAR` | `pa.string()` | `NO` | Resolved child version string. |
| `child_package_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `dim_package.package_key` if child is in tracked universe. |
| `requirement_expr` | `VARCHAR` | `pa.string()` | `YES` | Edge `requirement` constraint string. |
| `child_license_spdx` | `VARCHAR` | `pa.string()` | `YES` | Hydrated from cached `GetVersion` (respecting `max-age=3600`). |
| `child_advisory_count` | `INTEGER` | `pa.int32()` | `YES` | Count of active OSV advisories on child node (`NULL` if not yet hydrated). |
| `child_max_cvss` | `DOUBLE` | `pa.float64()` | `YES` | Max CVSS v3/v4 score on child node (`NULL` if 0 advisories or unrated). |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

### 4.6 Domain 6: Vulnerabilities

**Source Bronze Datasets:** `bronze_osv_querybatch` (`POST /v1/querybatch`), `bronze_osv_vuln` (`GET /v1/vulns/{id}`).  
**Silver/Gold Tables:** `dim_vulnerability`, `bridge_package_advisory`.

#### `dim_vulnerability` (Silver & Gold — Unpartitioned single Parquet file)
- **Primary Key:** `vulnerability_key` (`CHAR(64)`). **Natural Key:** `advisory_id`.
- **Alias Clustering Rule:** Build an undirected graph linking every `advisory_id` to all entries in `aliases[]`; compute connected components deterministically via BFS/Union-Find. `alias_cluster_id = SHA256('vcluster:v1|' || '|'.join(sorted(component_ids)))`.
- **Severity Rule:** Tier 1 `CVSS_V4` -> `CVSS_V3` (computed deterministically via FIRST.org vector equations — zero AI); Tier 2 `database_specific.severity`; Tier 3 `UNKNOWN` (`cvss_base_score = NULL`, NEVER `0.0`).

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `vulnerability_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('vuln:v1\|' || advisory_id)`. |
| `advisory_id` | `VARCHAR` | `pa.string()` | `NO` | UK: OSV ID (`GHSA-*`, `PYSEC-*`, `CVE-*`, `MAL-*`). |
| `source_prefix` | `VARCHAR` | `pa.string()` | `NO` | `'GHSA'` \| `'PYSEC'` \| `'CVE'` \| `'MAL'` \| `'OTHER'`. |
| `alias_cluster_id` | `CHAR(64)` | `pa.string()` | `NO` | Connected-component cluster ID (deduplicates PyPI 2.00x GHSA+PYSEC overlap). |
| `aliases_json` | `VARCHAR` | `pa.string()` | `NO` | JSON array of alias IDs (`'[]'` if none). |
| `related_json` | `VARCHAR` | `pa.string()` | `NO` | JSON array of related/upstream IDs. |
| `summary` | `VARCHAR` | `pa.string()` | `YES` | Short advisory summary. |
| `published_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `NO` | Cat 1 advisory publication timestamp. |
| `modified_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `NO` | Cat 1 last modification timestamp (incremental cache key). |
| `withdrawn_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `YES` | Cat 1 retraction timestamp (`NULL` if active). |
| `is_withdrawn` | `BOOLEAN` | `pa.bool_()` | `NO` | `withdrawn_at_utc IS NOT NULL`. |
| `is_malicious_package` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` when `advisory_id LIKE 'MAL-%'` (triggers `MALICIOUS_RELEASE` alert). |
| `cvss_base_score` | `DOUBLE` | `pa.float64()` | `YES` | `[0.0, 10.0]` when CVSS vector parsed; **`NULL` when missing** (never `0.0`). |
| `cvss_version` | `VARCHAR` | `pa.string()` | `YES` | `'CVSS_V4'` \| `'CVSS_V3'` \| `NULL`. |
| `cvss_vector` | `VARCHAR` | `pa.string()` | `YES` | Raw CVSS vector string. |
| `database_specific_severity` | `VARCHAR` | `pa.string()` | `YES` | Raw GHSA label (`'CRITICAL'`, `'HIGH'`, `'MODERATE'`, `'LOW'`). |
| `resolved_severity_band` | `VARCHAR` | `pa.string()` | `NO` | `'CRITICAL'` \| `'HIGH'` \| `'MEDIUM'` \| `'LOW'` \| `'UNKNOWN'`. |
| `severity_status` | `VARCHAR` | `pa.string()` | `NO` | `'CVSS_V4_COMPUTED'` \| `'CVSS_V3_COMPUTED'` \| `'DATABASE_SPECIFIC_ONLY'` \| `'UNKNOWN'`. |
| `source_license` | `VARCHAR` | `pa.string()` | `NO` | `'CC-BY-4.0'` (GHSA/PYSEC/NVD) \| `'Apache-2.0'` (`MAL-*`) \| `'OTHER'`. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

#### `bridge_package_advisory` (Silver & Gold — Partitioned by `ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`)
- **Primary Key:** `package_advisory_key` (`CHAR(64)`). **Natural Key:** `(package_key, evaluated_version_canonical, advisory_id, snapshot_date)`.
- **Cluster Enrichment Rule:** `cluster_effective_severity_band` and `cluster_effective_cvss_score` take the maximum valid severity across all sibling records sharing `alias_cluster_id` (recovering CVSS for `PYSEC-*` from sibling `GHSA-*`).

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `package_advisory_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('padv:v1\|' || package_key || '\|' || evaluated_version_canonical || '\|' || advisory_id || '\|' || snapshot_date)`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `vulnerability_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_vulnerability.vulnerability_key`. |
| `release_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `fact_package_release.release_key` (`NULL` when `evaluation_scope = 'HISTORICAL_PACKAGE'`). |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key (`'npm'` \| `'pypi'`). |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Hive partition key (`>= T0`). |
| `advisory_id` | `VARCHAR` | `pa.string()` | `NO` | Upstream OSV ID. |
| `alias_cluster_id` | `CHAR(64)` | `pa.string()` | `NO` | Connected-component cluster ID for deduplicated counting (`COUNT(DISTINCT alias_cluster_id)`). |
| `evaluation_scope` | `VARCHAR` | `pa.string()` | `NO` | `'LATEST_TAG_VERSION'` \| `'LATEST_STABLE_VERSION'` \| `'HISTORICAL_PACKAGE'`. |
| `evaluated_version_canonical` | `VARCHAR` | `pa.string()` | `NO` | Evaluated version or `'<PACKAGE_WIDE>'`. |
| `cluster_effective_cvss_score` | `DOUBLE` | `pa.float64()` | `YES` | Max CVSS across alias cluster (`NULL` if all siblings unrated). |
| `cluster_effective_severity_band` | `VARCHAR` | `pa.string()` | `NO` | `'CRITICAL'` \| `'HIGH'` \| `'MEDIUM'` \| `'LOW'` \| `'UNKNOWN'`. |
| `is_active_unwithdrawn` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` when `withdrawn_at_utc IS NULL`. |
| `is_malicious_release` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` if `MAL-*` matches `evaluated_version_canonical`. |
| `fixed_version_available` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` if `affected[].ranges[].events[].fixed` exists. |
| `min_safe_upgrade_version` | `VARCHAR` | `pa.string()` | `YES` | Minimum deterministic fixed version >= `evaluated_version_canonical`. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

### 4.7 Domain 7: Historical Snapshots & Windowed Adoption Time Series

**Source Bronze Datasets:** `bronze_npm_downloads` (`api.npmjs.org/downloads/range/...`), `bronze_pypistats_recent` (`pypistats.org/api/packages/{pkg}/recent` & `/overall`), plus daily Category 3 snapshots (`fact_package_snapshot`, `fact_repository_snapshot`, `fact_dependency_graph_snapshot`).  
**Gold Mart:** `fact_adoption_metrics_daily` (Partitioned by `ecosystem={npm|pypi}/`).

- **Window & Boundary Contract:**
  - `npm` backfill bounded to **548 days (~18 months)** (`api.npmjs.org` hard cap, 1–3 day lag).
  - `PyPI` backfill bounded to **180 days** (`pypistats.org` hard cap). `PyPI JSON info.downloads = -1` is strictly rejected (`CRITICAL` failure if `-1` ever reaches Silver/Gold).
  - Cross-ecosystem download comparisons MUST use `downloads_eco_percentile` rather than comparing raw `downloads_daily` across npm and PyPI.

#### `fact_adoption_metrics_daily` (Gold — Partitioned by `ecosystem={npm|pypi}/`)
| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `adoption_daily_key` | `CHAR(64)` | `pa.string()` | `NO` | PK: `SHA256('adopt:v1\|' || package_key || '\|' || metric_date)`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Hive partition key (`'npm'` \| `'pypi'`). |
| `metric_date` | `DATE` | `pa.date32()` | `NO` | Cat 1 UTC day of downloads. |
| `downloads_daily` | `BIGINT` | `pa.int64()` | `YES` | Daily downloads (`>= 0`; `NULL` if missing, never `-1`). |
| `downloads_7d_rolling` | `BIGINT` | `pa.int64()` | `YES` | Cat 4 trailing 7-day sum (`NULL` if `< 7` days available). |
| `downloads_30d_rolling` | `BIGINT` | `pa.int64()` | `YES` | Cat 4 trailing 30-day sum (`NULL` if `< 30` days available). |
| `downloads_30d_delta_pct` | `DOUBLE` | `pa.float64()` | `YES` | Cat 4 30d-over-prior-30d growth ratio (`NULL` if prior 30d `<= 0` or missing). |
| `downloads_eco_rank` | `INTEGER` | `pa.int32()` | `YES` | Within-ecosystem rank `[1..24]` by `downloads_30d_rolling`. |
| `downloads_eco_percentile` | `DOUBLE` | `pa.float64()` | `YES` | Within-ecosystem percentile `[0.0, 100.0]`. |
| `retention_window_days` | `INTEGER` | `pa.int32()` | `NO` | `548` (npm) or `180` (PyPI). |
| `downloads_source_name` | `VARCHAR` | `pa.string()` | `NO` | `'api.npmjs.org'` \| `'pypistats.org'`. |
| `metric_version` | `VARCHAR` | `pa.string()` | `NO` | e.g., `'1.0.0'`. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

### 4.8 Domain 8: Analytical Outputs, Governance & Decision Config

#### Governance & Decision Dimensions (`dim_data_source`, `dim_ingestion_run`, `dim_selection_scenario`, `dim_selection_criteria`, `fact_data_quality_result`)

1. **`dim_data_source`** (Unpartitioned): `data_source_key` (`CHAR(64)` PK), `source_code` (`VARCHAR` UK), `source_name` (`VARCHAR`), `base_url` (`VARCHAR`), `auth_mode` (`VARCHAR`: `'NONE'|'GITHUB_ACTIONS_TOKEN'`), `rate_limit_policy` (`VARCHAR`), `license_name` (`VARCHAR`), `attribution_text` (`VARCHAR`), `freshness_sla_hours` (`INTEGER`), `status` (`VARCHAR`: `'ACCEPTED_RESTRICTED'|'REJECTED'`).
2. **`dim_ingestion_run`** (Unpartitioned, append-only): `ingestion_run_id` (`UUID` PK), `started_at_utc` (`TIMESTAMPTZ`), `finished_at_utc` (`TIMESTAMPTZ`, nullable while running), `run_status` (`VARCHAR`), `trigger_type` (`VARCHAR`), `execution_env` (`VARCHAR`), `code_git_sha` (`VARCHAR`), `schema_version` (`VARCHAR`), `cohort_size` (`INTEGER`), `packages_processed` (`INTEGER`), `warnings_count` (`INTEGER`), `critical_failures_count` (`INTEGER`), `github_rate_remaining_end` (`INTEGER`, nullable).
3. **`dim_selection_scenario`** (Unpartitioned): `scenario_key` (`CHAR(64)` PK), `scenario_code` (`VARCHAR`), `scenario_version` (`VARCHAR`), `scenario_name` (`VARCHAR`), `target_persona` (`VARCHAR`), `description` (`VARCHAR`), `criteria_set_sha256` (`CHAR(64)`), `is_active` (`BOOLEAN`).
4. **`dim_selection_criteria`** (Unpartitioned): `criteria_key` (`CHAR(64)` PK), `scenario_key` (`CHAR(64)` FK), `criterion_code` (`VARCHAR`), `criterion_name` (`VARCHAR`), `metric_domain` (`VARCHAR`), `source_column` (`VARCHAR`), `direction` (`VARCHAR`), `weight` (`DECIMAL(6,4)` — sum per active `scenario_key` MUST equal `1.0000`), `is_hard_gate` (`BOOLEAN`), `hard_gate_expression` (`VARCHAR`, nullable), `missing_value_policy` (`VARCHAR`).
5. **`fact_data_quality_result`** (Partitioned by `snapshot_date=YYYY-MM-DD/`): `dq_result_key` (`CHAR(64)` PK), `ingestion_run_id` (`UUID` FK), `data_source_key` (`CHAR(64)` FK, nullable), `snapshot_date` (`DATE`), `target_layer` (`VARCHAR`: `'RAW'|'BRONZE'|'SILVER'|'GOLD'`), `target_table` (`VARCHAR`), `partition_key` (`VARCHAR`), `check_id` (`VARCHAR`), `check_name` (`VARCHAR`), `severity` (`VARCHAR`: `'CRITICAL'|'WARN'|'INFO'`), `status` (`VARCHAR`: `'PASS'|'FAIL'|'QUARANTINED'`), `records_evaluated` (`BIGINT`), `records_failed` (`BIGINT`), `failure_sample_json` (`VARCHAR`, nullable), `evaluated_at_utc` (`TIMESTAMPTZ`).

#### Gold Mart 2: `fact_ecosystem_health_snapshot`
- **Partitioning:** `snapshot_date=YYYY-MM-DD/`. **PK:** `eco_health_key` (`CHAR(64)`). **NK:** `(ecosystem_key, COALESCE(technology_category_key,'<NULL>'), snapshot_date, metric_version)`.

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `eco_health_key` | `CHAR(64)` | `pa.string()` | `NO` | PK hash. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `technology_category_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `dim_technology_category` (`NULL` = whole-ecosystem rollup). |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Partition key (`>= T0`). |
| `metric_version` | `VARCHAR` | `pa.string()` | `NO` | Calculation spec version. |
| `package_count` | `INTEGER` | `pa.int32()` | `NO` | Active packages in slice. |
| `median_downloads_30d` | `DOUBLE` | `pa.float64()` | `YES` | Median 30d downloads (`NULL` if all unavailable). |
| `median_stars` | `DOUBLE` | `pa.float64()` | `YES` | Median GitHub stars (`NULL` if unavailable). |
| `active_vuln_packages_count` | `INTEGER` | `pa.int32()` | `NO` | Count of packages with `>= 1` active unwithdrawn cluster on latest version. |
| `pct_with_build_attestation` | `DOUBLE` | `pa.float64()` | `NO` | `%` of packages with SLSA / PyPI Trusted Publisher attestation on latest. |
| `pct_resolved_graph_available` | `DOUBLE` | `pa.float64()` | `NO` | `%` of packages where `graph_status IN ('RESOLVED_WITH_EDGES','RESOLVED_EMPTY_LEAF')`. |
| `median_release_cadence_90d` | `DOUBLE` | `pa.float64()` | `YES` | Median non-yanked releases in trailing 90 days. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

#### Gold Mart 3: `fact_dependency_risk_snapshot`
- **Partitioning:** `ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`. **PK:** `dep_risk_key` (`CHAR(64)`). **NK:** `(package_key, snapshot_date, scoring_model_version)`.
- **Validation Rules:** Deterministic non-AI computation only; `exposure_tier IN ('CRITICAL_EXPOSURE','HIGH_EXPOSURE','MODERATE_LOW_EXPOSURE','UNSCORED_EXPOSURE','NO_KNOWN_ADVISORIES')`; if `active_vuln_clusters_latest > 0` and all lack severity -> `exposure_tier = 'UNSCORED_EXPOSURE'` (NEVER `NO_KNOWN_ADVISORIES` or `0` risk).

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `dep_risk_key` | `CHAR(64)` | `pa.string()` | `NO` | PK hash. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `graph_snapshot_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `fact_dependency_graph_snapshot.graph_snapshot_key`. |
| `ecosystem` | `VARCHAR` | `pa.string()` | `NO` | Partition key (`'npm'` \| `'pypi'`). |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Partition key (`>= T0`). |
| `scoring_model_version` | `VARCHAR` | `pa.string()` | `NO` | Deterministic formula version (e.g., `'1.0.0'`). |
| `active_vuln_clusters_latest` | `INTEGER` | `pa.int32()` | `NO` | `COUNT(DISTINCT alias_cluster_id)` active on latest version. |
| `critical_vuln_clusters` | `INTEGER` | `pa.int32()` | `NO` | Count of active clusters with `CRITICAL` / `CVSS >= 9.0`. |
| `high_vuln_clusters` | `INTEGER` | `pa.int32()` | `NO` | Count of active clusters with `HIGH` / `CVSS 7.0–8.9`. |
| `unscored_vuln_clusters` | `INTEGER` | `pa.int32()` | `NO` | Count of active clusters with `UNKNOWN` severity. |
| `has_malicious_release` | `BOOLEAN` | `pa.bool_()` | `NO` | `TRUE` if any active `MAL-*` matches latest version. |
| `exposure_tier` | `VARCHAR` | `pa.string()` | `NO` | Deterministic Dimension A security exposure tier. |
| `historical_vuln_clusters_24m` | `INTEGER` | `pa.int32()` | `NO` | Dimension B informational context (last 24 months, deduplicated). |
| `transitive_vuln_clusters_d2` | `INTEGER` | `pa.int32()` | `YES` | Deduplicated clusters across resolved depth 1–2 dependencies (`NULL` if graph `UNAVAILABLE_404`). |
| `direct_dep_count` | `INTEGER` | `pa.int32()` | `YES` | From `fact_dependency_graph_snapshot` (`NULL` if `404`). |
| `transitive_dep_count_d2` | `INTEGER` | `pa.int32()` | `YES` | Depth 2 indirect count (`NULL` if `404`). |
| `graph_status` | `VARCHAR` | `pa.string()` | `NO` | Mirrors graph snapshot status. |
| `days_since_last_release` | `INTEGER` | `pa.int32()` | `YES` | Days since last non-yanked release (`>= 0`). |
| `releases_90d` | `INTEGER` | `pa.int32()` | `NO` | Non-yanked releases in trailing 90 days. |
| `top_1_contributor_share` | `DOUBLE` | `pa.float64()` | `YES` | Bus-factor share (`NULL` if GitHub enrichment unavailable). |
| `scorecard_overall_score` | `DOUBLE` | `pa.float64()` | `YES` | OpenSSF Scorecard (`NULL` if unavailable). |
| `security_risk_subscore` | `DOUBLE` | `pa.float64()` | `YES` | Deterministic `[0.0, 100.0]` (`100` = highest risk). |
| `dependency_blast_subscore` | `DOUBLE` | `pa.float64()` | `YES` | Deterministic `[0.0, 100.0]` (`NULL` if graph unavailable & no fallback). |
| `maintenance_risk_subscore` | `DOUBLE` | `pa.float64()` | `YES` | Deterministic `[0.0, 100.0]`. |
| `popularity_health_subscore` | `DOUBLE` | `pa.float64()` | `YES` | Deterministic `[0.0, 100.0]` (within-ecosystem percentile). |
| `composite_risk_score` | `DOUBLE` | `pa.float64()` | `NO` | Deterministic weighted score `[0.0, 100.0]` (explicit missing-subscore renormalization). |
| `risk_tier` | `VARCHAR` | `pa.string()` | `NO` | `'LOW'` \| `'MEDIUM'` \| `'HIGH'` \| `'CRITICAL'`. |
| `is_monorepo` | `BOOLEAN` | `pa.bool_()` | `NO` | Propagated from `dim_package`. |
| `monorepo_disclosure_note` | `VARCHAR` | `pa.string()` | `YES` | Non-null badge text when `is_monorepo = TRUE`. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

#### Gold Mart 4: `fact_benchmark_ranking_snapshot`
- **Partitioning:** `snapshot_date=YYYY-MM-DD/`. **PK:** `benchmark_rank_key` (`CHAR(64)`). **NK:** `(benchmark_group_key, package_key, snapshot_date, scoring_model_version)`.

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `benchmark_rank_key` | `CHAR(64)` | `pa.string()` | `NO` | PK hash. |
| `benchmark_group_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_benchmark_group.benchmark_group_key`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `ecosystem_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_ecosystem.ecosystem_key`. |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Partition key (`>= T0`). |
| `scoring_model_version` | `VARCHAR` | `pa.string()` | `NO` | Deterministic scoring model version. |
| `rank_overall` | `INTEGER` | `pa.int32()` | `NO` | Dense rank `[1..N]` within `benchmark_group_key`. |
| `rank_within_ecosystem` | `INTEGER` | `pa.int32()` | `NO` | Dense rank within `(benchmark_group_key, ecosystem_key)`. |
| `adoption_eco_percentile` | `DOUBLE` | `pa.float64()` | `YES` | Within-ecosystem adoption percentile `[0.0, 100.0]`. |
| `composite_health_score` | `DOUBLE` | `pa.float64()` | `NO` | `100.0 - composite_risk_score` (or explicit health formula `[0..100]`). |
| `composite_risk_score` | `DOUBLE` | `pa.float64()` | `NO` | Mirrors `fact_dependency_risk_snapshot.composite_risk_score`. |
| `risk_tier` | `VARCHAR` | `pa.string()` | `NO` | `'LOW'` \| `'MEDIUM'` \| `'HIGH'` \| `'CRITICAL'`. |
| `exposure_tier` | `VARCHAR` | `pa.string()` | `NO` | Mirrors `fact_dependency_risk_snapshot.exposure_tier`. |
| `is_monorepo` | `BOOLEAN` | `pa.bool_()` | `NO` | Propagated for UI/Excel monorepo badge. |
| `monorepo_directory` | `VARCHAR` | `pa.string()` | `YES` | Propagated subpath (`'packages/core'`, etc.). |
| `cohort_size` | `INTEGER` | `pa.int32()` | `NO` | Total packages in benchmark group on `snapshot_date`. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

#### Gold Mart 5: `fact_selection_evaluation`
- **Partitioning:** `snapshot_date=YYYY-MM-DD/`. **PK:** `evaluation_key` (`CHAR(64)`). **NK:** `(scenario_key, package_key, snapshot_date, scoring_model_version)`.

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `evaluation_key` | `CHAR(64)` | `pa.string()` | `NO` | PK hash. |
| `scenario_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_selection_scenario.scenario_key`. |
| `package_key` | `CHAR(64)` | `pa.string()` | `NO` | FK -> `dim_package.package_key`. |
| `benchmark_group_key` | `CHAR(64)` | `pa.string()` | `YES` | FK -> `dim_benchmark_group.benchmark_group_key`. |
| `snapshot_date` | `DATE` | `pa.date32()` | `NO` | Partition key (`>= T0`). |
| `scoring_model_version` | `VARCHAR` | `pa.string()` | `NO` | Deterministic evaluation engine version. |
| `criteria_set_sha256` | `CHAR(64)` | `pa.string()` | `NO` | Hash of active `dim_selection_criteria` weights & gates for reproducibility. |
| `hard_gate_passed` | `BOOLEAN` | `pa.bool_()` | `NO` | `FALSE` if any `is_hard_gate = TRUE` rule failed (e.g., `has_malicious_release`, `is_archived`). |
| `disqualification_reasons_json` | `VARCHAR` | `pa.string()` | `NO` | JSON array of failed hard-gate `criterion_code`s (`'[]'` when passed). |
| `weighted_adoption_score` | `DOUBLE` | `pa.float64()` | `YES` | Weighted contribution `[0.0, 100.0]`. |
| `weighted_maintenance_score` | `DOUBLE` | `pa.float64()` | `YES` | Weighted contribution `[0.0, 100.0]`. |
| `weighted_security_score` | `DOUBLE` | `pa.float64()` | `YES` | Weighted contribution `[0.0, 100.0]`. |
| `weighted_dependency_score` | `DOUBLE` | `pa.float64()` | `YES` | Weighted contribution `[0.0, 100.0]`. |
| `weighted_community_score` | `DOUBLE` | `pa.float64()` | `YES` | Weighted contribution `[0.0, 100.0]`. |
| `total_selection_score` | `DOUBLE` | `pa.float64()` | `NO` | Deterministic weighted sum `[0.0, 100.0]` (`0.0` only if mathematically scored `0`, else renormalized). |
| `selection_rank` | `INTEGER` | `pa.int32()` | `NO` | Dense rank within `(scenario_key, snapshot_date)` (hard-gate failures ranked after passing packages). |
| `criterion_breakdown_json` | `VARCHAR` | `pa.string()` | `NO` | Transparent per-criterion raw value, normalized score, weight, and missing policy used. |
| *+ 7 Provenance Columns* | *(see §2.2)* | *(see §2.2)* | *mixed* | `source_url` .. `schema_version`. |

---

## 5. DuckDB View, Static Demo & Excel Export Contracts

### 5.1 Read-Only DuckDB Analytical Layer (`radar.duckdb`)
- **Mandatory Session Settings (Local 8 GB M3):**
  ```sql
  SET memory_limit = '1GB';
  SET threads = 4;
  SET preserve_insertion_order = false;
  SET temp_directory = '.tmp/duckdb_spill';
  ```
- **Zero-Duplication View Pattern:** Views read Gold/Silver ZSTD Parquet directly via `read_parquet(..., hive_partitioning = true, union_by_name = true)`, never duplicating multi-year Parquet into monolithic `.duckdb` table storage.
- **Latest-Snapshot Views (`v_gold_*_latest`):** Filter `QUALIFY ROW_NUMBER() OVER (PARTITION BY <natural_key> ORDER BY snapshot_date DESC) = 1` over `gold/*`.

### 5.2 Static Public Demo & Excel Export Contracts
- **Static Web Export (`dist/data/`):** Precomputed JSON shards derived exclusively from Gold Parquet (`< 25 MiB` per file, `< 20,000` total files for Cloudflare Pages; large Parquet history hosted on GitHub Releases / Cloudflare R2). Public site operates 100% independently of developer's MacBook.
- **Excel Workbook Export (`*.xlsx`):** Generated from Gold tables via `openpyxl` using `INDEX`/`MATCH` + `SUMIFS` formulas (no PivotTables, no unprefixed `XLOOKUP`), precomputed KPI summary tabs alongside scenario-matrix simulator tabs, and **MUST** pass Ubuntu CI headless LibreOffice `calculateAll()` verification before release.

---

## 6. Critical Contract Assertions (Promotion Gate Summary)

A Bronze -> Silver -> Gold run **aborts promotion** if any `CRITICAL` assertion fails in `fact_data_quality_result`:

| Check ID | Layer Gate | Severity | Assertion | Failure Action |
|---|---|---|---|---|
| `DQ_CORE_COHORT_48` | Silver -> Gold | `CRITICAL` | Active `dim_package` count = `48` (`24 npm` + `24 PyPI`); `0` occurrences of excluded `angular`, `nestjs`, `pytorch` in `ACTIVE` cohort. | Abort Gold overwrite. |
| `DQ_PK_UNIQUENESS` | Bronze -> Silver | `CRITICAL` | Zero duplicate primary keys across all 23 canonical tables within target partition. | Quarantine duplicates & abort. |
| `DQ_NO_PYPI_MINUS_ONE` | Bronze -> Silver | `CRITICAL` | `downloads_last_* >= 0 OR IS NULL` and `downloads_daily >= 0 OR IS NULL` (hard-reject `-1`). | Abort download promotion. |
| `DQ_MISSING_NOT_ZERO_OSV` | Silver -> Gold | `CRITICAL` | Zero rows where `severity_status = 'UNKNOWN'` AND `cvss_base_score IS NOT NULL` or `resolved_severity_band != 'UNKNOWN'`. | Abort vulnerability promotion. |
| `DQ_MISSING_NOT_ZERO_DEPS` | Silver -> Gold | `CRITICAL` | Zero rows where `graph_status = 'UNAVAILABLE_404'` AND (`direct_dep_count IS NOT NULL` OR `total_nodes IS NOT NULL`). | Abort graph promotion. |
| `DQ_SCENARIO_WEIGHTS_SUM` | Gold Config | `CRITICAL` | For every active `scenario_key`, `ABS(SUM(weight) - 1.0000) < 0.0001`. | Abort selection evaluation. |
| `DQ_NO_PRE_T0_CAT3` | Silver -> Gold | `CRITICAL` | `snapshot_date >= T0_DATE` for all Category 3 snapshot fact tables. | Abort snapshot promotion. |
| `DQ_DEPS_DEV_404_LAG` | Silver | `WARN` | `graph_status = 'UNAVAILABLE_404'` count logged with `is_fallback_to_requirements = TRUE`. | Promote with explicit status flag. |
| `DQ_GITHUB_RATE_LIMIT` | Silver | `WARN` | `repo_fetch_status = 'CARRIED_FORWARD_RATE_LIMIT'` logged when `403`/`429` occurs. | Promote carried-forward snapshot. |
