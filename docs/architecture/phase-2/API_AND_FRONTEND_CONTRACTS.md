# OpenSource Radar — API & Frontend Technical Contracts (Phase 2)

**Stream:** A6 — Backend, Frontend & Public Deployment Architect  
**Status:** Phase 2 Architecture & Specification (No Application Code)  
**Date (UTC):** `2026-12-04`  
**Scope:** Unified Dual-Delivery Data Contract (`/data/v1/...` Static JSON + `/api/v1/...` FastAPI), Complete Endpoint & Schema Specifications, and Full Functional/Data Contracts for All 7 Dashboard Pages.

---

## 1. Architectural Principles & Phase 1 Alignment

1. **Zero AI / Zero Paid APIs / Zero Mandatory Personal Tokens:** All metrics, rankings, dependency graphs, and recommendations are 100% deterministic. Public ingestion uses unauthenticated registries (`npm`, `PyPI`, `pypistats.org`, `deps.dev`, `OSV.dev`) and GitHub Actions' ephemeral `GITHUB_TOKEN` (`1,000 req/hr` per repo).
2. **Validated 48-Package Seed Universe (`24 npm + 24 PyPI`):** Derived strictly from `docs/research/phase-1/r4_package_registries/validated_package_universe.csv` and `repository_mapping.csv`. Excluded placeholders (`npm:angular`, `npm:nestjs`, `pypi:pytorch`) are replaced by `@angular/core`, `@nestjs/core`, and `torch`, and tracked only in the research audit log.
3. **Zero Fake or Hardcoded Data Guarantee:** Every KPI, chart series, badge, table row, and MCDA input rendered in the frontend **must** originate from Gold Parquet / DuckDB outputs serialized through the contract below. No placeholder numbers, synthetic pre-`T0` backfills, or `0`-substitution for missing values are permitted.
4. **Strict Four-Layer Historical Integrity:**
   - **Category 1 (Source-Provided Historical Events):** `npm.time`, PyPI PEP 691 `upload-time`, `deps.dev` `publishedAt`, OSV `published`/`modified`/`withdrawn`, and windowed daily downloads (`~18 months` npm via `api.npmjs.org` vs `180 days` PyPI via `pypistats.org`; PyPI JSON `info.downloads = -1` is strictly rejected).
   - **Category 2 (Current-State Metadata):** GitHub `stargazers_count`, `forks_count`, `open_issues_count`, `archived`, npm `deprecated`, PyPI `yanked`, `deps.dev` `isDefault`/`isDeprecated`.
   - **Category 3 (Forward-Only Snapshots from `T0`):** Daily/weekly snapshots starting strictly at `T0`. Pre-`T0` GitHub stars, forks, open issues, and composite risk scores are **never** backfilled or interpolated.
   - **Category 4 (Derived Historical Metrics):** Versioned analytical metrics (`scoring_model_version`) computed deterministically in Silver/Gold layers.
5. **Known Upstream Caveats Explicitly Surfaced in Contracts:**
   - **GitHub REST API Caveat:** Live `HTTP 200/304` repo endpoint payloads were `Not verified` during Phase 1 due to shared-IP `0/60` exhaustion (`HTTP 403` observed). GraphQL, `/stats/*`, and `/stargazers` are **rejected**. `10/24` npm packages live in monorepos (`monorepo_directory` populated) and must carry an explicit `is_monorepo_shared` badge so repo-level stars/commits are not misattributed to a single sub-package.
   - **`deps.dev` `:dependencies` Lag (~3+ Weeks):** Releases published after `deps.dev`'s latest resolved build return `HTTP 404` on `:dependencies`. Contracts must surface `graph_resolution_status` (`RESOLVED_EXACT` | `RESOLVED_PRIOR_VERSION` | `DECLARED_ONLY_FALLBACK` | `UNAVAILABLE`) and **never** treat `404` as `0` dependencies.
   - **OSV.dev Alias Clustering & Missing Severity:** Advisories are deduplicated by `aliases` connected components (preventing `2.00x` PyPI `GHSA-*`/`PYSEC-*` inflation). Missing CVSS/severity after alias-cluster merge **must** remain `severity_bucket = "UNKNOWN"` and `cvss_score = null`—never coerced to `0` risk.
6. **Hardware & Runtime Bounds:** Local analytics and CI exporters execute under Python `3.12`/`3.13` (`uv`), DuckDB `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false` (or `memory_limit='192MB'`, `threads=1`, single Uvicorn worker if containerized in a 512 MB cloud tier), and Node `NODE_OPTIONS="--max-old-space-size=1024"`.

---

## 2. Unified Dual-Delivery Contract Design

To achieve **zero cold starts and unlimited bandwidth** for the 24/7 public demo on **Cloudflare Pages**, while retaining a **full queryable FastAPI analytical server** for local development (8 GB M3) and optional dynamic deployments, OpenSource Radar enforces a **single canonical response contract** served via two interchangeable transports.

```text
Gold ZSTD Parquet + radar.duckdb (Read-Only Views)
       │
       ├──► [Mode A: CI Static Export] ──► /public/data/v1/**/*.json
       │                                      └── Served by Cloudflare Pages CDN (Public Demo)
       │
       └──► [Mode B: FastAPI Server]   ──► /api/v1/**/* (OpenAPI 3.1 + DuckDB READ_ONLY)
                                              └── Served locally (127.0.0.1:8000) or optional container
```

### 2.1 Transport Parity & Frontend `DataClient` Adapter

The Next.js (`output: 'export'`) frontend interacts exclusively with a typed `RadarDataClient` configured at build/runtime via `NEXT_PUBLIC_API_MODE` (`"static"` | `"api"`):

| Logical Resource | Mode A: Static JSON (`NEXT_PUBLIC_API_MODE=static`) | Mode B: FastAPI (`NEXT_PUBLIC_API_MODE=api`) | Client-Side Behavior in Static Mode |
| :--- | :--- | :--- | :--- |
| System Manifest | `GET /data/v1/manifest.json` | `GET /api/v1/manifest` | Identical JSON payload |
| Market Overview | `GET /data/v1/overview.json` | `GET /api/v1/overview` | Identical JSON payload |
| Package Catalog | `GET /data/v1/packages/index.json` | `GET /api/v1/packages?ecosystem=&category=&q=&sort=&page=&page_size=` | Fetches complete 48-row index (~45 KiB gzipped); applies identical filter/sort/pagination deterministically in JS |
| Package Detail | `GET /data/v1/packages/{eco}/{slug}.json` | `GET /api/v1/packages/{ecosystem}/{package_slug}` | Identical JSON payload (48 prebuilt files) |
| Package Time Series | `GET /data/v1/timeseries/{eco}/{slug}.json` | `GET /api/v1/packages/{ecosystem}/{package_slug}/timeseries?window=` | Fetches full package series (~15–40 KiB); slices `30d`/`90d`/`180d`/`18m`/`all` in browser |
| Ecosystem Health | `GET /data/v1/ecosystems/health.json` | `GET /api/v1/ecosystems/health?ecosystem=` | Identical JSON payload |
| Dependency Index | `GET /data/v1/dependencies/index.json` | `GET /api/v1/dependencies?ecosystem=&status=&sort=` | Fetches 48-row dependency summary; filters/sorts in browser |
| Dependency Graph Detail | `GET /data/v1/dependencies/{eco}/{slug}.json` | `GET /api/v1/dependencies/{ecosystem}/{package_slug}?depth=2` | Identical JSON payload (`nodes`, `edges`, `advisories`, max depth 2) |
| Benchmarks | `GET /data/v1/benchmarks.json` | `GET /api/v1/benchmarks?group_id=&ecosystem=` | Fetches all benchmark groups (~35 KiB); filters by `group_id` in browser |
| Selection Lab Matrix | `GET /data/v1/selection/lab.json` | `GET /api/v1/selection/lab` | Fetches normalized `fact_selection_evaluation` matrix; MCDA & sensitivity run client-side |
| Selection Evaluate | *Client-side pure TS evaluator (identical formula)* | `POST /api/v1/selection/evaluate` | Server endpoint mirrors TS evaluator for external API consumers & parity testing |
| Data & Research Quality | `GET /data/v1/research/quality.json` | `GET /api/v1/research/quality` | Identical JSON payload |
| Health Probe | `GET /data/v1/health.json` | `GET /api/v1/health` | Static build health snapshot vs live DuckDB connection check |

