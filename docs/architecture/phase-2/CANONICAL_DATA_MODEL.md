# OpenSource Radar — Canonical Data Model (Phase 2)

**Stream:** A2 — Canonical Data Model & Warehouse Contracts  
**Status:** Phase 2 Architecture Specification (Design Only — Zero Production Code)  
**Target Warehouse Engine:** DuckDB (`v2.0+`, `memory_limit='1GB'`, `threads=4`) over ZSTD Apache Parquet  
**Python / Schema Runtime Baseline:** Python `3.12` / `3.13` (pinned via `uv`), PyArrow, Pydantic v2  
**Validated Seed Scope:** 48 packages (`24 npm` + `24 PyPI`, including `@angular/core`, `@nestjs/core`, `torch`; excluding `angular`, `nestjs`, `pytorch`)  
**Non-Negotiables Enforced:** Zero AI/LLM logic, zero paid APIs, zero mandatory personal PATs, deterministic scoring/clustering, MacBook-independent public demo.

---

## 1. Purpose & Architectural Principles

This document defines the canonical dimensional, transactional, snapshot, and analytical data model for **OpenSource Radar**. Every entity, key, timestamp, normalization rule, and null-handling policy is grounded directly in Phase 1 empirical findings (`docs/research/phase-1/`):

1. **Strict Separation of Temporal Categories (No Analytical Leakage):** Source-provided historical events (Category 1) are never mixed with current-state attributes (Category 2), forward-only platform snapshots from `T0` (Category 3), or derived analytical metrics (Category 4).
2. **Missing Is Never Zero:** Unavailable dependency graphs (`deps.dev :dependencies` HTTP `404`), unrated vulnerabilities (`PYSEC-*` / `MAL-*` missing CVSS), disabled legacy counters (`PyPI info.downloads = -1`), and rate-limited repository fetches (`GitHub HTTP 403`) are stored as `NULL` alongside explicit status flags — never coerced to `0`.
3. **Ecosystem Semantic Fidelity:** `npm` (SemVer 2.0.0, scoped `@scope/name`, `dependencies`/`devDependencies`/`peerDependencies`/`optionalDependencies`, 18-month downloads) and `PyPI` (PEP 440, PEP 503 canonicalization, `requires_dist` with PEP 508 markers & extras, `yanked` artifacts, 180-day `pypistats.org` downloads) are modeled with explicit ecosystem-aware attributes rather than lossy cross-ecosystem coercion.
4. **Deterministic Surrogate Identity:** All primary and foreign keys are deterministic lowercase hexadecimal SHA-256 digests (`CHAR(64)`) over canonical entity-prefixed natural keys (except `ingestion_run_id`, which is a `UUID`), enabling idempotent re-runs and reproducible joins across Bronze, Silver, and Gold layers.
5. **Bounded Local Footprint:** Schema width, nesting, and partitioning are designed for 8 GB Apple M3 development (`memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`) and static-first public serving (Cloudflare Pages `< 25 MiB`/file, `< 20,000` files, plus GitHub Releases / Cloudflare R2 for Parquet/Excel archives).

---

## 2. Canonical Entity-to-Table Mapping (18 Core Tables Covering 17 Entities + 5 Gold Marts = 23 Tables)

All 17 required conceptual entities map cleanly into **18 core Silver/Gold tables** (17 conceptual entities plus `fact_package_snapshot` for daily platform registry state), feeding **5 Gold analytical marts** (**23 unique canonical tables** total: `10` dimensions, `1` bridge, `12` facts):

| # | Conceptual Entity | Canonical Table Name | Layer | Table Class | Grain (1 Row Per) |
|---|---|---|---|---|---|
| 1 | Ecosystem | `dim_ecosystem` | Silver / Gold | Dimension | Canonical registry ecosystem (`npm`, `pypi`) |
| 2 | Package | `dim_package` | Silver / Gold | Dimension (SCD Type 1 + metadata audit) | Canonical package `(ecosystem_key, canonical_name)` |
| 3 | Technology category | `dim_technology_category` | Silver / Gold | Dimension | Curated technology domain (e.g., `Frontend UI`, `Backend Web Framework`) |
| 4 | Benchmark group | `dim_benchmark_group` | Silver / Gold | Dimension | Peer comparison cohort (e.g., `backend_web_cross_eco`, `python_ml_core`) |
| 5 | Repository | `dim_repository` | Silver / Gold | Dimension | Canonical Git forge repository `(forge, canonical_owner_repo)` |
| 6 | Repository snapshot | `fact_repository_snapshot` | Silver / Gold | Snapshot Fact (Cat 3) | `(repo_key, snapshot_date)` |
| 7 | Package snapshot *(platform state)* | `fact_package_snapshot` | Silver / Gold | Snapshot Fact (Cat 3) | `(package_key, snapshot_date)` |
| 8 | Package release | `fact_package_release` | Silver / Gold | Event Fact (Cat 1 + Cat 2 state) | `(package_key, version_canonical)` |
| 9 | Dependency declaration | `fact_dependency_declaration` | Silver | Fact (Declared Manifest) | `(release_key, scope_type, target_name_canonical, extra_name)` |
| 10 | Resolved dependency edge | `fact_resolved_dependency_edge` | Silver | Fact (Resolved Graph) | `(graph_snapshot_key, parent_node_key, child_node_key, edge_ordinal)` |
| 11 | Dependency graph snapshot | `fact_dependency_graph_snapshot` | Silver / Gold | Snapshot Fact (Cat 3) | `(package_key, target_version_canonical, snapshot_date)` |
| 12 | Vulnerability advisory | `dim_vulnerability` | Silver / Gold | Dimension | Upstream advisory identifier `advisory_id` (`GHSA-*`, `PYSEC-*`, `CVE-*`, `MAL-*`) |
| 13 | Package-advisory association | `bridge_package_advisory` | Silver / Gold | Bridge Fact | `(package_key, evaluated_version_canonical, advisory_id, snapshot_date)` |
| 14 | Data source | `dim_data_source` | Silver / Gold | Dimension | Upstream API / dataset endpoint family (`npm_registry`, `pypi_json`, etc.) |
| 15 | Ingestion run | `dim_ingestion_run` | Silver / Gold | Dimension (Audit) | Pipeline execution `ingestion_run_id` (`UUID`) |
| 16 | Data quality result | `fact_data_quality_result` | Silver / Gold | Audit Fact | `(ingestion_run_id, target_table, check_id, partition_key)` |
| 17 | Selection criteria | `dim_selection_criteria` | Gold | Dimension (Config) | Weighted rule `(scenario_key, criterion_code, criteria_version)` |
| 18 | Selection scenario | `dim_selection_scenario` | Gold | Dimension (Config) | Decision profile `(scenario_code, scenario_version)` |
| — | **Gold Mart 1:** Daily adoption | `fact_adoption_metrics_daily` | Gold | Time-Series Fact (Cat 1 + 4) | `(package_key, metric_date)` |
| — | **Gold Mart 2:** Ecosystem health | `fact_ecosystem_health_snapshot` | Gold | Analytical Mart (Cat 3 + 4) | `(ecosystem_key, technology_category_key, snapshot_date, metric_version)` |
| — | **Gold Mart 3:** Dependency risk | `fact_dependency_risk_snapshot` | Gold | Analytical Mart (Cat 3 + 4) | `(package_key, snapshot_date, scoring_model_version)` |
| — | **Gold Mart 4:** Benchmark ranking | `fact_benchmark_ranking_snapshot` | Gold | Analytical Mart (Cat 3 + 4) | `(benchmark_group_key, package_key, snapshot_date, scoring_model_version)` |
| — | **Gold Mart 5:** Selection evaluation | `fact_selection_evaluation` | Gold | Analytical Mart (Cat 4) | `(scenario_key, package_key, snapshot_date, scoring_model_version)` |