### 2.2 URL-Safe Slug Canonicalization for Scoped Packages

Phase 1 proved that scoped npm packages (`@angular/core`, `@nestjs/core`) cause path routing `404`s or HTTP `400` errors when slashes are left unencoded or raw `@`/`/` paths collide with static file routing.

- **Canonical Package Identifier (`package_name`):** Preserved verbatim in all JSON payloads and Gold tables (`"@angular/core"`, `"@nestjs/core"`, `"SQLAlchemy"`, `"Django"`).
- **Deterministic URL-Safe `package_slug`:**
  - Rule: lowercase, replace leading `@` with `at-`, replace `/` with `--` (e.g., `@angular/core` -> `at-angular--core`, `@nestjs/core` -> `at-nestjs--core`, `scikit-learn` -> `scikit-learn`, `SQLAlchemy` -> `sqlalchemy`).
  - Both Static JSON filenames (`/data/v1/packages/npm/at-angular--core.json`) and FastAPI path parameters (`/api/v1/packages/npm/at-angular--core`) accept `package_slug`. FastAPI also accepts percent-encoded canonical names (`%40angular%2Fcore`) and normalizes them to the same `package_key = SHA256(ecosystem || ':' || normalized_name)`.

### 2.3 Cloudflare Pages Size & File-Count Compliance

- Every static JSON artifact under `/public/data/v1/` is size-checked in CI and **must remain `< 1 MiB`** (far below Cloudflare Pages' **`25 MiB`** single-file cap).
- Total generated JSON files for the 48-package universe:
  - `manifest.json` (1) + `overview.json` (1) + `packages/index.json` (1) + `packages/{eco}/{slug}.json` (48) + `timeseries/{eco}/{slug}.json` (48) + `ecosystems/health.json` (1) + `dependencies/index.json` (1) + `dependencies/{eco}/{slug}.json` (48) + `benchmarks.json` (1) + `selection/lab.json` (1) + `research/quality.json` (1) + `health.json` (1) = **153 JSON files** (well below the **`20,000`** file-count limit).

---

## 3. Canonical Response Envelopes, Headers & Error Semantics

### 3.1 Standard Success Envelope

Every `/data/v1/*.json` file and every `/api/v1/*` `200 OK` response wraps its payload in `ApiResponse<T>`:

```typescript
// TypeScript Canonical Contract
export type FreshnessStatus = "FRESH" | "PARTIAL" | "STALE" | "DEGRADED";

export interface SourceAttributionItem {
  source_id: string;            // e.g., "deps_dev", "osv_dev", "github_rest", "npm_registry", "pypi_simple", "pypistats"
  display_name: string;
  license: string;              // e.g., "CC-BY 4.0", "Apache 2.0", "Public Registry Metadata"
  url: string;
  window_note: string | null;   // e.g., "180-day retention (pypistats.org)" | "~18-month retention (api.npmjs.org)"
}

export interface FreshnessMeta {
  snapshot_date: string;        // YYYY-MM-DD (UTC)
  pipeline_run_id: string;      // UUID v4
  generated_at_utc: string;     // ISO-8601 UTC
  t0_baseline_date: string;     // YYYY-MM-DD (UTC) - earliest Category 3 forward snapshot
  status: FreshnessStatus;
  stale_sources: string[];      // e.g., ["github_rest"] if rate-limited or lagged
  data_completeness_pct: number;// 0.0 .. 100.0
  caveats: string[];            // Human-readable flags surfaced in UI badges
}

export interface PaginationMeta {
  page: number;                 // 1-indexed
  page_size: number;            // 1..100
  total_items: number;
  total_pages: number;
}

export interface ApiResponse<T> {
  api_version: "1.0.0";
  gold_schema_version: string;  // e.g., "1.0.0"
  freshness: FreshnessMeta;
  attribution: SourceAttributionItem[];
  pagination?: PaginationMeta;
  data: T;
}
```

### 3.2 Structured Error Envelope & HTTP Status Codes

Used by FastAPI `/api/v1/*` and mirrored by the frontend `RadarDataClient` when a static JSON fetch fails or returns an unexpected payload:

```typescript
export type ErrorCode =
  | "BAD_REQUEST"
  | "INVALID_ECOSYSTEM"
  | "PACKAGE_NOT_FOUND"
  | "SNAPSHOT_NOT_FOUND"
  | "VALIDATION_ERROR"
  | "RATE_LIMITED"
  | "UPSTREAM_DATA_UNAVAILABLE"
  | "INTERNAL_ERROR";

export interface ApiErrorEnvelope {
  api_version: "1.0.0";
  error: {
    code: ErrorCode;
    message: string;
    details?: Record<string, unknown>;
    request_id: string;
    timestamp_utc: string;
  };
}
```

| HTTP Status | Trigger Condition | Headers Returned |
| :--- | :--- | :--- |
| `200 OK` | Valid payload returned | `ETag`, `Cache-Control`, `Content-Type: application/json; charset=utf-8` |
| `304 Not Modified` | Client `If-None-Match` matches current `ETag` | `ETag`, `Cache-Control` (empty body) |
| `400 Bad Request` | Malformed query parameter (e.g., invalid `sort` field or `ecosystem` not in `npm\|pypi`) | `Cache-Control: no-store` |
| `404 Not Found` | Unknown `package_slug`, `group_id`, or `snapshot_date` | `Cache-Control: public, max-age=60` |
| `422 Unprocessable Entity` | Pydantic validation failure on `POST /api/v1/selection/evaluate` (e.g., negative weights or all-zero weights) | `Cache-Control: no-store` |
| `429 Too Many Requests` | Optional FastAPI server rate-limiter triggered (`Retry-After` seconds included) | `Retry-After`, `Cache-Control: no-store` |
| `500 Internal Server Error` | Unhandled DuckDB query exception (sanitized; zero stack traces leaked) | `Cache-Control: no-store` |
| `503 Service Unavailable` | Gold Parquet / `radar.duckdb` mount missing or failing integrity check | `Retry-After: 30`, `Cache-Control: no-store` |

### 3.3 Caching & `ETag` Strategy

- **Static Mode (Cloudflare Pages):**
  - `/data/v1/manifest.json` & `/data/v1/health.json`: `Cache-Control: public, max-age=60, must-revalidate` (ensures clients immediately detect newly promoted `latest_valid.json` runs).
  - `/data/v1/**/*.json` (all other JSON marts): `Cache-Control: public, max-age=300, stale-while-revalidate=3600` + Cloudflare auto-generated weak/strong `ETag`. When a new deploy runs on Cloudflare Pages, edge caches purge atomically on deployment.
- **FastAPI Mode (Local / Optional Server):**
  - Computes deterministic `ETag: "W/\"${pipeline_run_id}:${endpoint_hash}\""` on startup/per-manifest-reload; supports `If-None-Match` -> `304 Not Modified`.
  - Sets `Cache-Control: public, max-age=300` on read endpoints and `Cache-Control: no-store` on `POST /api/v1/selection/evaluate` and `/api/v1/health`.

---

## 4. Complete API Endpoint Specifications & Schemas

Below is the complete catalog of endpoints, Pydantic v2 / TypeScript equivalents, query parameters, and Gold table bindings.

### 4.1 Shared Domain Models (TypeScript + Pydantic v2)

```typescript
// TypeScript Shared Models
export type EcosystemId = "npm" | "pypi";
export type SeverityBucket = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "UNKNOWN";
export type GraphResolutionStatus =
  | "RESOLVED_EXACT"
  | "RESOLVED_PRIOR_VERSION"
  | "DECLARED_ONLY_FALLBACK"
  | "UNAVAILABLE";
export type RiskTier = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface PackageSummary {
  package_key: string;
  ecosystem: EcosystemId;
  package_name: string;
  package_slug: string;
  category_id: string;
  category_name: string;
  latest_version: string;
  is_prerelease_latest: boolean;
  is_deprecated_or_yanked_latest: boolean;
  license_spdx: string | null;
  license_source: string;
  downloads_30d: number | null;
  downloads_window_days: 180 | 548;   // 180d pypistats.org vs ~18mo (548d) api.npmjs.org
  downloads_source: string;
  repo_full_name: string;             // e.g., "nestjs/nest"
  is_monorepo_shared: boolean;
  monorepo_directory: string | null;
  stars_count: number | null;         // Category 3 (null only if GitHub unavailable)
  forks_count: number | null;
  open_issues_count: number | null;
  openssf_scorecard_overall: number | null;
  direct_dep_count: number | null;
  transitive_dep_count_d2: number | null;
  graph_resolution_status: GraphResolutionStatus;
  deps_dev_lag_days: number | null;
  active_vuln_count: number;          // Alias-clustered Dimension A count
  unknown_severity_vuln_count: number;
  has_malicious_advisory: boolean;    // OpenSSF MAL-* flag
  composite_health_score: number;     // 0..100
  composite_risk_score: number;       // 0..100
  risk_tier: RiskTier;
  snapshot_date: string;
}
```

```python
# Pydantic v2 Canonical Server Models (Python 3.12 / 3.13)
from __future__ import annotations
from datetime import date, datetime
from typing import Generic, Literal, Optional, TypeVar
from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")
EcosystemId = Literal["npm", "pypi"]
SeverityBucket = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
GraphResolutionStatus = Literal[
    "RESOLVED_EXACT",
    "RESOLVED_PRIOR_VERSION",
    "DECLARED_ONLY_FALLBACK",
    "UNAVAILABLE",
]
RiskTier = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
FreshnessStatus = Literal["FRESH", "PARTIAL", "STALE", "DEGRADED"]


class SourceAttributionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    display_name: str
    license: str
    url: str
    window_note: Optional[str] = None


class FreshnessMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_date: date
    pipeline_run_id: str
    generated_at_utc: datetime
    t0_baseline_date: date
    status: FreshnessStatus
    stale_sources: list[str]
    data_completeness_pct: float = Field(ge=0.0, le=100.0)
    caveats: list[str]


class PaginationMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total_items: int = Field(ge=0)
    total_pages: int = Field(ge=0)


class ApiResponse(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="forbid")
    api_version: Literal["1.0.0"] = "1.0.0"
    gold_schema_version: str
    freshness: FreshnessMeta
    attribution: list[SourceAttributionItem]
    pagination: Optional[PaginationMeta] = None
    data: T


class PackageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    package_key: str
    ecosystem: EcosystemId
    package_name: str
    package_slug: str
    category_id: str
    category_name: str
    latest_version: str
    is_prerelease_latest: bool
    is_deprecated_or_yanked_latest: bool
    license_spdx: Optional[str]
    license_source: str
    downloads_30d: Optional[int]
    downloads_window_days: Literal[180, 548]
    downloads_source: str
    repo_full_name: str
    is_monorepo_shared: bool
    monorepo_directory: Optional[str]
    stars_count: Optional[int]
    forks_count: Optional[int]
    open_issues_count: Optional[int]
    openssf_scorecard_overall: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    direct_dep_count: Optional[int]
    transitive_dep_count_d2: Optional[int]
    graph_resolution_status: GraphResolutionStatus
    deps_dev_lag_days: Optional[int]
    active_vuln_count: int = Field(ge=0)
    unknown_severity_vuln_count: int = Field(ge=0)
    has_malicious_advisory: bool
    composite_health_score: float = Field(ge=0.0, le=100.0)
    composite_risk_score: float = Field(ge=0.0, le=100.0)
    risk_tier: RiskTier
    snapshot_date: date
```

### 4.2 Endpoint Specifications

#### 1. `GET /manifest` (`/data/v1/manifest.json` <-> `/api/v1/manifest`)
- **Gold Tables:** `dim_ingestion_run`, `fact_data_quality_result`, `dim_data_source`.
- **Response `data`:**
  - `active_run_id`, `snapshot_date`, `t0_baseline_date`, `previous_valid_run_id`
  - `artifact_urls`: `{ parquet_archive_url, duckdb_url, excel_workbook_url }`
  - `counts`: `{ total_packages: 48, npm_packages: 24, pypi_packages: 24, total_repositories: number, total_active_advisory_clusters: number }`
  - `source_status`: array of `{ source_id, last_success_utc, http_status_summary, is_stale, lag_note }`.

#### 2. `GET /overview` (`/data/v1/overview.json` <-> `/api/v1/overview`)
- **Gold Tables:** `fact_package_snapshot`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `dim_package`, `dim_technology_category`, `dim_repository`.
- **Response `data`:**
  - `kpis`: `{ tracked_packages: 48, ecosystems: 2, total_30d_downloads_npm, total_30d_downloads_pypi, packages_with_active_vulns, total_active_advisory_clusters, unknown_severity_clusters, median_composite_health_score, deps_dev_lagged_packages_count, monorepo_shared_packages_count }` (note: npm and PyPI 30d downloads are reported separately alongside combined sum to respect differing `api.npmjs.org` vs `pypistats.org` measurement semantics).
  - `category_breakdown`: array of `{ category_id, category_name, ecosystem_counts: { npm, pypi }, avg_health_score, avg_risk_score, active_vuln_packages }`.
  - `risk_tier_distribution`: `{ LOW, MEDIUM, HIGH, CRITICAL }` counts by ecosystem.
  - `top_adopted`: top 10 packages per ecosystem by `downloads_30d` (never pooled cross-ecosystem without normalized rank).
  - `attention_queue`: packages flagged with `active_vuln_count > 0`, `deps_dev_lag_days > 14`, `is_prerelease_latest == true` (e.g., `prisma@8.0.0-rc.40`), or `unknown_severity_vuln_count > 0`.

#### 3. `GET /packages` (`/data/v1/packages/index.json` <-> `/api/v1/packages`)
- **Query Params (FastAPI; mirrored in client JS filter engine):**
  - `ecosystem`: `npm | pypi` (optional)
  - `category_id`: string (optional)
  - `risk_tier`: `LOW | MEDIUM | HIGH | CRITICAL` (optional)
  - `monorepo_only`: boolean (optional)
  - `has_active_vulns`: boolean (optional)
  - `graph_status`: `GraphResolutionStatus` (optional)
  - `q`: case-insensitive substring match on `package_name`, `repo_full_name`, `category_name` (max 64 chars)
  - `sort`: `-downloads_30d | downloads_30d | -stars_count | -composite_health_score | -composite_risk_score | -active_vuln_count | package_name` (default `-composite_health_score`)
  - `page`: integer `>= 1` (default `1`)
  - `page_size`: integer `1..100` (default `24`)
- **Gold Tables:** `dim_package`, `dim_ecosystem`, `dim_technology_category`, `dim_repository`, `fact_package_snapshot`, `fact_repository_snapshot`, `fact_dependency_risk_snapshot`, `fact_dependency_graph_snapshot`.
- **Response `data`:** `{ items: PackageSummary[], facets: { categories, ecosystems, risk_tiers } }`.

#### 4. `GET /packages/{ecosystem}/{package_slug}` (`/data/v1/packages/{eco}/{slug}.json` <-> `/api/v1/packages/{ecosystem}/{package_slug}`)
- **Gold Tables:** `dim_package`, `dim_repository`, `fact_package_snapshot`, `fact_repository_snapshot`, `fact_package_release`, `fact_dependency_graph_snapshot`, `fact_dependency_risk_snapshot`, `fact_data_quality_result`.
- **Response `data`:**
  - `summary`: `PackageSummary`
  - `repository`: `{ repo_key, repo_full_name, canonical_url, homepage_url, default_branch, created_at_utc, pushed_at_utc, primary_language, languages_breakdown: Record<string, number>, topics: string[], is_fork, is_archived, is_monorepo_shared, monorepo_directory, stars_count, forks_count, open_issues_count, watchers_count, commits_7d, commits_30d, top_1_contributor_share, top_3_contributor_share, openssf_scorecard_overall, scorecard_checked_at_utc, github_fetch_status, carried_forward_from_run_id }`
  - `release_metrics`: `{ total_releases_count, yanked_or_deprecated_count, releases_last_90d, median_days_between_releases, latest_published_at_utc, recent_releases: Array<{ version, published_at_utc, is_prerelease, is_yanked_or_deprecated }> }`
  - `lineage_flags`: `{ cohort_decision: "INCLUDED" | "REPLACEMENT_INCLUDED", replaced_package: string | null, registry_caveats: string[] }`.

#### 5. `GET /packages/{ecosystem}/{package_slug}/timeseries` (`/data/v1/timeseries/{eco}/{slug}.json` <-> `/api/v1/packages/{ecosystem}/{package_slug}/timeseries`)
- **Query Params (FastAPI; sliced client-side in Static mode):** `window=30d|90d|180d|18m|all` (default `all`).
- **Gold Tables:** `fact_adoption_metrics_daily`, `fact_package_release`, `fact_repository_snapshot`, `fact_package_snapshot`.
- **Response `data`:**
  - `category_1_downloads`: `{ source, max_window_days: 180 | 548, includes_ci_mirror_traffic: true, series: Array<{ date: string, downloads: number }> }`
  - `category_1_release_timeline`: `Array<{ month: string, release_count: number, prerelease_count: number }>`
  - `category_3_forward_snapshots`: `{ t0_baseline_date: string, note: "Forward-only snapshots from T0; pre-T0 values are intentionally omitted.", series: Array<{ snapshot_date: string, stars_count: number | null, forks_count: number | null, open_issues_count: number | null, composite_health_score: number, composite_risk_score: number, active_vuln_count: number, carried_forward: boolean }> }`.

#### 6. `GET /ecosystems/health` (`/data/v1/ecosystems/health.json` <-> `/api/v1/ecosystems/health`)
- **Query Params:** `ecosystem=npm|pypi` (optional).
- **Gold Tables:** `dim_ecosystem`, `fact_ecosystem_health_snapshot`, `fact_package_snapshot`, `fact_repository_snapshot`, `fact_package_release`.
- **Response `data`:**
  - `ecosystems`: array of `{ ecosystem, package_count, active_releases_90d_median, yanked_or_deprecated_packages_count, prerelease_as_latest_count, downloads_window_days, downloads_30d_p50, downloads_30d_p90, stars_p50, scorecard_coverage_pct, scorecard_median, active_vuln_packages_count, unknown_severity_ratio_pct, license_distribution: Array<{ license_spdx: string, count: number }>, health_score_distribution: Array<{ bucket: string, count: number }> }`
  - `cross_ecosystem_comparability_notes`: explicit array noting `180d` vs `18mo` download windows, PyPI `yanked` vs npm `deprecated`, and monorepo star sharing (`10/24` npm packages).

#### 7. `GET /dependencies` (`/data/v1/dependencies/index.json` <-> `/api/v1/dependencies`)
- **Query Params:** `ecosystem`, `graph_status`, `has_active_vulns`, `sort=-transitive_dep_count_d2|-active_vuln_count|-direct_dep_count`.
- **Gold Tables:** `fact_dependency_graph_snapshot`, `fact_dependency_risk_snapshot`, `dim_package`, `bridge_package_advisory`, `dim_vulnerability`.
- **Response `data`:**
  - `summary`: `{ total_packages: 48, resolved_live_count, fallback_requirements_count, carried_forward_count, unavailable_count, total_unique_advisory_clusters, clusters_with_unknown_severity, malicious_package_flags_count }`
  - `items`: array of `{ package_key, ecosystem, package_name, package_slug, evaluated_version, graph_resolution_status, deps_dev_lag_days, fallback_reason, direct_dep_count, transitive_dep_count_d2, max_depth_observed, active_vuln_count, critical_count, high_count, medium_count, low_count, unknown_severity_count, historical_vuln_count_dim_b, has_malicious_advisory, dependency_risk_subscore }`.

#### 8. `GET /dependencies/{ecosystem}/{package_slug}` (`/data/v1/dependencies/{eco}/{slug}.json` <-> `/api/v1/dependencies/{ecosystem}/{package_slug}`)
- **Query Params:** `depth=1|2` (default `2`, hard max `2`).
- **Gold Tables:** `fact_dependency_graph_snapshot`, `fact_resolved_dependency_edge`, `fact_dependency_declaration`, `bridge_package_advisory`, `dim_vulnerability`.
- **Response `data`:**
  - `package`: `{ ecosystem, package_name, package_slug, evaluated_version, latest_version, graph_resolution_status, deps_dev_lag_days, max_depth_capped: 2, truncated_at_node_cap: boolean }`
  - `graph`: `{ nodes: Array<{ node_id, ecosystem, package_name, version, depth: 0 | 1 | 2, is_bundled, active_vuln_count, max_severity: SeverityBucket | null }>, edges: Array<{ source_node_id, target_node_id, relation_type: "DIRECT" | "INDIRECT", depth: 1 | 2, is_bundled }> }`
  - `declared_requirements`: `Array<{ target_name, requirement_spec, scope: "RUNTIME" | "OPTIONAL" | "PEER" }>` (always populated from `:requirements` / registry manifest even when `:dependencies` returns `404` due to ~3-wk lag)
  - `advisories_dimension_a` (active exposure on evaluated/latest version): `Array<{ cluster_id, primary_id, aliases: string[], summary, cvss_score: number | null, severity_bucket: SeverityBucket, is_malicious_package: boolean, affected_package, fixed_version: string | null, published_at_utc, modified_at_utc, source_attribution: string }>`
  - `advisories_dimension_b_summary` (historical package advisory context): `{ historical_cluster_count: number, withdrawn_count: number, note: string }`.

#### 9. `GET /benchmarks` (`/data/v1/benchmarks.json` <-> `/api/v1/benchmarks`)
- **Query Params:** `group_id` (optional), `ecosystem` (optional).
- **Gold Tables:** `dim_benchmark_group`, `fact_benchmark_ranking_snapshot`, `dim_package`, `fact_package_snapshot`.
- **Response `data`:**
  - `groups`: `Array<{ group_id, group_name, description, ecosystem_scope: "npm" | "pypi" | "cross_ecosystem", comparability_caveat: string | null, members: Array<{ rank: number, package_key, ecosystem, package_name, package_slug, composite_health_score, composite_risk_score, downloads_30d, downloads_percentile_in_group: number, velocity_percentile_in_group: number, security_percentile_in_group: number, dependency_efficiency_percentile: number, stars_count: number | null, direct_dep_count: number | null, active_vuln_count: number }> }>`.

#### 10. `GET /selection/lab` (`/data/v1/selection/lab.json` <-> `/api/v1/selection/lab`) & `POST /api/v1/selection/evaluate`
- **Gold Tables:** `dim_selection_criteria`, `dim_selection_scenario`, `fact_selection_evaluation`, `fact_package_snapshot`.
- **Response `data` (`GET`):**
  - `criteria`: `Array<{ criterion_id: string, label: string, description: string, direction: "MAXIMIZE" | "MINIMIZE", default_weight: number, source_metrics: string[] }>`
    - Canonical 5 criteria (matching `ANALYTICAL_METHODOLOGY.md` & `EXCEL_ANALYTICS_SPECIFICATION.md`):
      1. `adoption_momentum` (normalized 30d download rank/percentile within ecosystem, `MAXIMIZE`)
      2. `maintenance_health` (Engine 2 `ecosystem_health_score`: release cadence, commit recency, bus factor, release hygiene, `MAXIMIZE`)
      3. `security_posture` (inverse of Dimension A active exposure `100 - S_security`, `MAXIMIZE`)
      4. `dependency_hygiene` (inverse of bounded depth-2 blast radius `100 - S_blast_radius`, `MAXIMIZE`)
      5. `license_clarity` (inverse of SPDX license risk `100 - S_license`, `MAXIMIZE`)
  - `scenarios`: `Array<{ scenario_id, name, description, weights: Record<string, number>, hard_constraints: { exclude_deprecated_or_yanked: boolean, exclude_malicious_advisory: boolean, max_active_critical_vulns: number | null, require_osi_license: boolean } }>` (canonical 5 presets: `BALANCED`, `SECURITY_FIRST`, `ADOPTION_FIRST`, `MAINTENANCE_FIRST`, `ENTERPRISE_COMPLIANCE`).
  - `candidates`: `Array<{ package_key, ecosystem, package_name, package_slug, category_id, category_name, is_monorepo_shared, is_deprecated_or_yanked_latest, has_malicious_advisory, active_critical_vulns: number, unknown_severity_vuln_count: number, raw_metrics: Record<string, number | null>, normalized_scores: Record<string, number>, data_completeness_flag: "FULL" | "PARTIAL" }>` (every normalized score in `[0.0, 100.0]` is computed from real Gold tables—zero mock inputs).
- **`POST /api/v1/selection/evaluate` Request Body (Pydantic / TS):**
  - `{ ecosystem_filter?: "npm" | "pypi" | "all", category_ids?: string[], weights: Record<string, number>, hard_constraints: {...}, sensitivity_target_criterion?: string }`
  - Returns deterministic ranked list + sensitivity sweep (`weight` varied across `0.00` to `0.60` in `0.05` increments, re-normalizing remaining weights proportionally).

#### 11. `GET /research/quality` (`/data/v1/research/quality.json` <-> `/api/v1/research/quality`)
- **Gold Tables:** `dim_data_source`, `dim_ingestion_run`, `fact_data_quality_result`, `dim_package`.
- **Response `data`:**
  - `methodology`: `{ four_layer_rules, t0_baseline_date, scoring_model_version, osv_dedup_method, deps_dev_lag_policy, excel_recalc_policy }`
  - `sources`: `Array<{ source_id, display_name, license, retention_window, endpoint_pattern, rate_limit_policy, current_status, last_verified_utc }>`
  - `recent_runs`: `Array<{ pipeline_run_id, snapshot_date, started_at_utc, finished_at_utc, status, trigger_type, code_git_sha, records_fetched, github_rate_limit_remaining, data_completeness_pct }>`
  - `quality_checks`: `Array<{ check_id, check_name, table_name, status: "PASS" | "WARN" | "FAIL", observed_value: string, threshold: string, evaluated_at_utc }>`
  - `cohort_audit`: explicit 3-row replacement record (`npm:angular -> @angular/core`, `npm:nestjs -> @nestjs/core`, `pypi:pytorch -> torch`) + 48-package validation summary.
  - `phase_links`: links to Phase 1 and Phase 2 documentation files and downloadable Gold Parquet / `radar.duckdb` / `.xlsx` artifacts.

#### 12. `GET /health` (`/data/v1/health.json` <-> `/api/v1/health`)
- **Response `data`:** `{ status: "ok" | "degraded", mode: "static" | "fastapi", duckdb_version: string | null, active_run_id: string, snapshot_date: string }`.

---

## 5. Dashboard Contracts — All 7 Required Pages

Every page shares a global **Freshness & Caveat Banner** driven by `freshness` from `/manifest` and `/overview`:
- **`FRESH`**: Green indicator — *"Snapshot `{snapshot_date}` | Run `{pipeline_run_id_short}` | `{data_completeness_pct}%` complete."*
- **`PARTIAL`**: Amber badge — *"Partial coverage (`{data_completeness_pct}%`): `{caveats}` (e.g., `deps.dev :dependencies` lag on N recent releases)."*
- **`STALE` / `DEGRADED`**: Red/Amber warning banner — *"Stale source(s): `{stale_sources}` — displaying last valid snapshot from `{snapshot_date}`."*

Every page also renders a collapsible **Source Attribution Footer** showing `CC-BY 4.0` (`deps.dev`, `OSV.dev` GHSA/PYSEC/NVD), `Apache 2.0` (`OpenSSF MAL-*`), GitHub REST API, npm Registry/Downloads, and PyPI/pypistats.org with explicit `180d` vs `18mo` window disclosures.

---

### Page 1: Technology Market Overview (`/`)

- **User Goal:** Assess the overall health, adoption leaders, security posture, and freshness anomalies across the 48-package universe at a glance.
- **Data Dependencies:**
  - Endpoints: `GET /manifest`, `GET /overview`, `GET /packages`
  - Gold Tables: `dim_ingestion_run`, `fact_package_snapshot`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `dim_package`, `dim_technology_category`, `dim_repository`.
- **KPIs (Cards):**
  1. **Tracked Universe:** `48` Packages (`24 npm` / `24 PyPI`) — derived from `dim_package` count.
  2. **npm 30d Downloads (Top Ecosystem Volume):** Sum across 24 npm packages (`api.npmjs.org`, `~18mo` source window).
  3. **PyPI 30d Downloads:** Sum across 24 PyPI packages (`pypistats.org`, `180d` source window — explicitly never summed silently with npm in a single unlabelled number).
  4. **Active Advisory Exposure (Dimension A):** Count of packages with `active_vuln_count > 0` + total alias-clustered active CVEs + count of `UNKNOWN` severity clusters.
  5. **Median Composite Health Score:** `0–100` across 48 packages (`fact_package_snapshot`).
  6. **Data Pipeline Alerts:** Count of packages hitting `deps.dev :dependencies` lag (`DECLARED_ONLY_FALLBACK` / `RESOLVED_PRIOR_VERSION`) or `RC`/`prerelease` latest tags.
- **Visualizations:**
  1. **Health vs. Risk Quadrant Scatter Plot:** X = `composite_health_score` (`0–100`), Y = `composite_risk_score` (`0–100`), color = `ecosystem` (`npm` vs `pypi`), point size = log(`downloads_30d`), tooltip notes monorepo status.
  2. **Category Matrix Horizontal Bar Chart:** Average health & active vulnerability counts grouped by `dim_technology_category`.
  3. **Risk Tier Stacked Bar (npm vs. PyPI):** Counts across `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
  4. **Attention Queue Table:** Flagged packages (`active_vuln_count > 0`, `has_malicious_advisory`, `is_prerelease_latest`, `deps_dev_lag_days > 14`).
- **Filters:** Ecosystem (`All` | `npm` | `pypi`), Technology Category multi-select, Risk Tier filter.
- **Interactions:** Clicking any scatter point or Attention Queue row navigates to `/repositories/{ecosystem}/{package_slug}`; toggling ecosystem updates charts and splits download KPIs cleanly.
- **Empty State:** If a filter combination matches `0` packages (e.g., `CRITICAL` + `npm` when none are critical), display *"No tracked packages match the selected filters in snapshot `{snapshot_date}`"* with a **"Reset Filters"** action.
- **Loading State:** Skeleton KPI cards (6), scatter plot placeholder grid, and 5-row skeleton table while `/overview` resolves.
- **Error State:** Non-blocking error card displaying `error.code`, `error.message`, `request_id`, and a **"Retry"** button; if `/manifest` loaded but `/overview` failed, link to `/research` for run diagnostics.
- **Source Attribution:** `CC-BY 4.0` (`deps.dev`, `OSV.dev`), `Apache 2.0` (`OpenSSF MAL-*`), GitHub REST, npm, PyPI/pypistats.
- **Data Freshness Display:** Header badge showing `snapshot_date`, `t0_baseline_date`, `status` (`FRESH`/`PARTIAL`/`STALE`), and explicit count of lagged `deps.dev` graphs.

---

### Page 2: Repository Explorer (`/repositories` and `/repositories/[ecosystem]/[package_slug]`)

- **User Goal:** Search, sort, and inspect individual packages and their mapped GitHub repositories, release cadences, license provenance, and `T0+` historical trajectories.
- **Data Dependencies:**
  - Endpoints: `GET /packages`, `GET /packages/{ecosystem}/{package_slug}`, `GET /packages/{ecosystem}/{package_slug}/timeseries`
  - Gold Tables: `dim_package`, `dim_repository`, `dim_technology_category`, `fact_package_snapshot`, `fact_repository_snapshot`, `fact_package_release`, `fact_adoption_metrics_daily`, `fact_dependency_risk_snapshot`, `fact_data_quality_result`.
- **KPIs (Detail View):**
  1. **Latest Version & Status:** `latest_version` + `is_prerelease_latest` / `is_deprecated_or_yanked_latest` badge.
  2. **30-Day Downloads:** Numeric count + source & window badge (`180d pypistats.org` vs `~18mo api.npmjs.org`).
  3. **GitHub Stars / Forks / Open Issues:** Category 3 values + `is_monorepo_shared` badge (`"Monorepo metric: packages/core in angular/angular"`) when `is_monorepo_shared == true`.
  4. **OpenSSF Scorecard:** `0.0–10.0` or `"Not Available"` (with `scorecard_checked_at_utc`, warning if `> 100` days old).
  5. **Bus Factor Concentration:** `top_1_contributor_share` & `top_3_contributor_share` (from `/contributors?per_page=10&anon=1`).
  6. **Active Vulnerabilities (Dim A):** Count + `unknown_severity_vuln_count` callout.
- **Visualizations:**
  1. **Catalog Explorer Data Grid (`/repositories`):** Sortable, searchable table of all 48 packages with inline spark/status pills.
  2. **Category 1 Download Trend Area Chart:** Daily downloads (`180d` for PyPI, up to `18m` for npm), with explicit annotation: *"Includes CI/mirror traffic; window bounded by upstream retention."*
  3. **Category 1 Release Cadence Bar Chart:** Monthly release & prerelease counts from `npm.time` / PyPI PEP 691 `upload-time`.
  4. **Category 3 Forward-Only Trajectory Chart (`T0+`):** Stars, open issues, and `composite_risk_score` starting strictly at `t0_baseline_date` (no pre-`T0` line rendered; shaded *"Pre-T0 Not Collected (No Backfill)"* region if user selects `All`).
  5. **Language Composition Bar:** Horizontal stacked bar from GitHub `/languages` byte counts.
- **Filters:**
  - List view: `ecosystem`, `category_id`, `risk_tier`, `monorepo_only`, `has_active_vulns`, `graph_status`, free-text `q`, `sort`.
  - Detail view: Time-series window selector (`30d` | `90d` | `180d` | `18m` [disabled/noted for PyPI] | `all`).
- **Interactions:** Search-as-you-type filtering, column sorting, scoped slug routing (`/repositories/npm/at-angular--core`), deep-link tab to `/dependencies` for the package, and expandable Release History table.
- **Empty State:**
  - List: Zero matching packages -> *"No packages match query `{q}`"* + reset button.
  - Detail `T0+` chart on Day 1 (`T0`): If `category_3_forward_snapshots.series.length <= 1`, display single baseline point with banner *"T0 baseline established on `{t0_baseline_date}`. Multi-day trajectory populates on subsequent scheduled runs."*
- **Loading State:** Table skeleton (12 rows) on list view; tabbed chart & KPI skeletons on detail view.
- **Error State:** `404 PACKAGE_NOT_FOUND` renders clean message with link back to `/repositories` (and explains replacement if user searched legacy `angular`, `nestjs`, or `pytorch`); network/API errors render retry card.
- **Source Attribution:** GitHub REST API, npm Registry & Downloads, PyPI PEP 691 Simple JSON, `pypistats.org`, `deps.dev` (`CC-BY 4.0`), `OSV.dev` (`CC-BY 4.0`).
- **Data Freshness Display:** Package-level `snapshot_date`, `carried_forward_from_run_id` badge if GitHub ETag returned `304` or fell back, and `deps_dev_lag_days` pill.

---

### Page 3: Ecosystem Health (`/ecosystems`)

- **User Goal:** Compare structural health, release hygiene, licensing fragmentation, scorecard coverage, and vulnerability density between the **npm** (`24` packages) and **PyPI** (`24` packages) ecosystems without invalid cross-source aggregation.
- **Data Dependencies:**
  - Endpoints: `GET /ecosystems/health`, `GET /packages`
  - Gold Tables: `dim_ecosystem`, `fact_ecosystem_health_snapshot`, `fact_package_snapshot`, `fact_repository_snapshot`, `fact_package_release`.
- **KPIs (Side-by-Side npm vs. PyPI Cards):**
  1. **Median 90-Day Release Velocity** (`fact_package_release`).
  2. **Packages with Yanked/Deprecated Releases** (`15/24` PyPI yanked history pattern vs npm `deprecated` tags).
  3. **OpenSSF Scorecard Coverage % & Median Score.**
  4. **Packages with Active Advisories (%) & Unknown-Severity Ratio (%).**
  5. **Monorepo Repo-Sharing Incidence** (`10/24` npm vs `0/24` PyPI in validated universe).
- **Visualizations:**
  1. **Grouped Comparison Bar / Box Summary:** Health score buckets (`0-25`, `25-50`, `50-75`, `75-100`) for npm vs PyPI.
  2. **License SPDX Distribution Treemap / Stacked Bar:** Shows `MIT`, `BSD-3-Clause`, `Apache-2.0`, compound PEP 639 expressions (`numpy`, `torch`), and fallback classifier licenses (`scipy`, `seaborn`).
  3. **Download Distribution Comparison (Log-Scale Dot/Percentile Plot):** `p50` and `p90` plotted in separate side-by-side facets with explicit `548d` (npm) vs `180d` (PyPI) subtitles.
  4. **Prerelease & Yank Hygiene Table:** Highlights packages with `RC` tagged as `latest` (`prisma@8.0.0-rc.40`) or elevated historical yank counts (`polars`).
- **Filters:** Ecosystem focus (`Compare Both` | `npm only` | `pypi only`), Technology Category filter.
- **Interactions:** Clicking any license segment or hygiene row filters the underlying package drill-down drawer or navigates to `/repositories`.
- **Empty State:** If a category filter has packages in only one ecosystem (e.g., `Scientific Computing` has PyPI only), the npm column explicitly displays *"0 tracked npm packages in category `{category_name}` (valid empty cohort)"* rather than hiding the column.
- **Loading State:** Twin ecosystem card skeletons and chart placeholders.
- **Error State:** Structured error banner with retry and fallback link to `/research`.
- **Source Attribution:** npm Registry/Downloads, PyPI PEP 691 Simple + JSON + `pypistats.org`, `deps.dev` (`CC-BY 4.0`), `OSV.dev` (`CC-BY 4.0`), GitHub REST.
- **Data Freshness Display:** Explicit comparison-caveat banner detailing `180d` vs `18mo` retention windows and monorepo attribution rules alongside `snapshot_date` and `status`.

---

### Page 4: Dependency Intelligence (`/dependencies` and `/dependencies/[ecosystem]/[package_slug]`)

- **User Goal:** Inspect bounded (`depth <= 2`) transitive dependency fan-out, declared vs. resolved graph gaps caused by `deps.dev :dependencies` lag, and alias-deduplicated OSV vulnerabilities (`Dimension A` active vs. `Dimension B` historical).
- **Data Dependencies:**
  - Endpoints: `GET /dependencies`, `GET /dependencies/{ecosystem}/{package_slug}`
  - Gold Tables: `fact_dependency_graph_snapshot`, `fact_resolved_dependency_edge`, `fact_dependency_declaration`, `bridge_package_advisory`, `dim_vulnerability`, `fact_dependency_risk_snapshot`.
- **KPIs:**
  1. **Direct vs. Transitive (Depth `<= 2`) Edge Counts** (`fact_dependency_graph_snapshot`).
  2. **Graph Resolution Coverage:** Count of `RESOLVED_EXACT` vs `DECLARED_ONLY_FALLBACK` vs `RESOLVED_PRIOR_VERSION` (tracking `deps.dev` ~3+ week lag).
  3. **Active Dimension A Advisory Clusters:** Deduplicated via `aliases` connected components (never raw unclustered counts).
  4. **Unknown Severity Clusters:** Count of active clusters where `severity_bucket == "UNKNOWN"` (explicitly separated; never scored as `0`).
  5. **Malicious Package (`MAL-*`) Alerts:** Count (`0` expected in clean universe, critical alert if `> 0`).
- **Visualizations:**
  1. **Interactive Depth-2 Dependency Graph Explorer:** Force/DAG visualization (`depth = 0` root, `depth = 1` direct, `depth = 2` transitive; hard-capped at `depth <= 2`), nodes color-coded by max `SeverityBucket` (`UNKNOWN` rendered in distinct purple/striped state, never green/`0`), bundled edges (`is_bundled`) dashed.
  2. **Declared (`:requirements`) vs. Resolved (`:dependencies`) Side-by-Side Table:** Always available even when `:dependencies` returns `404` for releases newer than ~3 weeks.
  3. **Alias-Clustered Advisory Ledger:** Shows canonical `cluster_id`, merged `aliases` (e.g., `GHSA-*` + `PYSEC-*` + `CVE-*`), `cvss_score`, `severity_bucket`, `fixed_version`, `MAL-*` badge, and collapsible **Dimension B Historical Context** counter.
- **Filters:** `ecosystem`, `graph_status`, `has_active_vulns`, `severity_bucket` (including `UNKNOWN`), `depth` (`1` or `2`).
- **Interactions:** Clicking a graph node highlights its path to root and filters the advisory ledger; toggling depth `1` vs `2` updates node/edge counts; clicking `fixed_version` highlights upgrade path.
- **Empty State:**
  - Zero active advisories (e.g., `zod@4.6.7`, `lodash@4.18.1`): *"0 active Dimension A vulnerabilities detected on `{package_name}@{evaluated_version}`"* plus Dimension B historical summary if historical clusters exist.
  - Zero dependencies (e.g., `ruff`, `zod`): *"0 declared or resolved runtime dependencies (standalone package)"*—only shown when `graph_resolution_status == "RESOLVED_EXACT"`. If `graph_resolution_status != "RESOLVED_EXACT"`, display explicit `:dependencies` lag notice and render declared `:requirements` instead.
- **Loading State:** Graph canvas skeleton + advisory table skeleton.
- **Error State:** Explicit error state with `request_id` and retry; if `:dependencies` graph is `UNAVAILABLE` upstream, degrades gracefully to `DECLARED_ONLY_FALLBACK` view with `PARTIAL` badge rather than failing the page.
- **Source Attribution:** `deps.dev` API v3 (`CC-BY 4.0`), `OSV.dev` API v1 (`CC-BY 4.0` for GHSA/PYSEC/NVD; `Apache 2.0` for OpenSSF `MAL-*`), npm/PyPI manifests.
- **Data Freshness Display:** Explicit `deps_dev_lag_days` indicator, evaluated version vs `latest_version` comparison banner when carried forward, and OSV sync timestamp.

---

### Page 5: Technology Benchmarking (`/benchmarks`)

- **User Goal:** Compare peer libraries fairly within well-defined technology cohorts (e.g., Frontend UI Frameworks, Backend Web Frameworks, DataFrame Engines, HTTP Clients, Testing Frameworks, Linters/Formatters) across standardized dimensions.
- **Data Dependencies:**
  - Endpoints: `GET /benchmarks`, `GET /packages`
  - Gold Tables: `dim_benchmark_group`, `fact_benchmark_ranking_snapshot`, `dim_package`, `fact_package_snapshot`, `fact_dependency_risk_snapshot`.
- **KPIs:**
  1. **Active Benchmark Groups:** Count of peer cohorts (`dim_benchmark_group`).
  2. **Cohort Leader (Health Score):** Highest `composite_health_score` in selected group.
  3. **Lowest Dependency Footprint:** Minimum `transitive_dep_count_d2` in selected group.
  4. **Cohort Risk Spread:** Min/median/max `composite_risk_score` within group.
- **Visualizations:**
  1. **Multi-Axis Radar / Parallel Coordinates Chart:** Compares up to 5 selected peer packages across 4 percentiles (`downloads_percentile_in_group`, `velocity_percentile_in_group`, `security_percentile_in_group`, `dependency_efficiency_percentile`).
  2. **Peer Leaderboard Table:** Ranked rows (`rank = 1..N`) with raw metrics, group percentiles, monorepo badge, and download window badge (`180d` vs `18mo` when group is cross-ecosystem).
  3. **Download vs. Dependency Fan-Out Bubble Chart:** Helps identify lightweight high-adoption tools vs heavy dependency trees.
- **Filters:** `group_id` selector (e.g., `frontend_ui`, `backend_frameworks`, `data_analysis`, `testing_frameworks`, `linters_formatters`, `orm_database`, `http_clients`), `ecosystem` sub-filter, package pin/compare checkboxes (2–5 packages).
- **Interactions:** Selecting/unselecting packages dynamically updates the Radar/Parallel chart; hovering shows exact Gold percentile & raw values; clicking a row opens `/repositories/{eco}/{slug}`.
- **Empty State:** If fewer than 2 packages remain after ecosystem sub-filtering, display *"Select at least 2 peer packages or clear the ecosystem filter to compare within `{group_name}`."*
- **Loading State:** Cohort selector + radar skeleton + 6-row leaderboard skeleton.
- **Error State:** Structured error envelope display + retry button.
- **Source Attribution:** `deps.dev` (`CC-BY 4.0`), `OSV.dev` (`CC-BY 4.0`), GitHub REST, npm, PyPI/`pypistats.org`.
- **Data Freshness Display:** Group-level `snapshot_date`, `comparability_caveat` callout for cross-ecosystem groups (e.g., FastAPI/Django/Flask vs Express/Fastify/@nestjs/core), and monorepo caveats.

---

### Page 6: Technology Selection Lab (`/selection-lab`)

- **User Goal:** Conduct deterministic, transparent Multi-Criteria Decision Analysis (MCDA) to rank candidate technologies under custom organizational priorities, hard constraints, and interactive sensitivity analysis—running 100% client-side in the browser over real Gold metrics with zero AI/LLM calls.
- **Data Dependencies:**
  - Endpoints: `GET /selection/lab` (Static mode & initial load) and optional `POST /api/v1/selection/evaluate` (FastAPI parity endpoint)
  - Gold Tables: `dim_selection_criteria`, `dim_selection_scenario`, `fact_selection_evaluation`, `fact_package_snapshot`, `fact_dependency_risk_snapshot`.
- **Deterministic Client-Side MCDA & Sensitivity Mathematics:**
  - **Inputs from Gold (`fact_selection_evaluation`):** For each candidate $i \in \{1..48\}$ and criterion $j \in \{1..5\}$ (`adoption_momentum`, `maintenance_health`, `security_posture`, `dependency_hygiene`, `license_clarity`), Gold provides pre-validated normalized criterion scores $s_{i,j} \in [0, 100]$.
  - **User-Controlled Weights:** Sliders $w_j^{raw} \in [0, 100]$ normalized strictly to sum to $1.0$:
    $$w_j = \frac{w_j^{raw}}{\sum_{k=1}^{5} w_k^{raw}} \quad \text{(guarded against all-zero division by resetting or showing validation message)}$$
  - **Weighted Composite MCDA Score:**
    $$S_i(\mathbf{w}) = \sum_{j=1}^{5} w_j \cdot s_{i,j} \in [0, 100]$$
  - **Hard Constraint Filtering (Pre-Ranking Gates):**
    - `exclude_deprecated_or_yanked`: excludes packages with `is_deprecated_or_yanked_latest == true`.
    - `exclude_malicious_advisory`: excludes packages with `has_malicious_advisory == true`.
    - `max_active_critical_vulns`: filters out candidates exceeding threshold.
    - `require_osi_license`: excludes packages lacking recognized SPDX/OSI license.
  - **Sensitivity Analysis Curve (1D Weight Sweep):**
    - User selects target criterion $t$ (e.g., `security_posture`). For $w_t' \in \{0.00, 0.05, 0.10, \dots, 0.60\}$, remaining weights scale proportionally:
      $$w_{j \neq t}' = w_j \cdot \frac{1 - w_t'}{1 - w_t} \quad (\text{or uniform } \frac{1 - w_t'}{4} \text{ if } w_t = 1)$$
    - Recomputes $S_i(\mathbf{w}')$ and ranks $R_i(w_t')$ across the top-5 eligible candidates in $< 2\text{ ms}$ in browser JS, highlighting **rank-reversal crossover points**.
- **KPIs:**
  1. **Eligible Candidates:** Count passing hard constraints out of `48`.
  2. **Top-Ranked Candidate & Score:** `#1` package name + `S_i` (`0–100`) + score margin over `#2`.
  3. **Rank Stability Index:** Whether `#1` holds across `[w_t - 0.15, w_t + 0.15]` sensitivity band.
  4. **Partial-Data Candidates Included:** Count with `data_completeness_flag == "PARTIAL"` (e.g., `deps.dev` lag or `UNKNOWN` OSV severity).
- **Visualizations:**
  1. **Interactive MCDA Weight Sliders & Scenario Presets Panel:** 5 sliders (`adoption_momentum`, `maintenance_health`, `security_posture`, `dependency_hygiene`, `license_clarity`) + Scenario Preset buttons (`BALANCED`, `SECURITY_FIRST`, `ADOPTION_FIRST`, `MAINTENANCE_FIRST`, `ENTERPRISE_COMPLIANCE`) + Hard Constraint toggles.
  2. **Ranked Decision Leaderboard (Stacked Contribution Bar + Table):** Shows each candidate's total score broken down into its 5 weighted contributions ($w_j \cdot s_{i,j}$), monorepo flag, and `UNKNOWN` severity warning if any.
  3. **Sensitivity Analysis Line Chart:** X = target criterion weight ($0\% \to 60\%$), Y = MCDA Score (or Rank `1..5`) for top 5 candidates, with vertical dashed line at current weight and annotated rank-reversal markers.
- **Filters:** `ecosystem` (`All` | `npm` | `pypi`), `category_ids` multi-select, Hard Constraint toggles, Sensitivity Target Criterion dropdown.
- **Interactions:** Dragging any weight slider updates leaderboard, stacked contributions, and sensitivity curves live at 60 FPS with zero API latency; "Export Scenario Config (JSON)" or "Download Excel Risk Simulator (.xlsx)" links to the CI-generated workbook matching the same MCDA model.
- **Empty State:** If hard constraints + category filters eliminate all candidates, display *"0 packages satisfy all active hard constraints"* with exact count eliminated per constraint and a **"Relax Constraints"** button.
- **Loading State:** Slider skeleton + ranked bars skeleton while `/selection/lab` fetches.
- **Error State:** If `/selection/lab` fails to load, lock sliders and display structured error + retry; never fall back to synthetic candidate scores.
- **Source Attribution:** `deps.dev` (`CC-BY 4.0`), `OSV.dev` (`CC-BY 4.0`), `OpenSSF MAL-*` (`Apache 2.0`), GitHub REST, npm, PyPI/`pypistats.org`.
- **Data Freshness Display:** Explicit notice that MCDA inputs reflect snapshot `{snapshot_date}`, plus warning badge on any candidate with `PARTIAL` data or `UNKNOWN` OSV severity so users do not mistake missing severity for safety.

---

### Page 7: Data & Research (`/research`)

- **User Goal:** Audit OpenSource Radar's data quality, historical boundaries (`T0` fence), source licensing, pipeline run telemetry, 48-package cohort normalization decisions, and download reproducible Gold Parquet / `radar.duckdb` / `.xlsx` artifacts.
- **Data Dependencies:**
  - Endpoints: `GET /research/quality`, `GET /manifest`
  - Gold Tables: `dim_data_source`, `dim_ingestion_run`, `fact_data_quality_result`, `dim_package`.
- **KPIs:**
  1. **Latest Valid Run ID & Snapshot Date** (`dim_ingestion_run`).
  2. **Overall Data Completeness %** (`fact_data_quality_result`).
  3. **DQ Gate Status:** `PASS` / `WARN` / `FAIL` counts across automated checks (schema, `deps.dev` lag, OSV dedup ratio, Excel LibreOffice formula validation).
  4. **GitHub Actions `GITHUB_TOKEN` Remaining Quota** recorded at end of latest run.
- **Visualizations:**
  1. **Source Inventory & SLA Matrix Table:** All 6+ upstream sources with license (`CC-BY 4.0`, `Apache 2.0`, etc.), retention window (`180d` vs `18mo`), status, and caveats (including GitHub REST live `200`/`304` verification status and rejected surfaces: GraphQL, `/stats/*`, `/stargazers`, PyPI `info.downloads=-1`).
  2. **Four-Layer Historical Methodology Diagram/Table:** Category 1–4 definitions and backfill vs forward-only (`T0`) rules.
  3. **Pipeline Run History & DQ Checks Table:** Recent `dim_ingestion_run` records + `fact_data_quality_result` assertions.
  4. **Cohort Audit Table:** Documents the 3 Phase 1 replacements (`npm:angular -> @angular/core`, `npm:nestjs -> @nestjs/core`, `pypi:pytorch -> torch`).
  5. **Open Artifacts Download Panel:** Direct links to latest `radar_executive_report.xlsx` (LibreOffice CI-verified), Gold ZSTD Parquet snapshot archive, `radar.duckdb` read-only bundle, and `latest_valid.json`.
- **Filters:** DQ Check Status (`All` | `PASS` | `WARN` | `FAIL`), Run Trigger Type (`ci_cron` | `manual`).
- **Interactions:** Expandable DQ check details, copyable `pipeline_run_id` / SHA-256 checksums, direct download links to GitHub Releases / R2 artifacts, and links to Phase 1/2 markdown docs in GitHub repo.
- **Empty State:** If `recent_runs` has only `1` run (`T0`), display *"Initial T0 baseline run recorded; historical run log will accumulate with daily/weekly CI schedules."*
- **Loading State:** Table & metric card skeletons.
- **Error State:** Fallback error card showing static build timestamp and direct link to repository `data/manifests/latest_valid.json` on GitHub.
- **Source Attribution:** Full formal attribution block for `deps.dev` (`CC-BY 4.0`), `OSV.dev` (`CC-BY 4.0` GHSA/PYSEC/NVD; `Apache 2.0` OpenSSF `MAL-*`), GitHub REST API, npm Registry/Downloads, PyPI Simple JSON, and `pypistats.org`.
- **Data Freshness Display:** Full run telemetry (`started_at_utc`, `finished_at_utc`, `code_git_sha`, `schema_version`, `stale_sources`, `data_completeness_pct`).