> **Note on `fact_package_snapshot`:** Entity #7 above captures daily/scheduled Category 3 registry & popularity state per package (`latest_version`, `deprecated`, `yanked` summary, `downloads_30d`, `license_spdx`, carried-forward `ETag` lineage) alongside `fact_repository_snapshot`, ensuring all 17 conceptual entities plus `fact_package_snapshot` and the 5 Gold analytical marts are cleanly unified.

---

## 3. Canonical Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    dim_ecosystem ||--o{ dim_package : "contains"
    dim_technology_category ||--o{ dim_package : "classifies"
    dim_benchmark_group ||--o{ dim_package : "primary_cohort"
    dim_repository ||--o{ dim_package : "hosts_source"

    dim_package ||--o{ fact_package_release : "publishes"
    dim_package ||--o{ fact_package_snapshot : "observed_in"
    dim_repository ||--o{ fact_repository_snapshot : "measured_in"

    fact_package_release ||--o{ fact_dependency_declaration : "declares"
    fact_package_release ||--o{ fact_dependency_graph_snapshot : "resolved_at"
    fact_dependency_graph_snapshot ||--o{ fact_resolved_dependency_edge : "contains_edges"

    dim_package ||--o{ bridge_package_advisory : "evaluated_for"
    dim_vulnerability ||--o{ bridge_package_advisory : "affects"

    dim_ingestion_run ||--o{ fact_data_quality_result : "validates"
    dim_data_source ||--o{ fact_data_quality_result : "monitors"
    dim_ingestion_run ||--o{ fact_package_snapshot : "emits"
    dim_ingestion_run ||--o{ fact_repository_snapshot : "emits"

    dim_package ||--o{ fact_adoption_metrics_daily : "records_downloads"
    dim_ecosystem ||--o{ fact_ecosystem_health_snapshot : "aggregates"
    dim_technology_category ||--o{ fact_ecosystem_health_snapshot : "slices"
    dim_package ||--o{ fact_dependency_risk_snapshot : "scored_in"
    dim_benchmark_group ||--o{ fact_benchmark_ranking_snapshot : "ranks"
    dim_package ||--o{ fact_benchmark_ranking_snapshot : "ranked_in"

    dim_selection_scenario ||--|{ dim_selection_criteria : "parameterized_by"
    dim_selection_scenario ||--o{ fact_selection_evaluation : "drives"
    dim_package ||--o{ fact_selection_evaluation : "evaluated_in"
    dim_benchmark_group ||--o{ fact_selection_evaluation : "scoped_to"
```

---

## 4. Surrogate Keys, Foreign Keys & Natural-Key Strategy

### 4.1 Deterministic SHA-256 Surrogate Key Formula

All surrogate primary keys (except `ingestion_run_id`) are **64-character lowercase hex SHA-256 digests (`CHAR(64)`)** computed deterministically in UTF-8 using entity-typed pipe-delimited canonical strings (`v1` namespace prefix prevents cross-table digest collisions):

```text
surrogate_key = LOWER(HEX(SHA256(UTF8_BYTES(entity_tag || ':v1|' || canonical_part_1 || '|' || canonical_part_2 ...))))
```

Null components in composite natural keys MUST be encoded as the literal sentinel `<NULL>` (never empty string `""`, preventing `a||b` collisions between `(a, "", b)` and `(a, NULL, b)`). Pipe characters inside rare raw strings are percent-encoded (`%7C`) prior to concatenation.

### 4.2 Key Registry Across All Canonical Tables

| Table | Primary Key (`PK`) | Natural Key (`UK`) | Deterministic SHA-256 Preimage Formula | Foreign Keys (`FK`) |
|---|---|---|---|---|
| `dim_ecosystem` | `ecosystem_key` (`CHAR(64)`) | `ecosystem_code` | `eco:v1\|{ecosystem_code}` | — |
| `dim_technology_category` | `technology_category_key` (`CHAR(64)`) | `category_slug` | `cat:v1\|{category_slug}` | — |
| `dim_benchmark_group` | `benchmark_group_key` (`CHAR(64)`) | `group_slug` | `bgrp:v1\|{group_slug}` | — |
| `dim_data_source` | `data_source_key` (`CHAR(64)`) | `source_code` | `src:v1\|{source_code}` | — |
| `dim_ingestion_run` | `ingestion_run_id` (`UUID`) | `ingestion_run_id` | UUIDv4 generated at orchestrator start | — |
| `dim_repository` | `repo_key` (`CHAR(64)`) | `(forge, canonical_owner_repo_lower)` | `repo:v1\|{forge}\|{LOWER(canonical_owner_repo)}` | `ingestion_run_id` |
| `dim_package` | `package_key` (`CHAR(64)`) | `(ecosystem_code, canonical_name)` | `pkg:v1\|{ecosystem_code}\|{canonical_name}` | `ecosystem_key`, `technology_category_key`, `benchmark_group_key`, `repo_key` (nullable), `ingestion_run_id` |
| `dim_vulnerability` | `vulnerability_key` (`CHAR(64)`) | `advisory_id` | `vuln:v1\|{advisory_id}` | `ingestion_run_id` |
| `dim_selection_scenario` | `scenario_key` (`CHAR(64)`) | `(scenario_code, scenario_version)` | `scen:v1\|{scenario_code}\|{scenario_version}` | — |
| `dim_selection_criteria` | `criteria_key` (`CHAR(64)`) | `(scenario_code, scenario_version, criterion_code)` | `crit:v1\|{scenario_code}\|{scenario_version}\|{criterion_code}` | `scenario_key` |
| `fact_package_release` | `release_key` (`CHAR(64)`) | `(package_key, version_canonical)` | `rel:v1\|{package_key}\|{version_canonical}` | `package_key`, `ecosystem_key`, `ingestion_run_id` |
| `fact_dependency_declaration` | `declaration_key` (`CHAR(64)`) | `(release_key, scope_type, target_name_canonical, COALESCE(extra_name, '<NULL>'))` | `decl:v1\|{release_key}\|{scope_type}\|{target_name_canonical}\|{extra_or_null}` | `release_key`, `package_key`, `target_package_key` (nullable), `ingestion_run_id` |
| `fact_dependency_graph_snapshot` | `graph_snapshot_key` (`CHAR(64)`) | `(package_key, target_version_canonical, snapshot_date)` | `gsnap:v1\|{package_key}\|{target_version_canonical}\|{YYYY-MM-DD}` | `package_key`, `release_key` (nullable), `ecosystem_key`, `ingestion_run_id` |
| `fact_resolved_dependency_edge` | `edge_key` (`CHAR(64)`) | `(graph_snapshot_key, parent_node_key, child_node_key, edge_ordinal)` | `edge:v1\|{graph_snapshot_key}\|{parent_node_key}\|{child_node_key}\|{edge_ordinal}` | `graph_snapshot_key`, `root_package_key`, `child_package_key` (nullable), `ingestion_run_id` |
| `bridge_package_advisory` | `package_advisory_key` (`CHAR(64)`) | `(package_key, evaluated_version_canonical, advisory_id, snapshot_date)` | `padv:v1\|{package_key}\|{evaluated_version_canonical}\|{advisory_id}\|{YYYY-MM-DD}` | `package_key`, `vulnerability_key`, `release_key` (nullable), `ingestion_run_id` |
| `fact_repository_snapshot` | `repo_snapshot_key` (`CHAR(64)`) | `(repo_key, snapshot_date)` | `rsnap:v1\|{repo_key}\|{YYYY-MM-DD}` | `repo_key`, `ingestion_run_id` |
| `fact_package_snapshot` | `package_snapshot_key` (`CHAR(64)`) | `(package_key, snapshot_date)` | `psnap:v1\|{package_key}\|{YYYY-MM-DD}` | `package_key`, `ecosystem_key`, `repo_key` (nullable), `ingestion_run_id` |
| `fact_data_quality_result` | `dq_result_key` (`CHAR(64)`) | `(ingestion_run_id, target_table, check_id, partition_key)` | `dq:v1\|{ingestion_run_id}\|{target_table}\|{check_id}\|{partition_key}` | `ingestion_run_id`, `data_source_key` (nullable) |
| `fact_adoption_metrics_daily` | `adoption_daily_key` (`CHAR(64)`) | `(package_key, metric_date)` | `adopt:v1\|{package_key}\|{YYYY-MM-DD}` | `package_key`, `ecosystem_key`, `ingestion_run_id` |
| `fact_ecosystem_health_snapshot` | `eco_health_key` (`CHAR(64)`) | `(ecosystem_key, COALESCE(technology_category_key,'<NULL>'), snapshot_date, metric_version)` | `ecoh:v1\|{ecosystem_key}\|{cat_or_null}\|{YYYY-MM-DD}\|{metric_version}` | `ecosystem_key`, `technology_category_key` (nullable), `ingestion_run_id` |
| `fact_dependency_risk_snapshot` | `dep_risk_key` (`CHAR(64)`) | `(package_key, snapshot_date, scoring_model_version)` | `drisk:v1\|{package_key}\|{YYYY-MM-DD}\|{scoring_model_version}` | `package_key`, `ecosystem_key`, `graph_snapshot_key` (nullable), `ingestion_run_id` |
| `fact_benchmark_ranking_snapshot` | `benchmark_rank_key` (`CHAR(64)`) | `(benchmark_group_key, package_key, snapshot_date, scoring_model_version)` | `brank:v1\|{benchmark_group_key}\|{package_key}\|{YYYY-MM-DD}\|{scoring_model_version}` | `benchmark_group_key`, `package_key`, `ecosystem_key`, `ingestion_run_id` |
| `fact_selection_evaluation` | `evaluation_key` (`CHAR(64)`) | `(scenario_key, package_key, snapshot_date, scoring_model_version)` | `eval:v1\|{scenario_key}\|{package_key}\|{YYYY-MM-DD}\|{scoring_model_version}` | `scenario_key`, `package_key`, `benchmark_group_key` (nullable), `ingestion_run_id` |

> **Provenance Key Alignment:** In Phase 1 (`conceptual_warehouse_design.md`), the provenance column was referred to as `pipeline_run_id`. In Phase 2, **`pipeline_run_id` and `ingestion_run_id` are identical in type (`UUID`) and semantics**: every Bronze/Silver/Gold table uses `pipeline_run_id` (`UUID`, FK -> `dim_ingestion_run.ingestion_run_id`) in its standard 6-column provenance envelope (`source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `pipeline_run_id`).

---

## 5. Package Identity Normalization (`npm` vs `PyPI`)

Package names cannot be normalized with a single global `.lower()` function. Ecosystem-specific rules are mandatory:

### 5.1 npm Identity Rules
- **Format Classes:**
  - *Unscoped:* `^[a-z0-9][a-z0-9._-]*$` (legacy packages may contain uppercase; preserve exact registry `name`). Example: `react`, `next`, `prisma`.
  - *Scoped:* `^@[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*$`. Example: `@angular/core`, `@nestjs/core`.
- **Canonicalization:** `canonical_name = raw_name.strip()` (case-sensitive, exact match against `registry.npmjs.org/{pkg}` `name` field). Store `is_scoped = canonical_name.startswith('@')` and split `npm_scope` (`'@angular'`) vs `npm_unscoped_name` (`'core'`).
- **URL Transport Encoding Rules:**
  - `registry.npmjs.org`: accepts `@angular/core` directly or `%2f`-encoded.
  - `api.deps.dev/v3`: **MUST** fully percent-encode scoped names (`@angular/core` -> `%40angular%2Fcore`; `@nestjs/core` -> `%40nestjs%2Fcore`). Unencoded slashes return `HTTP 404 page not found`.
  - `api.npmjs.org/downloads`: **MUST NOT** batch scoped packages in comma-separated bulk URLs (verified `HTTP 400` in Phase 1); fetch scoped packages individually.
- **Package URL (`purl`):** `pkg:npm/{canonical_name}` (with `@` encoded as `%40` in strict PURL form).

### 5.2 PyPI Identity Rules
- **PEP 503 Canonicalization:** All PyPI package identifiers MUST compute:
  ```python
  canonical_name = re.sub(r"[-_.]+", "-", raw_name).lower()
  ```
  Examples verified in Phase 1: `SQLAlchemy` -> `sqlalchemy`, `Django` -> `django`, `Flask` -> `flask`, `Scikit_Learn` -> `scikit-learn`.
- **Display vs. Canonical Separation:** Store `display_name` (from PyPI `info.name`, e.g., `SQLAlchemy`) for UI rendering, while `canonical_name` (`sqlalchemy`) is used exclusively in `package_key` computation, joins, URL requests, and partition keys.
- **OSV Ecosystem String:** `dim_ecosystem.osv_ecosystem_name` is `"PyPI"` (strictly case-sensitive; lowercase `"pypi"` returns OSV `HTTP 400 invalid ecosystem`), whereas internal `ecosystem_code` is lowercase `"pypi"`.

### 5.3 Validated 48-Package Cohort & Placeholder Exclusion Rule
The canonical `dim_package` seed cohort (`cohort_status = 'ACTIVE'`) contains **48 validated packages** (`24 npm` + `24 PyPI`) from `validated_package_universe.csv`:
- **Replacements enforced:**
  - `npm:angular` (`EXCLUDED_DEPRECATED`, EOL `1.8.3`) -> replaced by `npm:@angular/core`
  - `npm:nestjs` (`EXCLUDED_PLACEHOLDER`, 2015 `0.0.1`) -> replaced by `npm:@nestjs/core`
  - `pypi:pytorch` (`EXCLUDED_PLACEHOLDER`, `1.0.2`, triggers `PYSEC-2026-1856`) -> replaced by `pypi:torch`
- Excluded placeholders may optionally be retained only in a non-active `cohort_status` (`EXCLUDED_DEPRECATED` / `EXCLUDED_PLACEHOLDER`) audit reference if explicitly flagged, and MUST NEVER enter Gold rankings, benchmarks, or selection evaluations.

---

## 6. Repository Mapping Confidence & Monorepo Semantics

Every validated package in Phase 1 resolved to a unique live-reachable (`HEAD 200`) GitHub `owner/repo` slug (`repository_mapping.csv`), while `dim_repository` and `dim_package` must handle all real-world edge cases encountered.

### 6.1 Mapping Confidence Enumeration (`repo_mapping_confidence`)

| Enum Value | Exact Definition & Normalization Rule | Phase 1 Empirical Examples | `repo_key` State |
|---|---|---|---|
| `EXACT` | Clean standard GitHub URL (`https://github.com/owner/repo`, `git+https://github.com/owner/repo.git`, `git://github.com/owner/repo.git`) matching root repo with no subpath or shorthand. | `vuejs/core`, `expressjs/express`, `numpy/numpy`, `pytorch/pytorch` | Valid `CHAR(64)` |
| `SHORTHAND_NORMALIZED` | Bare npm `owner/repo` string (`^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$`) or `github:owner/repo` prefix expanded to `https://github.com/{owner}/{repo}`. | `next` (`"vercel/next.js"` -> `vercel/next.js`) | Valid `CHAR(64)` |
| `SUBPATH_STRIPPED` | GitHub URL containing non-root paths (`/tags`, `/tree/...`, `/blob/...`, `#readme`) extracted from `repository.url`, `homepage`, or PyPI `project_urls` (`Download`, `Source`, `Code`). | `tensorflow` (`Download: https://github.com/tensorflow/tensorflow/tags` -> `tensorflow/tensorflow`) | Valid `CHAR(64)` |
| `REDIRECT_FOLLOWED` | Canonical `owner/repo` resolved by following an HTTP `301`/`302`/`307` redirect from an outdated registry/historical slug to the live target repo. | `facebook/react` -> `301` -> `react/react`; `prisma/prisma` -> `301` -> `prisma/orm` (vs `prisma/prisma-cli` in `package.json`) | Valid `CHAR(64)` (of target) |
| `MONOREPO` | Package lives inside a subdirectory of a multi-package repository (`repository.directory` on npm or explicit monorepo subpath); `repo_key` maps to the root repo while `monorepo_directory` preserves the subpath. | `10/24` npm packages: `react` (`packages/react`), `@angular/core` (`packages/core`), `svelte` (`packages/svelte`), `nuxt` (`packages/nuxt`), `@nestjs/core` (`packages/core`), `vite` (`packages/vite`), `prisma` (`packages/prisma`), `jest` (`packages/jest`), `vitest` (`packages/vitest`), `tailwindcss` (`packages/tailwindcss`) | Valid `CHAR(64)` |
| `MISSING` | No valid repository URL found in registry metadata, `project_urls`, or `deps.dev` `relatedProjects[]`. | Excluded placeholders `npm:nestjs`, `pypi:pytorch` (`0/48` in validated cohort) | `NULL` |

### 6.2 Monorepo Attribution Rules (`is_monorepo` & `monorepo_directory`)
- **Fields on `dim_package`:** `is_monorepo` (`BOOLEAN`), `monorepo_directory` (`VARCHAR`, nullable — e.g., `'packages/core'`), `repo_mapping_confidence` (`VARCHAR`), `raw_repository_url` (`VARCHAR`).
- **Multiple Packages Sharing One `dim_repository`:** `dim_package -> dim_repository` is `N:1`. Example: `@nestjs/core` and future `@nestjs/common` share one `dim_repository` row (`nestjs/nest`), preventing duplicate GitHub API requests.
- **Analytical Disclosure Rule:** Because GitHub REST metrics (`stargazers_count`, `forks_count`, `open_issues_count`, `commits_7d`, `contributors`) are **repository-level**, Gold marts (`fact_benchmark_ranking_snapshot`, `fact_selection_evaluation`) and UI/Excel exports MUST propagate `is_monorepo` and `monorepo_directory` so users see an explicit *"Monorepo-level GitHub metric (`packages/core`)"* badge rather than misattributing entire-repo stars to one sub-package.

### 6.3 GitHub API Verification Caveat (Phase 1 Preserve)
- **Live 200/304 Caveat:** During Phase 1 (`2026-12-04`), unauthenticated `api.github.com` core quota was `0/60` (`HTTP 403`), so live `HTTP 200`/`304` repository JSON payloads were **`Not verified`** empirically in Phase 1 (only `GET /rate_limit` `200`, repo `403`, and `HEAD 200` on `https://github.com/{owner}/{repo}` were verified).
- **Operational Contract:** Scheduled collection runs in GitHub Actions using ephemeral `GITHUB_TOKEN` (`1,000 req/hr` per repo, rate-limit-exempt `304 Not Modified` with `Authorization` header), **never** GraphQL (`limit=0` unauth), `/stats/*` (`202`/`422` >=10k commits), or `/stargazers` (`40k` cap).

---

## 7. Timestamp Semantics (4-Category Temporal Model)

Every timestamp column in the warehouse carries a strict category classification and UTC storage (`TIMESTAMPTZ` in UTC or `DATE` in UTC):

| Category | Semantic Definition | Canonical Columns & Tables | Backfill Rule |
|---|---|---|---|
| **Category 1: Source-Provided Historical Events** | Immutable event timestamps emitted by upstream registries/advisories, independent of when OpenSource Radar polled them. | `fact_package_release.published_at_utc` (`npm.time[ver]`, PyPI PEP 691 `upload-time`, `depsdev.publishedAt`); `dim_vulnerability.published_at_utc`, `modified_at_utc`, `withdrawn_at_utc`; `fact_adoption_metrics_daily.metric_date`; `fact_repository_snapshot.last_pushed_at_utc` / commit dates. | **Backfillable** up to source retention (`full` for releases & OSV; `18 months` for npm downloads; `180 days` for `pypistats.org`). |
| **Category 2: Current-State Metadata** | Mutable upstream state representing "right now" at `fetched_at_utc`, with no native historical changelog. | `stargazers_count`, `forks_count`, `open_issues_count`, `archived`, `is_deprecated`, `is_yanked`, `is_default_version`, `scorecard_overall_score`, `dist_tag_latest`. | **Never backdated before `T0`**. Captured only inside Category 3 snapshots. |
| **Category 3: Platform-Collected Snapshots (`T0+`)** | Longitudinal time series constructed by OpenSource Radar across scheduled pipeline runs starting at `T0`. | `snapshot_date` (`DATE`, UTC) + `fetched_at_utc` (`TIMESTAMPTZ`) + `is_carried_forward` (`BOOLEAN`) + `carried_forward_from_run_id` (`UUID`) on `fact_package_snapshot`, `fact_repository_snapshot`, `fact_dependency_graph_snapshot`, `bridge_package_advisory`. | **Strictly forward-only from `T0`**. When `If-None-Match` yields `304 Not Modified`, emit today's `snapshot_date` row carrying forward prior state with `is_carried_forward = TRUE`. |
| **Category 4: Derived Historical Metrics** | Deterministic analytical measures computed from Categories 1 & 3, versioned by `metric_version` / `scoring_model_version`. | `releases_90d`, `days_since_last_release`, `downloads_30d_growth_pct`, `stars_delta_30d`, `composite_risk_score`, `selection_total_score`. | Derived deterministically from immutable Cat 1 + Cat 3 records; re-computable on `scoring_model_version` upgrades without altering historical Cat 3 observations. |

---

## 8. Version Normalization & Ordering Semantics

**Binding Rule:** Never force PyPI PEP 440 versions into SemVer 2.0.0. Maintain two explicit version schemes (`SEMVER_2_0_0` and `PEP_440`) plus a fallback `LEGACY_UNPARSED` flag.

### 8.1 Canonical Version Schema (on `fact_package_release` & `fact_dependency_graph_snapshot`)
- `version_raw` (`VARCHAR`): Exact string from upstream (`"8.0.0-rc.40"`, `"2.5.5"`, `"0.10.win32-py2.6"`).
- `version_scheme` (`VARCHAR`): `'SEMVER_2_0_0'` (npm) | `'PEP_440'` (PyPI) | `'LEGACY_UNPARSED'` (rare historical PyPI artifacts pre-PEP 440).
- `version_canonical` (`VARCHAR`):
  - For npm: normalized SemVer 2.0.0 string (`major.minor.patch[-prerelease][+build]`).
  - For PyPI: `str(packaging.version.Version(version_raw))` (PEP 440 normalized, e.g., `v1.0` -> `1.0`, `1.0-alpha1` -> `1.0a1`). If `InvalidVersion` is raised (e.g., `0.10.win32-py2.6`), store `version_raw` verbatim with `version_scheme = 'LEGACY_UNPARSED'`.
- Structured sorting fields (enabling pure-SQL sorting in DuckDB without custom UDFs):
  - `version_epoch` (`INTEGER`, default `0`; PEP 440 epochs `N!`)
  - `version_major` (`INTEGER`, nullable if unparsed)
  - `version_minor` (`INTEGER`, nullable if unparsed)
  - `version_patch` (`INTEGER`, nullable if unparsed)
  - `is_prerelease` (`BOOLEAN`: SemVer `-...` suffix or PEP 440 `.is_prerelease`)
  - `is_postrelease` (`BOOLEAN`: `FALSE` for npm; PEP 440 `.is_postrelease` for PyPI)
  - `is_devrelease` (`BOOLEAN`: `FALSE` for npm; PEP 440 `.is_devrelease` for PyPI)
  - `version_sort_key` (`VARCHAR`: zero-padded lexicographically sortable canonical tuple string, e.g. `0000!00008.00000.00000~rc.00040` vs `0000!00008.00000.00000~z_final` so SQL `ORDER BY version_sort_key DESC` handles pre-releases < final < post-releases cleanly across DuckDB and Excel).
- **Latest Tag vs. Latest Stable Flag:**
  - `is_registry_latest_tag` (`BOOLEAN`): Matches npm `dist-tags.latest` or PyPI `info.version`. Note Phase 1 observed `prisma` tagging `8.0.0-rc.40` as `dist-tags.latest` (`RC_TAGGED_AS_LATEST`).
  - `is_latest_stable` (`BOOLEAN`): Highest non-prerelease, non-dev, non-yanked, non-deprecated version by `version_sort_key`.

---

## 9. Null & Unknown-Value Handling Policy (`Missing != Zero`)

Every downstream metric, Gold mart, and Excel export MUST distinguish **confirmed zero** from **missing/unavailable/unrated**:

| Domain | Real-World Failure / Gap (Phase 1 Verified) | Forbidden Representation | Canonical Representation |
|---|---|---|---|
| **OSV CVSS Severity** | `39.2%` of `PyPI/django`, `31.3%` of `PyPI/requests`, and `MAL-2026-2307` (`npm/axios`) lack `severity[]` (and sometimes `database_specific.severity`). | `cvss_score = 0.0` or `"LOW"` | `cvss_base_score = NULL`, `cvss_version = NULL`, `severity_status = 'UNKNOWN'` (or `'DATABASE_SPECIFIC_ONLY'` when qualitative label exists, `'CVSS_V3'`/`'CVSS_V4'` when vector parsed). `MAL-*` sets `is_malicious_package = TRUE` independent of CVSS. |
| **deps.dev `:dependencies` Lag** | Releases published after `2026-11-10` returned `HTTP 404 dependencies not found` (~3+ week lag). | `direct_dep_count = 0` | `graph_status = 'UNAVAILABLE_404'`, `resolved_direct_count = NULL`, `resolved_transitive_count = NULL`, `is_fallback_to_requirements = TRUE`. Only `nodes.length == 1` (`zod@4.6.7`, `react@19.3.1`) records `graph_status = 'RESOLVED_EMPTY_LEAF'` with `resolved_direct_count = 0`. |
| **PyPI `info.downloads`** | Hardcoded `-1` on `25/25` PyPI packages in `/pypi/{pkg}/json`. | Storing `-1` or `0` in download facts | **Rejected** at Silver contract boundary. PyPI downloads come strictly from `pypistats.org`; if `pypistats.org` fails, emit `downloads_count = NULL` with `downloads_status = 'SOURCE_UNAVAILABLE'`. |
| **PyPI `requires_dist = null`** | `numpy` and `ruff` return `info.requires_dist = null` (native/Rust self-contained wheels). | Treating failed fetch identically to 0 deps | When HTTP `200` confirms `requires_dist IS NULL` and `version` is valid, record `declaration_status = 'NONE_DECLARED_OR_NULL'` (`declared_runtime_dep_count = 0`). When fetch failed (`4xx`/`5xx`), record `NULL`. |
| **OpenSSF Scorecard** | Missing on `github.com/fastapi/fastapi`; 102 days stale on `colinhacks/zod`. | `scorecard_score = 0.0` | `scorecard_overall_score = NULL`, `scorecard_date = NULL`, `scorecard_status = 'UNAVAILABLE' | 'STALE' | 'FRESH'` (`> 90` days = `'STALE'`). |
| **GitHub Rate-Limit / Missing Repo** | Unauthenticated `403` exhaustion (`0/60`) or `MISSING` repo mapping. | `stars_count = 0` | Keep `NULL` (or carry forward prior valid snapshot with `is_carried_forward = TRUE` and `fetch_status = 'CARRIED_FORWARD_RATE_LIMIT'`), never `0`. |

---

## 10. Mandatory Provenance & Lineage Envelope

Every **Bronze** table, **Silver** snapshot/event/bridge table, and **Gold** lineage-tracked mart MUST include the following 7 provenance columns (matching Phase 1 R5 + adding `schema_version`):

| Column | DuckDB Type | PyArrow Type | Nullable | Description |
|---|---|---|---|---|
| `source_url` | `VARCHAR` | `pa.string()` | `NO` | Exact canonical URL queried (zero tokens/secrets; percent-encoded where required). |
| `fetched_at_utc` | `TIMESTAMPTZ` | `pa.timestamp('us', tz='UTC')` | `NO` | Exact UTC completion timestamp of the HTTP/extraction operation. |
| `http_status` | `SMALLINT` | `pa.int16()` | `NO` | Observed HTTP status (`200`, `304`, `403`, `404`, `429`), or `-1` for synthetic carried-forward/derived-only rows (`carried_forward_from_run_id` non-null). |
| `etag` | `VARCHAR` | `pa.string()` | `YES` | HTTP `ETag` response header for conditional `If-None-Match` polling. |
| `payload_sha256` | `CHAR(64)` | `pa.string()` | `NO` | SHA-256 hex digest of raw HTTP response bytes (or prior snapshot's digest on `304`, or deterministic input hash on Gold aggregations). |
| `pipeline_run_id` | `UUID` | `pa.string()` (UUID canonical) | `NO` | Foreign key to `dim_ingestion_run.ingestion_run_id`. |
| `schema_version` | `VARCHAR` | `pa.string()` | `NO` | Semantic contract version of the table schema (e.g., `'1.0.0'`). |

---

## 11. Cross-Ecosystem Semantic Differences (`npm` vs `PyPI`)

Downstream analysts, Gold mart builders, and UI/Excel consumers MUST respect these verified semantic asymmetries:

| Dimension | `npm` (`registry.npmjs.org` / `api.npmjs.org`) | `PyPI` (`pypi.org` / `pypistats.org`) | Canonical Warehouse Handling |
|---|---|---|---|
| **Package Naming** | Case-sensitive; scoped (`@scope/name`) vs unscoped. | Case-insensitive; PEP 503 `[-_.]+ -> -` lowercase (`SQLAlchemy` -> `sqlalchemy`). | `canonical_name` enforces PEP 503 on PyPI and exact case on npm; `display_name` preserved for UI. |
| **Version Scheme** | SemVer 2.0.0 (`19.3.1`, `8.0.0-rc.40`). | PEP 440 (`2.15.0`, `5.0a1`, `1!2.0`, `.post1`, `.dev0`). | `version_scheme` tags `'SEMVER_2_0_0'` vs `'PEP_440'`; never coerce PEP 440 into SemVer. |
| **Deprecation / Yanked** | Version-level `deprecated` string (e.g., `angular@1.8.3`); `dist-tags.latest` can point to RC (`prisma@8.0.0-rc.40`). | File/version-level `yanked` boolean + `yanked_reason`; `15/24` validated PyPI packages have yanked history (`polars`: `67/435`). | Model both `is_deprecated` + `deprecation_reason` AND `is_yanked` + `yanked_reason`; exclude yanked & RC from `is_latest_stable`. |
| **License Quality** | `24/24` clean SPDX in `package.license` (`MIT`, `Apache-2.0`). | 4-pattern split: `15/24` PEP 639 `license_expression`, `4/24` full text in `info.license`, `4/24` free-form strings, `1/24` classifier-only (`seaborn`). | Deterministic 3-tier extraction cascade (`license_expression` -> short `info.license` SPDX map -> `classifiers`) + `license_source` audit field + non-legal-advice flag. |
| **Declared Dependencies** | Split maps: `dependencies`, `devDependencies`, `peerDependencies`, `optionalDependencies`, `bundledDependencies`. | Single `requires_dist[]` list with PEP 508 environment markers (`python_version`, `sys_platform`, `extra == "..."`). | `fact_dependency_declaration` normalizes `scope_type` (`RUNTIME`, `DEV`, `PEER`, `OPTIONAL`, `EXTRA_GATED`) + preserves `environment_marker` and `extra_name`. |
| **Resolved Graph (`deps.dev`)** | Includes `dependencies` + `optionalDependencies` (including cross-OS packages like `@img/sharp-darwin-arm64`), excludes `dev`/`peer`; bundled nodes use `bundled=true` & `>` paths. | Evaluates PEP 508 markers for generic 64-bit Linux, excludes all `extra == "..."` optional deps (`transformers`: `9` resolved vs `250` declared). | Explicit `resolution_context` (`NPM_LINUX64_NO_PEER` vs `PYPI_LINUX64_NO_EXTRAS`), `is_bundled` flag, and `UNAVAILABLE_404` fallback flag. |
| **Download Popularity** | `api.npmjs.org` (~18-month history, 1–3 day lag; scoped bulk `400`; includes CI/mirror noise). | `info.downloads = -1` (REJECTED); `pypistats.org` (~180-day history only; third-party wrapper over Linehaul). | `fact_adoption_metrics_daily` tags `retention_window_days` (`548` vs `180`); Gold rankings compute **within-ecosystem percentiles** (`downloads_eco_percentile`) rather than comparing raw npm vs PyPI download counts directly. |
| **Vulnerability Duplication** | Primarily `GHSA-*` + `MAL-*`; `SEMVER` ranges (`96%` lack explicit `versions[]`). | **2.00x duplication** (`GHSA-*` + `PYSEC-*` per CVE); `31–39%` lack severity on `PYSEC-*`; `ECOSYSTEM` ranges + `99.4–100%` `versions[]`. | Undirected alias connected-component clustering (`alias_cluster_id`); deterministic severity cascade (`CVSS_V4` -> `CVSS_V3` -> `database_specific.severity` -> `UNKNOWN`); `MAL-*` explicit critical flag. |
| **Attestations & Project Status** | `slsaProvenances[]` + `attestations[]` (`slsa.dev/provenance/v1`). | `attestations[]` (`docs.pypi.org/attestations/publish/v1`) + PEP 792 `projectStatus` (`active`, etc.). | Unified `has_build_attestation`, `attestation_type`, and nullable `pypi_project_status`. |
| **Repository URL Structure** | `repository.url` + `repository.directory` (`10/24` monorepos); bare `owner/repo` shorthand (`next`). | Unstructured `info.project_urls` dict (`Source`, `Repository`, `Download`, `Code`, `Homepage`). | Multi-key priority parser + subpath stripper + HTTP 301 redirect follower + `repo_mapping_confidence`. |

---

## 12. Canonical Entity & Analytical Mart Definitions (Summary Attributes)

> Exact column-by-column DuckDB/Arrow types, nullability, constraints, and validation rules for every Bronze, Silver, and Gold table are specified in [`DATA_CONTRACTS.md`](./DATA_CONTRACTS.md).

### 12.1 Core Dimensions (Silver / Gold)
- **`dim_ecosystem`**: `ecosystem_key`, `ecosystem_code` (`npm`|`pypi`), `display_name`, `osv_ecosystem_name` (`npm`|`PyPI`), `deps_dev_system` (`NPM`|`PYPI`), `version_scheme` (`SEMVER_2_0_0`|`PEP_440`), `downloads_source_name`, `downloads_retention_days` (`548`|`180`).
- **`dim_technology_category`**: `technology_category_key`, `category_slug`, `category_name` (e.g., `Frontend UI`, `Backend Web Framework`, `Machine Learning`, `Data Analysis`, `Testing Framework`), `category_domain` (`web_js`, `data_ml_py`, `cross_cutting`), `description`.
- **`dim_benchmark_group`**: `benchmark_group_key`, `group_slug`, `group_name`, `ecosystem_scope` (`NPM_ONLY`|`PYPI_ONLY`|`CROSS_ECOSYSTEM`), `category_filter`, `cohort_size_target`, `description`.
- **`dim_repository`**: `repo_key`, `forge` (`github`), `canonical_owner_repo` (live-verified `owner/repo`), `owner_login`, `repo_name`, `canonical_html_url`, `redirected_from_owner_repo` (nullable), `default_branch`, `created_at_utc` (Cat 1), `primary_language`, `license_spdx`, `is_fork`, `is_archived`, `is_disabled`, provenance columns.
- **`dim_package`**: `package_key`, `ecosystem_key`, `technology_category_key`, `benchmark_group_key`, `repo_key` (nullable), `canonical_name`, `display_name`, `is_scoped`, `npm_scope`, `purl`, `cohort_status` (`ACTIVE`|`EXCLUDED_DEPRECATED`|`EXCLUDED_PLACEHOLDER`), `replaced_by_package_key` (nullable), `repo_mapping_confidence`, `raw_repository_url`, `is_monorepo`, `monorepo_directory`, `homepage_url`, `first_published_at_utc` (Cat 1), `license_spdx`, `license_source`, provenance columns.
- **`dim_vulnerability`**: `vulnerability_key`, `advisory_id`, `source_prefix` (`GHSA`|`PYSEC`|`CVE`|`MAL`|`OTHER`), `alias_cluster_id` (deterministic SHA-256 of sorted connected-component members), `aliases_json`, `related_json`, `summary`, `published_at_utc` (Cat 1), `modified_at_utc` (Cat 1), `withdrawn_at_utc` (Cat 1, nullable), `is_withdrawn`, `is_malicious_package`, `cvss_base_score` (nullable), `cvss_version` (`CVSS_V4`|`CVSS_V3`|`NULL`), `cvss_vector`, `database_specific_severity`, `resolved_severity_band` (`CRITICAL`|`HIGH`|`MEDIUM`|`LOW`|`UNKNOWN`), `severity_status`, `source_license` (`CC-BY-4.0`|`Apache-2.0`|`OTHER`), provenance columns.
- **`dim_data_source`**: `data_source_key`, `source_code`, `source_name`, `base_url`, `auth_mode` (`NONE`|`GITHUB_ACTIONS_TOKEN`), `rate_limit_policy`, `license_name`, `attribution_text`, `freshness_sla_hours`, `status` (`ACCEPTED_RESTRICTED`|`REJECTED`).
- **`dim_ingestion_run`**: `ingestion_run_id` (`UUID`), `started_at_utc`, `finished_at_utc`, `run_status` (`RUNNING`|`SUCCEEDED`|`PARTIAL_WITH_WARNINGS`|`FAILED_ABORTED`), `trigger_type` (`ci_schedule`|`manual`|`backfill`), `execution_env` (`github_actions`|`local_m3`), `code_git_sha`, `schema_version`, `cohort_size`, `packages_processed`, `warnings_count`, `critical_failures_count`, `github_rate_remaining_end`.
- **`dim_selection_scenario`**: `scenario_key`, `scenario_code`, `scenario_version`, `scenario_name`, `target_persona`, `description`, `criteria_set_sha256`, `is_active`.
- **`dim_selection_criteria`**: `criteria_key`, `scenario_key`, `criterion_code`, `criterion_name`, `metric_domain` (`ADOPTION`|`MAINTENANCE`|`SECURITY`|`DEPENDENCY_RISK`|`COMMUNITY`), `source_column`, `direction` (`HIGHER_IS_BETTER`|`LOWER_IS_BETTER`|`BOOLEAN_TRUE_BEST`), `weight` (`DECIMAL(6,4)` — sum per active scenario = `1.0000`), `is_hard_gate`, `hard_gate_expression`, `missing_value_policy` (`NEUTRAL_MEDIAN`|`PENALTY_WORST`|`EXCLUDE_FROM_DENOMINATOR`).

### 12.2 Event, Graph, Bridge & Snapshot Facts (Silver / Gold)
- **`fact_package_release`**: Release history per `(package_key, version_canonical)` with Cat 1 `published_at_utc`, Cat 2 `is_deprecated`, `deprecation_reason`, `is_yanked`, `yanked_reason`, `is_registry_latest_tag`, `is_latest_stable`, version ordering fields (`version_scheme`, `version_epoch`, `version_major`, `version_minor`, `version_patch`, `is_prerelease`, `version_sort_key`), integrity (`integrity_sha512` / `artifact_sha256`), `artifact_count`, `has_build_attestation`, `attestation_type`, `days_since_prev_release`, provenance.
- **`fact_dependency_declaration`**: Unresolved manifest constraints (`release_key`, `scope_type`, `target_name_raw`, `target_name_canonical`, `target_package_key` nullable, `version_requirement`, `environment_marker`, `extra_name`, `source_origin` [`REGISTRY_MANIFEST`|`DEPS_DEV_REQUIREMENTS`]), provenance.
- **`fact_dependency_graph_snapshot`**: Snapshot header per `(package_key, target_version_canonical, snapshot_date)` capturing `graph_status` (`RESOLVED_WITH_EDGES`|`RESOLVED_EMPTY_LEAF`|`UNAVAILABLE_404`|`ERROR`), `resolution_context`, `is_fallback_to_requirements`, `fallback_prior_version` (nullable), `total_nodes`, `direct_dep_count`, `indirect_dep_count`, `bundled_node_count`, `total_edges`, `max_depth_observed`, `depth_cap_applied` (`2`), provenance.
- **`fact_resolved_dependency_edge`**: Directed graph edges (`graph_snapshot_key`, `parent_node_key`, `child_node_key`, `edge_ordinal`, `relation_type` [`DIRECT`|`INDIRECT`], `depth` [`1`|`2`], `is_bundled`, `bundled_containment_path`, `child_ecosystem_code`, `child_name_canonical`, `child_version_canonical`, `requirement_expr`, `child_advisory_count`, `child_max_cvss`, provenance).
- **`bridge_package_advisory`**: Version-evaluated + package-profile advisory bridge (`package_key`, `evaluated_version_canonical`, `advisory_id`, `snapshot_date`, `evaluation_scope` [`LATEST_VERSION`|`STABLE_VERSION`|`HISTORICAL_PACKAGE`], `alias_cluster_id`, `cluster_effective_severity_band`, `cluster_effective_cvss_score`, `is_active_unwithdrawn`, `is_malicious_release`, `fixed_version_available`, `min_safe_upgrade_version`, provenance).
- **`fact_package_snapshot`**: Daily Cat 3 package observation (`package_key`, `snapshot_date`, `latest_tag_version`, `latest_stable_version`, `total_versions_count`, `yanked_versions_count`, `is_latest_deprecated`, `downloads_last_1d`, `downloads_last_7d`, `downloads_last_30d`, `downloads_status`, `pypi_project_status`, `is_carried_forward`, `carried_forward_from_run_id`, provenance).
- **`fact_repository_snapshot`**: Daily/weekly Cat 3 GitHub + OpenSSF Scorecard observation (`repo_key`, `snapshot_date`, `stars_count`, `forks_count`, `open_issues_count`, `subscribers_count`, `last_pushed_at_utc`, `commits_7d`, `commits_30d`, `top_1_contributor_share`, `top_3_contributor_share`, `contributors_sampled_count`, `languages_json`, `openssf_scorecard_overall`, `openssf_scorecard_date`, `scorecard_status`, `repo_fetch_status`, `is_carried_forward`, `carried_forward_from_run_id`, provenance).
- **`fact_data_quality_result`**: Contract validation audit log (`ingestion_run_id`, `target_layer`, `target_table`, `partition_key`, `check_id`, `check_name`, `severity` [`CRITICAL`|`WARN`|`INFO`], `status` [`PASS`|`FAIL`|`QUARANTINED`], `records_evaluated`, `records_failed`, `failure_sample_json`, `evaluated_at_utc`).

### 12.3 Analytical Gold Marts
- **`fact_adoption_metrics_daily`**: Cat 1 + Cat 4 daily download curves (`package_key`, `metric_date`, `downloads_daily`, `downloads_7d_rolling`, `downloads_30d_rolling`, `downloads_30d_delta_pct`, `downloads_eco_rank`, `downloads_eco_percentile`, `retention_window_days`, `downloads_source_name`, `metric_version`).
- **`fact_ecosystem_health_snapshot`**: Category-level and ecosystem-level health aggregates (`ecosystem_key`, `technology_category_key`, `snapshot_date`, `package_count`, `median_downloads_30d`, `median_stars`, `active_vuln_packages_count`, `pct_with_build_attestation`, `pct_resolved_graph_available`, `median_release_cadence_90d`, `metric_version`).
- **`fact_dependency_risk_snapshot`**: Deterministic, explainable package risk & exposure breakdown (`package_key`, `snapshot_date`, `scoring_model_version`, `active_vuln_clusters_latest`, `critical_vuln_clusters`, `high_vuln_clusters`, `unscored_vuln_clusters`, `has_malicious_release`, `exposure_tier` [`CRITICAL_EXPOSURE`|`HIGH_EXPOSURE`|`MODERATE_LOW_EXPOSURE`|`UNSCORED_EXPOSURE`|`NO_KNOWN_ADVISORIES`], `transitive_vuln_clusters_d2`, `direct_dep_count`, `transitive_dep_count_d2`, `graph_status`, `days_since_last_release`, `releases_90d`, `top_1_contributor_share`, `scorecard_overall_score`, `security_risk_subscore`, `dependency_blast_subscore`, `maintenance_risk_subscore`, `popularity_health_subscore`, `composite_risk_score`, `risk_tier`, `is_monorepo`, `monorepo_disclosure_note`).
- **`fact_benchmark_ranking_snapshot`**: Peer cohort rankings (`benchmark_group_key`, `package_key`, `snapshot_date`, `scoring_model_version`, `rank_overall`, `rank_within_ecosystem`, `adoption_eco_percentile`, `composite_health_score`, `composite_risk_score`, `risk_tier`, `exposure_tier`, `is_monorepo`, `monorepo_directory`, `cohort_size`).
- **`fact_selection_evaluation`**: Deterministic multi-criteria decision matrix (`scenario_key`, `package_key`, `benchmark_group_key`, `snapshot_date`, `scoring_model_version`, `criteria_set_sha256`, `hard_gate_passed`, `disqualification_reasons_json`, `weighted_adoption_score`, `weighted_maintenance_score`, `weighted_security_score`, `weighted_dependency_score`, `weighted_community_score`, `total_selection_score`, `selection_rank`, `criterion_breakdown_json`).
