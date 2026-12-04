# OpenSource Radar — Phase 2: SQL Analytics & Exploratory Data Analysis (EDA) Specification

**Architecture Stream:** A5 — SQL, EDA & Excel Architecture Specialist  
**Date (UTC):** `2026-12-04`  
**Status:** Phase 2 Architecture & Technical Contract (Specification Only)  
**Target Engine:** DuckDB `v2.0.x` (local CLI/Python `duckdb 2.0.1` over Hive-partitioned ZSTD Silver/Gold Parquet)  
**Python Runtime:** Pinned `3.12` / `3.13` via `uv` (`pyproject.toml` + `.python-version`)  
**Hardware Envelope:** Apple M3 (`arm64`, 8 GB unified memory, 8 cores) & GitHub Actions Ubuntu Runners (`x86_64`)

---

## 1. Architectural Guardrails & Non-Negotiable Constraints

Every SQL query and statistical EDA procedure in this specification enforces the verified Phase 1 engineering boundaries:

1. **Zero AI / LLM & Zero Paid APIs:** All analytics, anomaly detection, ranking, and scoring are 100% deterministic SQL and classical statistics. No LLM calls, no paid APIs, no mandatory personal PATs/API keys.
2. **8 GB Apple M3 Memory Budget (`DuckDB v2.0.x`):**
   - DuckDB defaults to `6.3 GiB` RAM and `8` threads on 8 GB macOS hosts, risking OOM/swap thrashing alongside an IDE and Next.js/FastAPI. Every analytical session **must** initialize:
     ```sql
     PRAGMA memory_limit='1GB';
     PRAGMA threads=4;
     PRAGMA preserve_insertion_order=false;
     PRAGMA temp_directory='/tmp/osr_duckdb_spill';
     ```
   - On 512 MB cloud tiers (if a thin backend is ever enabled), lower `memory_limit='256MB'`. Spark, Kafka, and Kubernetes are explicitly rejected.
3. **Validated 48-Package Universe + 3 Exclusion Controls:**
   - **24 npm (`INCLUDED` / `REPLACEMENT_INCLUDED`):** `react`, `vue`, `@angular/core`, `svelte`, `next`, `nuxt`, `express`, `fastify`, `@nestjs/core`, `vite`, `webpack`, `typescript`, `eslint`, `prettier`, `lodash`, `zod`, `axios`, `prisma`, `mongoose`, `playwright`, `jest`, `vitest`, `tailwindcss`, `redux`.
   - **24 PyPI (`INCLUDED` / `REPLACEMENT_INCLUDED`):** `numpy`, `pandas`, `scipy`, `scikit-learn`, `torch`, `tensorflow`, `fastapi`, `django`, `flask`, `pydantic`, `requests`, `httpx`, `sqlalchemy`, `polars`, `matplotlib`, `seaborn`, `jupyterlab`, `pytest`, `ruff`, `black`, `streamlit`, `transformers`, `xgboost`, `celery`.
   - **3 Excluded Controls (`dim_package.is_active_cohort = FALSE`):** `npm:angular` (`EXCLUDED_DEPRECATED`, replaced by `@angular/core`), `npm:nestjs` (`EXCLUDED_PLACEHOLDER`, replaced by `@nestjs/core`), `pypi:pytorch` (`EXCLUDED_PLACEHOLDER`, replaced by `torch`). Analytical queries filter `WHERE is_active_cohort = TRUE` unless explicitly auditing exclusions.
4. **Source & Temporal Boundaries (No Pre-`T0` Fabrication):**
   - **GitHub REST API:** Live `200`/`304` repository payloads remain *unverified* in Phase 1 due to `0/60` unauthenticated IP quota exhaustion (`HTTP 403`). Scheduled collection uses GitHub Actions `GITHUB_TOKEN` (`1,000 req/hr`, zero personal PATs). GraphQL, `/stats/*`, and `/stargazers` are **rejected**.
   - **Monorepo Attribution (`10/24` npm packages):** `react`, `@angular/core`, `svelte`, `nuxt`, `@nestjs/core`, `vite`, `prisma`, `jest`, `vitest`, `tailwindcss` map to monorepo repositories (`packages/*`). Repo-level metrics carry `monorepo_shared_flag = TRUE` and must never be misread as sub-package-only commit/star counts.
   - **Downloads Asymmetry:** PyPI `info.downloads = -1` is **rejected**. `pypistats.org` provides a **180-day** rolling window, whereas `api.npmjs.org` provides an **18-month (~540-day)** window. Raw npm vs. PyPI download counts are **never** summed or directly compared without within-ecosystem percentile normalization.
   - **`deps.dev` `:dependencies` Lag (~3+ weeks):** `:dependencies` returned `404` for all tested releases published after `2026-11-10` (e.g., `fastapi@0.162.5`–`0.165.1`). `404` is **never** treated as `0` dependencies; queries track `resolution_status` explicitly and fall back to prior resolved versions or `:requirements`.
   - **OSV.dev Alias Clustering & Missing Severity:** PyPI exhibits `2.00x` advisory duplication (`GHSA-*` + `PYSEC-*`, e.g., `django` `324 -> 162`, `requests` `16 -> 8`) and `31.3%–39.2%` missing severity on raw `PYSEC-*` records. Queries **must** deduplicate via `alias_cluster_id` and keep unrecoverable missing severity as `'UNKNOWN'` (never `0` risk).
   - **Forward-Only `T0` Discipline:** Stars, forks, open issues, yanked/deprecated transition dates, and composite scores have no pre-`T0` history. Multi-day deltas require `>= 7` or `>= 30` forward snapshots.

---

## 2. Canonical DuckDB Warehouse Contract (23 Tables)

All SQL queries in Section 3 bind strictly to the **23 canonical Silver and Gold tables** exposed as stateless DuckDB views over Hive-partitioned ZSTD Parquet (`read_parquet(..., hive_partitioning=true, union_by_name=true)`):

| Layer | Canonical Table | Grain (1 Row Per) | Key Columns Used in Analytics |
|---|---|---|---|
| Dim | `dim_ecosystem` | `ecosystem_key` | `ecosystem_code` (`npm` \| `pypi`), `osv_ecosystem_name` (`npm` \| `PyPI`), `download_history_window_days` (`548` \| `180`), `download_source_name` |
| Dim | `dim_package` | `package_key` | `ecosystem_code`, `package_name`, `canonical_name`, `category_key`, `benchmark_group_key`, `repo_key`, `cohort_status`, `replaced_by_package_name`, `is_active_cohort`, `monorepo_directory`, `license_normalized`, `license_source`, `first_published_at_utc` |
| Dim | `dim_technology_category` | `category_key` | `category_name`, `domain_group` |
| Dim | `dim_benchmark_group` | `benchmark_group_key` | `benchmark_group_name`, `comparison_scope` (`INTRA_ECOSYSTEM` \| `CROSS_ECOSYSTEM`), `primary_category_key` |
| Dim | `dim_repository` | `repo_key` | `github_owner_repo`, `canonical_repo_url`, `primary_language`, `license_spdx`, `is_fork`, `is_archived`, `mapping_quality`, `is_monorepo` |
| Dim | `dim_vulnerability` | `vuln_key` (`vuln_id`) | `vuln_id`, `alias_cluster_id`, `canonical_cve_id`, `aliases_json`, `source_database`, `cvss_v3_score` (nullable), `severity_bucket` (`CRITICAL`..`LOW` \| `UNKNOWN`), `is_malicious_package`, `published_at_utc`, `modified_at_utc`, `withdrawn_at_utc` |
| Dim | `dim_data_source` | `data_source_key` | `source_code`, `attribution_license`, `auth_mode`, `retention_window_days` |
| Dim | `dim_ingestion_run` | `run_id` | `snapshot_date`, `started_at_utc`, `finished_at_utc`, `trigger_type`, `status`, `code_git_sha`, `schema_version`, `github_rate_limit_remaining`, `records_fetched` |
| Dim | `dim_selection_criteria` | `criteria_key` | `criterion_code`, `criterion_name`, `direction`, `default_weight` |
| Dim | `dim_selection_scenario` | `scenario_key` | `scenario_code`, `scenario_name`, `w_security`, `w_maintenance`, `w_adoption`, `w_dependency`, `w_license` |
| Silver | `fact_package_release` | `(package_key, version)` | `ecosystem_code`, `version`, `published_at_utc`, `days_since_prev_release`, `is_prerelease`, `is_rc_tagged_latest`, `is_yanked`, `yanked_reason`, `is_deprecated`, `artifact_count`, `run_id` |
| Silver | `fact_dependency_declaration` | `(package_key, version, declared_dep_name, scope, snapshot_date)` | `version_constraint`, `dependency_scope` (`runtime` \| `optional` \| `peer` \| `dev` \| `extra`), `environment_marker`, `source_endpoint`, `snapshot_date`, `run_id` |
| Silver | `fact_resolved_dependency_edge` | `(root_package_key, root_version, parent_package_name, child_package_name, snapshot_date)` | `parent_version`, `child_version`, `child_ecosystem_code`, `depth` (`1` \| `2`), `relation_type` (`DIRECT` \| `INDIRECT`), `is_bundled`, `is_optional`, `snapshot_date`, `run_id` |
| Silver | `fact_dependency_graph_snapshot` | `(package_key, target_version, snapshot_date)` | `resolution_status` (`RESOLVED_EXACT` \| `RESOLVED_PRIOR_VERSION` \| `DECLARED_ONLY_FALLBACK` \| `UNAVAILABLE`), `deps_dev_http_status`, `direct_dep_count`, `transitive_dep_count_d2`, `unique_nodes_count`, `unique_edges_count`, `was_truncated_at_2500`, `prior_resolved_version`, `days_since_version_published` |
| Silver | `bridge_package_advisory` | `(package_key, affected_version, vuln_key, snapshot_date)` | `is_latest_version`, `vuln_id`, `alias_cluster_id`, `ecosystem_code`, `version_match_method`, `fixed_version`, `has_fix_available`, `is_active_unwithdrawn`, `advisory_published_at_utc`, `snapshot_date` |
| Silver | `fact_data_quality_result` | `dq_result_key` | `run_id`, `snapshot_date`, `package_key`, `data_source_key`, `check_name`, `check_category`, `severity`, `status` (`PASS` \| `WARN` \| `FAIL`), `observed_value`, `expected_threshold`, `detail_note` |
| Gold | `fact_repository_snapshot` | `(repo_key, snapshot_date)` | `http_status`, `is_carried_forward`, `stars_count`, `forks_count`, `open_issues_count`, `watchers_count`, `pushed_at_utc`, `days_since_last_push`, `commits_last_7d`, `releases_last_90d`, `top_contributor_commit_share`, `top3_contributors_commit_share`, `active_contributors_sampled_10`, `openssf_scorecard_overall`, `scorecard_age_days`, `is_archived`, `monorepo_shared_flag` |
| Gold | `fact_package_snapshot` | `(package_key, snapshot_date)` | `repo_key`, `ecosystem_code`, `latest_version`, `is_latest_prerelease`, `total_release_count`, `yanked_release_count`, `yanked_release_ratio`, `releases_last_90d`, `days_since_last_release`, `runtime_deps_count`, `peer_deps_count`, `latest_vuln_cluster_count`, `historical_vuln_cluster_count`, `unknown_severity_cluster_count`, `is_deprecated_latest`, `freshness_state` (`FRESH` \| `STALE` \| `MISSING`), `carried_forward_count` |
| Gold | `fact_adoption_metrics_daily` | `(package_key, metric_date)` | `ecosystem_code`, `downloads_daily`, `downloads_7d_rolling`, `downloads_30d_rolling`, `downloads_180d_rolling`, `download_source`, `source_window_max_days`, `is_imputed_or_lag_gap`, `snapshot_date` |
| Gold | `fact_ecosystem_health_snapshot` | `(package_key, snapshot_date)` | `ecosystem_code`, `maintenance_score`, `community_momentum_score`, `release_cadence_score`, `bus_factor_score`, `openssf_scorecard_score`, `ecosystem_health_score`, `ecosystem_percentile_rank`, `health_tier`, `data_completeness_pct` |
| Gold | `fact_dependency_risk_snapshot` | `(package_key, snapshot_date)` | `ecosystem_code`, `active_vuln_clusters_latest`, `critical_high_clusters_latest`, `unknown_severity_clusters_latest`, `has_malicious_advisory`, `max_cvss_latest`, `min_safe_upgrade_version`, `direct_dep_count`, `transitive_dep_count_d2`, `transitive_vuln_exposure_count`, `dependency_lag_fallback_flag`, `security_risk_subscore`, `maintenance_risk_subscore`, `dependency_blast_subscore`, `adoption_risk_subscore`, `composite_risk_score`, `risk_tier`, `scoring_model_version` |
| Gold | `fact_benchmark_ranking_snapshot` | `(benchmark_group_key, package_key, snapshot_date)` | `ecosystem_code`, `adoption_percentile_in_eco`, `stars_percentile_in_eco`, `health_score`, `composite_risk_score`, `benchmark_composite_score`, `rank_in_group`, `rank_in_ecosystem`, `quartile` |
| Gold | `fact_selection_evaluation` | `(scenario_key, benchmark_group_key, package_key, snapshot_date)` | `norm_security_score`, `norm_maintenance_score`, `norm_adoption_score`, `norm_dependency_score`, `norm_license_score`, `weighted_total_score`, `scenario_rank`, `is_top_recommendation`, `disqualification_flags` |

---

## 3. SQL Analytics Catalogue (44 Grounded DuckDB Queries)

### Section A: CTEs & Multi-Source Joins — Baseline Portfolio & Cohort Integrity (`Q01`–`Q05`)

#### `Q01` — Active 48-Package Portfolio Master Snapshot
- **Business Question:** What is the current-state portfolio summary across all 48 validated packages, including repository mapping, monorepo caveats, 30-day adoption, health score, and composite risk?
- **Tables Required:** `dim_package`, `dim_ecosystem`, `dim_technology_category`, `dim_repository`, `fact_package_snapshot`, `fact_repository_snapshot`, `fact_adoption_metrics_daily`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`
- **Key SQL Constructs:** Multi-CTE pipeline (`latest_snap`, `latest_adoption`), `INNER JOIN` / `LEFT JOIN`, `QUALIFY ROW_NUMBER() OVER (...) = 1`.
- **Output Columns:** `ecosystem_code`, `package_name`, `category_name`, `latest_version`, `github_owner_repo`, `monorepo_shared_flag`, `downloads_30d_rolling`, `stars_count`, `ecosystem_health_score`, `composite_risk_score`, `risk_tier`, `freshness_state`
- **Expected Interpretation:** Returns exactly 48 rows (24 npm, 24 PyPI). Excludes `npm:angular`, `npm:nestjs`, `pypi:pytorch`. Explicitly flags `10/24` npm monorepo packages so repo-level stars are not misattributed.
- **Required Data Availability:** `T0` (Day 1 baseline snapshot).

```sql
WITH latest_pkg AS (
    SELECT * FROM fact_package_snapshot
    QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY snapshot_date DESC) = 1
),
latest_repo AS (
    SELECT * FROM fact_repository_snapshot
    QUALIFY ROW_NUMBER() OVER (PARTITION BY repo_key ORDER BY snapshot_date DESC) = 1
),
latest_adopt AS (
    SELECT package_key, downloads_30d_rolling
    FROM fact_adoption_metrics_daily
    QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY metric_date DESC) = 1
),
latest_health AS (
    SELECT package_key, ecosystem_health_score
    FROM fact_ecosystem_health_snapshot
    QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY snapshot_date DESC) = 1
),
latest_risk AS (
    SELECT package_key, composite_risk_score, risk_tier
    FROM fact_dependency_risk_snapshot
    QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY snapshot_date DESC) = 1
)
SELECT
    e.ecosystem_code,
    p.package_name,
    c.category_name,
    lp.latest_version,
    r.github_owner_repo,
    COALESCE(lr.monorepo_shared_flag, r.is_monorepo) AS monorepo_shared_flag,
    la.downloads_30d_rolling,
    lr.stars_count,
    lh.ecosystem_health_score,
    rk.composite_risk_score,
    rk.risk_tier,
    lp.freshness_state
FROM dim_package p
JOIN dim_ecosystem e ON p.ecosystem_key = e.ecosystem_key
JOIN dim_technology_category c ON p.category_key = c.category_key
LEFT JOIN dim_repository r ON p.repo_key = r.repo_key
JOIN latest_pkg lp ON p.package_key = lp.package_key
LEFT JOIN latest_repo lr ON p.repo_key = lr.repo_key
LEFT JOIN latest_adopt la ON p.package_key = la.package_key
LEFT JOIN latest_health lh ON p.package_key = lh.package_key
LEFT JOIN latest_risk rk ON p.package_key = rk.package_key
WHERE p.is_active_cohort = TRUE
ORDER BY e.ecosystem_code, rk.composite_risk_score DESC;
```

#### `Q02` — Excluded Placeholder vs. Validated Replacement Audit
- **Business Question:** How much risk and adoption distortion did excluding `npm:angular`, `npm:nestjs`, and `pypi:pytorch` prevent relative to `@angular/core`, `@nestjs/core`, and `torch`?
- **Tables Required:** `dim_package`, `fact_package_snapshot`, `fact_adoption_metrics_daily`
- **Key SQL Constructs:** Self-join via `replaced_by_package_name`, CTEs, ratio calculation with `NULLIF`.
- **Output Columns:** `ecosystem_code`, `excluded_pkg`, `cohort_status`, `excluded_downloads_30d`, `excluded_vulns`, `replacement_pkg`, `replacement_downloads_30d`, `replacement_vulns`, `adoption_ratio`
- **Expected Interpretation:** Highlights `angular@1.8.3` (`10` vulns, deprecated, `2.74M` dl) vs `@angular/core@22.3.2` (`0` vulns, `36.74M` dl), `nestjs@0.0.1` (`76K` vs `107.0M`), and `pytorch@1.0.2` (`PYSEC-2026-1856` placeholder vs `torch@2.15.0` `55.3M`).
- **Required Data Availability:** `T0`.

```sql
WITH snap AS (
    SELECT package_key, latest_version, latest_vuln_cluster_count, is_deprecated_latest
    FROM fact_package_snapshot
    QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY snapshot_date DESC) = 1
),
adopt AS (
    SELECT package_key, downloads_30d_rolling
    FROM fact_adoption_metrics_daily
    QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY metric_date DESC) = 1
)
SELECT
    ex.ecosystem_code,
    ex.package_name AS excluded_pkg,
    ex.cohort_status,
    ex_a.downloads_30d_rolling AS excluded_downloads_30d,
    ex_s.latest_vuln_cluster_count AS excluded_vulns,
    rep.package_name AS replacement_pkg,
    rep_a.downloads_30d_rolling AS replacement_downloads_30d,
    rep_s.latest_vuln_cluster_count AS replacement_vulns,
    ROUND(rep_a.downloads_30d_rolling * 1.0 / NULLIF(ex_a.downloads_30d_rolling, 0), 2) AS adoption_ratio
FROM dim_package ex
JOIN dim_package rep
  ON ex.ecosystem_code = rep.ecosystem_code
 AND ex.replaced_by_package_name = rep.package_name
LEFT JOIN snap ex_s ON ex.package_key = ex_s.package_key
LEFT JOIN adopt ex_a ON ex.package_key = ex_a.package_key
LEFT JOIN snap rep_s ON rep.package_key = rep_s.package_key
LEFT JOIN adopt rep_a ON rep.package_key = rep_a.package_key
WHERE ex.is_active_cohort = FALSE;
```

#### `Q03` — Monorepo Shared-Repository Attribution Audit
- **Business Question:** Which active packages share a GitHub repository in a monorepo (`packages/*`), and what portion of ecosystem categories carry shared GitHub signals?
- **Tables Required:** `dim_package`, `dim_repository`, `dim_technology_category`, `fact_repository_snapshot`
- **Key SQL Constructs:** CTE, `COUNT(*) OVER (PARTITION BY ...)`, `CASE` classification.
- **Output Columns:** `ecosystem_code`, `package_name`, `category_name`, `github_owner_repo`, `monorepo_directory`, `mapping_quality`, `stars_count`, `is_monorepo`
- **Expected Interpretation:** Identifies all `10/24` npm monorepo packages (`react`, `@angular/core`, `svelte`, `nuxt`, `@nestjs/core`, `vite`, `prisma`, `jest`, `vitest`, `tailwindcss`) plus `tensorflow` (`SUBPATH_STRIPPED`).
- **Required Data Availability:** `T0`.

```sql
WITH latest_repo AS (
    SELECT repo_key, stars_count, monorepo_shared_flag
    FROM fact_repository_snapshot
    QUALIFY ROW_NUMBER() OVER (PARTITION BY repo_key ORDER BY snapshot_date DESC) = 1
)
SELECT
    p.ecosystem_code,
    p.package_name,
    c.category_name,
    r.github_owner_repo,
    p.monorepo_directory,
    r.mapping_quality,
    lr.stars_count,
    r.is_monorepo
FROM dim_package p
JOIN dim_technology_category c ON p.category_key = c.category_key
JOIN dim_repository r ON p.repo_key = r.repo_key
LEFT JOIN latest_repo lr ON r.repo_key = lr.repo_key
WHERE p.is_active_cohort = TRUE
  AND (r.is_monorepo = TRUE OR r.mapping_quality <> 'EXACT')
ORDER BY p.ecosystem_code, p.package_name;
```

#### `Q04` — License Normalization & Fragmentation Breakdown
- **Business Question:** What is the SPDX license distribution across the 48 active packages, and which PyPI packages required classifier or full-text fallback?
- **Tables Required:** `dim_package`, `dim_repository`
- **Key SQL Constructs:** `GROUP BY GROUPING SETS`, `STRING_AGG`, `COUNT(*)`.
- **Output Columns:** `ecosystem_code`, `license_source`, `license_normalized`, `package_count`, `packages`
- **Expected Interpretation:** Confirms `24/24` npm packages use clean `package.license`, while PyPI splits across PEP 639 `info.license_expression` (`15/24`), `info.classifiers` fallback (`5/24` including `seaborn` classifier-only and `scipy`/`polars`/`matplotlib`/`jupyterlab` full-text fallbacks), and short `info.license` strings (`4/24`).
- **Required Data Availability:** `T0`.

```sql
SELECT
    p.ecosystem_code,
    p.license_source,
    p.license_normalized,
    COUNT(*) AS package_count,
    STRING_AGG(p.package_name, ', ' ORDER BY p.package_name) AS packages
FROM dim_package p
WHERE p.is_active_cohort = TRUE
GROUP BY p.ecosystem_code, p.license_source, p.license_normalized
ORDER BY p.ecosystem_code, package_count DESC, p.license_normalized;
```

#### `Q05` — Technology Selection Scenario Top Recommendations
- **Business Question:** Under each of the 5 selection scenarios (`BALANCED`, `SECURITY_FIRST`, `ADOPTION_FIRST`, `MAINTENANCE_FIRST`, `ENTERPRISE_COMPLIANCE`), which package wins each benchmark group?
- **Tables Required:** `fact_selection_evaluation`, `dim_selection_scenario`, `dim_benchmark_group`, `dim_package`
- **Key SQL Constructs:** Multi-table `JOIN`, `QUALIFY` rank filtering, `COALESCE` for disqualification notes.
- **Output Columns:** `scenario_code`, `benchmark_group_name`, `winner_package`, `ecosystem_code`, `weighted_total_score`, `disqualification_flags`
- **Expected Interpretation:** Demonstrates deterministic sensitivity of rankings to weight vectors without opaque AI heuristics.
- **Required Data Availability:** `T0`.

```sql
WITH latest_eval AS (
    SELECT * FROM fact_selection_evaluation
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_selection_evaluation)
)
SELECT
    sc.scenario_code,
    bg.benchmark_group_name,
    p.package_name AS winner_package,
    p.ecosystem_code,
    ROUND(ev.weighted_total_score, 2) AS weighted_total_score,
    COALESCE(ev.disqualification_flags, 'NONE') AS disqualification_flags
FROM latest_eval ev
JOIN dim_selection_scenario sc ON ev.scenario_key = sc.scenario_key
JOIN dim_benchmark_group bg ON ev.benchmark_group_key = bg.benchmark_group_key
JOIN dim_package p ON ev.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
  AND ev.scenario_rank = 1
ORDER BY bg.benchmark_group_name, sc.scenario_code;
```

---

### Section B: Window Functions & Ranking (`Q06`–`Q10`)

#### `Q06` — Intra-Ecosystem Benchmark Ranking & Quartile Assignment
- **Business Question:** How does every active package rank within its ecosystem and benchmark group across health, risk, and adoption percentiles?
- **Tables Required:** `fact_benchmark_ranking_snapshot`, `dim_benchmark_group`, `dim_package`
- **Key SQL Constructs:** `DENSE_RANK()`, `NTILE(4)`, `PERCENT_RANK()`, `PARTITION BY ecosystem_code`.
- **Output Columns:** `ecosystem_code`, `benchmark_group_name`, `package_name`, `adoption_percentile_in_eco`, `health_score`, `composite_risk_score`, `rank_in_ecosystem`, `quartile`
- **Expected Interpretation:** Provides intra-ecosystem quartiles (`Q1`–`Q4`) ensuring `npm` (`1.98B` max `zod`) and `PyPI` (`1.49B` max `requests`) are ranked on normalized scales.
- **Required Data Availability:** `T0`.

```sql
WITH latest_rank AS (
    SELECT * FROM fact_benchmark_ranking_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_benchmark_ranking_snapshot)
)
SELECT
    r.ecosystem_code,
    bg.benchmark_group_name,
    p.package_name,
    ROUND(r.adoption_percentile_in_eco * 100, 1) AS adoption_pct,
    ROUND(r.health_score, 2) AS health_score,
    ROUND(r.composite_risk_score, 2) AS composite_risk_score,
    DENSE_RANK() OVER (PARTITION BY r.ecosystem_code ORDER BY r.benchmark_composite_score DESC) AS computed_eco_rank,
    NTILE(4) OVER (PARTITION BY r.ecosystem_code ORDER BY r.benchmark_composite_score DESC) AS quartile
FROM latest_rank r
JOIN dim_benchmark_group bg ON r.benchmark_group_key = bg.benchmark_group_key
JOIN dim_package p ON r.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
ORDER BY r.ecosystem_code, computed_eco_rank;
```

#### `Q07` — Top-N Riskiest Packages per Technology Category (`QUALIFY`)
- **Business Question:** Which top 2 packages per technology category carry the highest composite dependency & security risk?
- **Tables Required:** `fact_dependency_risk_snapshot`, `dim_package`, `dim_technology_category`
- **Key SQL Constructs:** `ROW_NUMBER() OVER (PARTITION BY category_name ORDER BY composite_risk_score DESC)`, DuckDB `QUALIFY`.
- **Output Columns:** `category_name`, `ecosystem_code`, `package_name`, `category_risk_rank`, `composite_risk_score`, `active_vuln_clusters_latest`, `transitive_dep_count_d2`, `risk_tier`
- **Expected Interpretation:** Surfaces high-exposure/high-fan-out packages (e.g., `nuxt` with 4 latest advisories and 65 runtime deps, `prisma` RC latest, `transformers` high dep count).
- **Required Data Availability:** `T0`.

```sql
WITH latest_risk AS (
    SELECT * FROM fact_dependency_risk_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_dependency_risk_snapshot)
)
SELECT
    c.category_name,
    p.ecosystem_code,
    p.package_name,
    ROW_NUMBER() OVER (PARTITION BY c.category_name ORDER BY r.composite_risk_score DESC) AS category_risk_rank,
    ROUND(r.composite_risk_score, 2) AS composite_risk_score,
    r.active_vuln_clusters_latest,
    r.transitive_dep_count_d2,
    r.risk_tier
FROM latest_risk r
JOIN dim_package p ON r.package_key = p.package_key
JOIN dim_technology_category c ON p.category_key = c.category_key
WHERE p.is_active_cohort = TRUE
QUALIFY category_risk_rank <= 2
ORDER BY c.category_name, category_risk_rank;
```

#### `Q08` — Release Cadence Interval Stability (`LAG` over Category 1 Events)
- **Business Question:** For each active package, what is the median and 90th-percentile inter-release interval (days between releases) over the past 24 months, excluding prereleases?
- **Tables Required:** `fact_package_release`, `dim_package`
- **Key SQL Constructs:** `LAG(published_at_utc) OVER (PARTITION BY package_key ORDER BY published_at_utc)`, `DATE_DIFF('day', ...)`, `QUANTILE_CONT()`.
- **Output Columns:** `ecosystem_code`, `package_name`, `stable_releases_24m`, `median_days_between_releases`, `p90_days_between_releases`, `max_gap_days`
- **Expected Interpretation:** Separates rapid-cadence tools (`ruff`, `vite`, `fastapi`) from deliberate/mature utilities (`lodash`, `redux`, `seaborn`), filtering out prerelease noise (`prisma` RCs).
- **Required Data Availability:** `T0` (Category 1 backfill from `npm.time` and PyPI Simple JSON `upload-time`).

```sql
WITH release_gaps AS (
    SELECT
        r.package_key,
        r.published_at_utc,
        DATE_DIFF(
            'day',
            LAG(r.published_at_utc) OVER (PARTITION BY r.package_key ORDER BY r.published_at_utc),
            r.published_at_utc
        ) AS gap_days
    FROM fact_package_release r
    WHERE r.is_prerelease = FALSE
      AND r.is_yanked = FALSE
      AND r.published_at_utc >= CURRENT_TIMESTAMP - INTERVAL '24 months'
)
SELECT
    p.ecosystem_code,
    p.package_name,
    COUNT(*) AS stable_releases_24m,
    ROUND(QUANTILE_CONT(rg.gap_days, 0.50), 1) AS median_days_between_releases,
    ROUND(QUANTILE_CONT(rg.gap_days, 0.90), 1) AS p90_days_between_releases,
    MAX(rg.gap_days) AS max_gap_days
FROM release_gaps rg
JOIN dim_package p ON rg.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
  AND rg.gap_days IS NOT NULL
GROUP BY p.ecosystem_code, p.package_name
ORDER BY stable_releases_24m DESC;
```

#### `Q09` — Cumulative Download Share (Pareto Concentration Curve)
- **Business Question:** Within each ecosystem, what cumulative percentage of total ecosystem 30-day downloads do the top-K packages represent?
- **Tables Required:** `fact_adoption_metrics_daily`, `dim_package`
- **Key SQL Constructs:** `SUM(...) OVER (PARTITION BY ecosystem_code ORDER BY downloads_30d_rolling DESC ROWS UNBOUNDED PRECEDING)`, `SUM(...) OVER (PARTITION BY ecosystem_code)`.
- **Output Columns:** `ecosystem_code`, `eco_dl_rank`, `package_name`, `downloads_30d_rolling`, `pct_of_cohort_downloads`, `cumulative_pct`
- **Expected Interpretation:** Quantifies Pareto skew within each ecosystem independently (e.g., top 5 npm packages vs. top 5 PyPI packages like `requests`, `pydantic`, `numpy`, `pytest`, `httpx`).
- **Required Data Availability:** `T0` (Category 1 download window).

```sql
WITH latest_dl AS (
    SELECT package_key, ecosystem_code, downloads_30d_rolling
    FROM fact_adoption_metrics_daily
    QUALIFY ROW_NUMBER() OVER (PARTITION BY package_key ORDER BY metric_date DESC) = 1
)
SELECT
    d.ecosystem_code,
    ROW_NUMBER() OVER (PARTITION BY d.ecosystem_code ORDER BY d.downloads_30d_rolling DESC) AS eco_dl_rank,
    p.package_name,
    d.downloads_30d_rolling,
    ROUND(100.0 * d.downloads_30d_rolling / SUM(d.downloads_30d_rolling) OVER (PARTITION BY d.ecosystem_code), 2) AS pct_of_cohort_downloads,
    ROUND(
        100.0 * SUM(d.downloads_30d_rolling) OVER (
            PARTITION BY d.ecosystem_code ORDER BY d.downloads_30d_rolling DESC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) / SUM(d.downloads_30d_rolling) OVER (PARTITION BY d.ecosystem_code),
        2
    ) AS cumulative_pct
FROM latest_dl d
JOIN dim_package p ON d.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
ORDER BY d.ecosystem_code, eco_dl_rank;
```

#### `Q10` — Rank Volatility Across Scoring Scenarios (`LEAD`/`MAX`-`MIN`)
- **Business Question:** Which packages experience the largest rank swings across the 5 decision scenarios (`SECURITY_FIRST` vs `ADOPTION_FIRST`, etc.)?
- **Tables Required:** `fact_selection_evaluation`, `dim_package`, `dim_benchmark_group`, `dim_selection_scenario`
- **Key SQL Constructs:** `MIN(scenario_rank) OVER`, `MAX(scenario_rank) OVER`, `MAX(CASE WHEN ...)` pivot.
- **Output Columns:** `benchmark_group_name`, `package_name`, `rank_balanced`, `rank_security_first`, `rank_adoption_first`, `rank_spread`
- **Expected Interpretation:** Directly feeds the Sensitivity Analysis view by highlighting packages whose recommendation depends heavily on stakeholder priorities.
- **Required Data Availability:** `T0`.

```sql
WITH latest_eval AS (
    SELECT * FROM fact_selection_evaluation
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_selection_evaluation)
)
SELECT
    bg.benchmark_group_name,
    p.package_name,
    MAX(CASE WHEN sc.scenario_code = 'BALANCED' THEN ev.scenario_rank END) AS rank_balanced,
    MAX(CASE WHEN sc.scenario_code = 'SECURITY_FIRST' THEN ev.scenario_rank END) AS rank_security_first,
    MAX(CASE WHEN sc.scenario_code = 'ADOPTION_FIRST' THEN ev.scenario_rank END) AS rank_adoption_first,
    MAX(ev.scenario_rank) - MIN(ev.scenario_rank) AS rank_spread
FROM latest_eval ev
JOIN dim_selection_scenario sc ON ev.scenario_key = sc.scenario_key
JOIN dim_benchmark_group bg ON ev.benchmark_group_key = bg.benchmark_group_key
JOIN dim_package p ON ev.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
GROUP BY bg.benchmark_group_name, p.package_name
HAVING MAX(ev.scenario_rank) - MIN(ev.scenario_rank) > 0
ORDER BY rank_spread DESC, bg.benchmark_group_name;
```

---

### Section C: Rolling Metrics & Growth Calculations (`Q11`–`Q16`)

#### `Q11` — 7-Day & 28-Day Rolling Download Momentum (Weekday-Adjusted)
- **Business Question:** What is the 7-day moving average vs. 28-day baseline moving average of daily downloads per package over the 180-day aligned overlap window?
- **Tables Required:** `fact_adoption_metrics_daily`, `dim_package`
- **Key SQL Constructs:** `AVG(...) OVER (PARTITION BY package_key ORDER BY metric_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)`, `ROWS BETWEEN 27 PRECEDING AND CURRENT ROW`.
- **Output Columns:** `ecosystem_code`, `package_name`, `metric_date`, `downloads_daily`, `ma_7d`, `ma_28d`, `momentum_ratio_7d_vs_28d`
- **Expected Interpretation:** Smooths CI/CD weekday spikes vs. weekend drops. Comparing `ma_7d / ma_28d` > `1.05` surfaces genuine short-term acceleration without mixing npm's 18-month tail into PyPI's 180-day window.
- **Required Data Availability:** `T0` (Category 1 180-day aligned download backfill).

```sql
WITH aligned_window AS (
    SELECT a.package_key, a.ecosystem_code, a.metric_date, a.downloads_daily
    FROM fact_adoption_metrics_daily a
    JOIN dim_package p ON a.package_key = p.package_key
    WHERE p.is_active_cohort = TRUE
      AND a.metric_date >= (SELECT MAX(metric_date) - INTERVAL '180 days' FROM fact_adoption_metrics_daily)
)
SELECT
    ecosystem_code,
    p.package_name,
    metric_date,
    downloads_daily,
    ROUND(AVG(downloads_daily) OVER (PARTITION BY aw.package_key ORDER BY metric_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 0) AS ma_7d,
    ROUND(AVG(downloads_daily) OVER (PARTITION BY aw.package_key ORDER BY metric_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW), 0) AS ma_28d,
    ROUND(
        AVG(downloads_daily) OVER (PARTITION BY aw.package_key ORDER BY metric_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
        / NULLIF(AVG(downloads_daily) OVER (PARTITION BY aw.package_key ORDER BY metric_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW), 0),
        4
    ) AS momentum_ratio_7d_vs_28d
FROM aligned_window aw
JOIN dim_package p ON aw.package_key = p.package_key
QUALIFY ROW_NUMBER() OVER (PARTITION BY aw.package_key ORDER BY metric_date DESC) = 1
ORDER BY momentum_ratio_7d_vs_28d DESC;
```

#### `Q12` — Period-over-Period 30-Day Download Growth Rate (180-Day Window)
- **Business Question:** Which packages grew fastest in 30-day downloads compared to the prior 30-day period and 90 days prior?
- **Tables Required:** `fact_adoption_metrics_daily`, `dim_package`
- **Key SQL Constructs:** `LAG(downloads_30d_rolling, 30)`, `LAG(downloads_30d_rolling, 90)`, percentage growth formula.
- **Output Columns:** `ecosystem_code`, `package_name`, `metric_date`, `dl_30d_current`, `dl_30d_prev_30d`, `mom_growth_pct`, `qoq_growth_pct`
- **Expected Interpretation:** Highlights fast-rising tools (e.g., `ruff`, `polars`, `vitest`, `zod`, `httpx`) vs. mature baselines (`lodash`, `requests`, `webpack`).
- **Required Data Availability:** `T0` (requires `>= 120` days of Category 1 daily download history, satisfied by both 180d `pypistats` and 540d `npm`).

```sql
WITH windowed AS (
    SELECT
        a.package_key,
        a.ecosystem_code,
        a.metric_date,
        a.downloads_30d_rolling,
        LAG(a.downloads_30d_rolling, 30) OVER (PARTITION BY a.package_key ORDER BY a.metric_date) AS dl_30d_lag30,
        LAG(a.downloads_30d_rolling, 90) OVER (PARTITION BY a.package_key ORDER BY a.metric_date) AS dl_30d_lag90
    FROM fact_adoption_metrics_daily a
)
SELECT
    w.ecosystem_code,
    p.package_name,
    w.metric_date,
    w.downloads_30d_rolling AS dl_30d_current,
    w.dl_30d_lag30,
    ROUND(100.0 * (w.downloads_30d_rolling - w.dl_30d_lag30) / NULLIF(w.dl_30d_lag30, 0), 2) AS mom_growth_pct,
    ROUND(100.0 * (w.downloads_30d_rolling - w.dl_30d_lag90) / NULLIF(w.dl_30d_lag90, 0), 2) AS qoq_growth_pct
FROM windowed w
JOIN dim_package p ON w.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
QUALIFY ROW_NUMBER() OVER (PARTITION BY w.package_key ORDER BY w.metric_date DESC) = 1
ORDER BY mom_growth_pct DESC NULLS LAST;
```

#### `Q13` — Forward-Only 7-Day & 30-Day GitHub Star Velocity
- **Business Question:** Since `T0`, which repositories show the fastest absolute and percentage star growth over 7-day and 30-day forward snapshot windows?
- **Tables Required:** `fact_repository_snapshot`, `dim_repository`, `dim_package`
- **Key SQL Constructs:** `LAG` / `ASOF` or date-keyed self-join on `(repo_key, snapshot_date - INTERVAL '30 days')`, monorepo flag surfacing.
- **Output Columns:** `github_owner_repo`, `mapped_packages`, `monorepo_shared_flag`, `snapshot_date`, `stars_current`, `star_delta_7d`, `star_delta_30d`, `star_growth_30d_pct`
- **Expected Interpretation:** Strictly forward-only from `T0` (never backfilled). Requires `>= 7` snapshots for 7d delta and `>= 30` snapshots for 30d delta.
- **Required Data Availability:** `>= 7 snapshots` (for 7d delta) / `>= 30 snapshots` (for 30d delta).

```sql
WITH repo_series AS (
    SELECT
        r.repo_key,
        r.snapshot_date,
        r.stars_count,
        r.monorepo_shared_flag,
        LAG(r.stars_count, 7) OVER (PARTITION BY r.repo_key ORDER BY r.snapshot_date) AS stars_7d_ago,
        LAG(r.stars_count, 30) OVER (PARTITION BY r.repo_key ORDER BY r.snapshot_date) AS stars_30d_ago
    FROM fact_repository_snapshot r
    WHERE r.http_status IN (200, 304)
),
pkg_map AS (
    SELECT repo_key, STRING_AGG(ecosystem_code || ':' || package_name, ', ' ORDER BY package_name) AS mapped_packages
    FROM dim_package
    WHERE is_active_cohort = TRUE
    GROUP BY repo_key
)
SELECT
    dr.github_owner_repo,
    pm.mapped_packages,
    rs.monorepo_shared_flag,
    rs.snapshot_date,
    rs.stars_count AS stars_current,
    rs.stars_count - rs.stars_7d_ago AS star_delta_7d,
    rs.stars_count - rs.stars_30d_ago AS star_delta_30d,
    ROUND(100.0 * (rs.stars_count - rs.stars_30d_ago) / NULLIF(rs.stars_30d_ago, 0), 3) AS star_growth_30d_pct
FROM repo_series rs
JOIN dim_repository dr ON rs.repo_key = dr.repo_key
JOIN pkg_map pm ON rs.repo_key = pm.repo_key
QUALIFY ROW_NUMBER() OVER (PARTITION BY rs.repo_key ORDER BY rs.snapshot_date DESC) = 1
ORDER BY star_delta_30d DESC NULLS LAST;
```

#### `Q14` — Open-Issue Backlog Drift & Resolution Pressure (Forward-Only)
- **Business Question:** Which repositories are accumulating open issues faster than their 30-day baseline?
- **Tables Required:** `fact_repository_snapshot`, `dim_repository`, `dim_package`
- **Key SQL Constructs:** `FIRST_VALUE` / `LAG`, delta ratio, `WHERE` active filter.
- **Output Columns:** `github_owner_repo`, `snapshot_date`, `open_issues_current`, `open_issues_30d_ago`, `issue_backlog_delta_30d`, `issue_backlog_growth_pct`
- **Expected Interpretation:** Rising open issues paired with declining `commits_last_7d` signals maintenance strain.
- **Required Data Availability:** `>= 30 snapshots`.

```sql
WITH issue_hist AS (
    SELECT
        repo_key,
        snapshot_date,
        open_issues_count,
        LAG(open_issues_count, 30) OVER (PARTITION BY repo_key ORDER BY snapshot_date) AS issues_30d_ago
    FROM fact_repository_snapshot
    WHERE http_status IN (200, 304)
)
SELECT
    dr.github_owner_repo,
    ih.snapshot_date,
    ih.open_issues_count AS open_issues_current,
    ih.issues_30d_ago AS open_issues_30d_ago,
    ih.open_issues_count - ih.issues_30d_ago AS issue_backlog_delta_30d,
    ROUND(100.0 * (ih.open_issues_count - ih.issues_30d_ago) / NULLIF(ih.issues_30d_ago, 0), 2) AS issue_backlog_growth_pct
FROM issue_hist ih
JOIN dim_repository dr ON ih.repo_key = dr.repo_key
QUALIFY ROW_NUMBER() OVER (PARTITION BY ih.repo_key ORDER BY ih.snapshot_date DESC) = 1
ORDER BY issue_backlog_delta_30d DESC NULLS LAST;
```

#### `Q15` — Composite Risk Score Trajectory & Risk-Tier Transitions
- **Business Question:** Which packages moved between `LOW`, `MEDIUM`, `HIGH`, and `CRITICAL` risk tiers over consecutive snapshots?
- **Tables Required:** `fact_dependency_risk_snapshot`, `dim_package`
- **Key SQL Constructs:** `LAG(risk_tier)`, `LAG(composite_risk_score)`, change detection filter.
- **Output Columns:** `ecosystem_code`, `package_name`, `snapshot_date`, `prev_risk_tier`, `risk_tier`, `prev_score`, `composite_risk_score`, `score_delta`
- **Expected Interpretation:** Monitors forward-only risk-tier transitions triggered by newly published OSV advisories or `deps.dev` resolution updates.
- **Required Data Availability:** `>= 7 snapshots` (meaningful from `T1` onward).

```sql
WITH risk_transitions AS (
    SELECT
        r.package_key,
        r.ecosystem_code,
        r.snapshot_date,
        r.composite_risk_score,
        r.risk_tier,
        LAG(r.risk_tier) OVER (PARTITION BY r.package_key ORDER BY r.snapshot_date) AS prev_risk_tier,
        LAG(r.composite_risk_score) OVER (PARTITION BY r.package_key ORDER BY r.snapshot_date) AS prev_score
    FROM fact_dependency_risk_snapshot r
)
SELECT
    rt.ecosystem_code,
    p.package_name,
    rt.snapshot_date,
    rt.prev_risk_tier,
    rt.risk_tier,
    ROUND(rt.prev_score, 2) AS prev_score,
    ROUND(rt.composite_risk_score, 2) AS composite_risk_score,
    ROUND(rt.composite_risk_score - rt.prev_score, 2) AS score_delta
FROM risk_transitions rt
JOIN dim_package p ON rt.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
  AND rt.prev_risk_tier IS NOT NULL
  AND (rt.risk_tier <> rt.prev_risk_tier OR ABS(rt.composite_risk_score - rt.prev_score) >= 2.0)
ORDER BY rt.snapshot_date DESC, ABS(rt.composite_risk_score - rt.prev_score) DESC;
```

#### `Q16` — 18-Month Long-Run Adoption Trend (npm-Only Extended Window)
- **Business Question:** Over npm's full 18-month (~540-day) download history, which npm packages exhibit sustained compound monthly growth vs. plateauing adoption?
- **Tables Required:** `fact_adoption_metrics_daily`, `dim_package`, `dim_ecosystem`
- **Key SQL Constructs:** Monthly aggregation via `DATE_TRUNC('month', metric_date)`, `FIRST_VALUE` / `LAST_VALUE`, CAGR-like monthly rate `POWER(end/start, 1.0/n) - 1`.
- **Output Columns:** `package_name`, `months_observed`, `first_month_avg_daily`, `latest_month_avg_daily`, `cmgr_pct`
- **Expected Interpretation:** Explicitly restricted to `ecosystem_code = 'npm'` (`source_window_max_days = 540`) because `pypistats.org` is capped at 180 days.
- **Required Data Availability:** `T0` (Category 1 npm 18-month backfill).

```sql
WITH monthly_npm AS (
    SELECT
        a.package_key,
        DATE_TRUNC('month', a.metric_date) AS month_start,
        AVG(a.downloads_daily) AS avg_daily_dl,
        COUNT(*) AS days_in_month
    FROM fact_adoption_metrics_daily a
    JOIN dim_package p ON a.package_key = p.package_key
    WHERE a.ecosystem_code = 'npm'
      AND p.is_active_cohort = TRUE
    GROUP BY a.package_key, DATE_TRUNC('month', a.metric_date)
    HAVING COUNT(*) >= 25
),
bounds AS (
    SELECT
        package_key,
        COUNT(*) AS months_observed,
        ARG_MIN(avg_daily_dl, month_start) AS first_month_avg,
        ARG_MAX(avg_daily_dl, month_start) AS last_month_avg
    FROM monthly_npm
    GROUP BY package_key
)
SELECT
    p.package_name,
    b.months_observed,
    ROUND(b.first_month_avg, 0) AS first_month_avg_daily,
    ROUND(b.last_month_avg, 0) AS latest_month_avg_daily,
    ROUND((POWER(b.last_month_avg / NULLIF(b.first_month_avg, 0), 1.0 / NULLIF(b.months_observed - 1, 0)) - 1) * 100, 2) AS cmgr_pct
FROM bounds b
JOIN dim_package p ON b.package_key = p.package_key
ORDER BY cmgr_pct DESC;
```

---

### Section D: Cohort Analysis (`Q17`–`Q20`)

#### `Q17` — Package Maturity Cohort Analysis (Age Since First Release)
- **Business Question:** How do adoption percentiles, composite risk scores, and release cadences differ across package maturity cohorts (`< 5 yrs`, `5–10 yrs`, `> 10 yrs`)?
- **Tables Required:** `dim_package`, `fact_package_snapshot`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`
- **Key SQL Constructs:** `DATE_DIFF('year', first_published_at_utc, CURRENT_TIMESTAMP)`, cohort `CASE` bucketing, `QUANTILE_CONT`.
- **Output Columns:** `ecosystem_code`, `age_cohort`, `package_count`, `median_health_score`, `median_risk_score`, `median_releases_90d`, `median_total_releases`
- **Expected Interpretation:** Reveals whether younger cohorts (`ruff`, `polars`, `zod`, `vitest`, `pydantic`) ship faster with higher health scores than decade-old incumbents (`lodash`, `webpack`, `requests`, `django`).
- **Required Data Availability:** `T0`.

```sql
WITH latest_state AS (
    SELECT
        p.package_key,
        p.ecosystem_code,
        CASE
            WHEN DATE_DIFF('year', p.first_published_at_utc, CURRENT_TIMESTAMP) < 5 THEN '01_Emerging (<5y)'
            WHEN DATE_DIFF('year', p.first_published_at_utc, CURRENT_TIMESTAMP) BETWEEN 5 AND 10 THEN '02_Established (5-10y)'
            ELSE '03_Mature (>10y)'
        END AS age_cohort,
        ps.releases_last_90d,
        ps.total_release_count,
        hs.ecosystem_health_score,
        rs.composite_risk_score
    FROM dim_package p
    JOIN fact_package_snapshot ps ON p.package_key = ps.package_key
    JOIN fact_ecosystem_health_snapshot hs ON p.package_key = hs.package_key AND ps.snapshot_date = hs.snapshot_date
    JOIN fact_dependency_risk_snapshot rs ON p.package_key = rs.package_key AND ps.snapshot_date = rs.snapshot_date
    WHERE p.is_active_cohort = TRUE
      AND ps.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_package_snapshot)
)
SELECT
    ecosystem_code,
    age_cohort,
    COUNT(*) AS package_count,
    ROUND(QUANTILE_CONT(ecosystem_health_score, 0.50), 2) AS median_health_score,
    ROUND(QUANTILE_CONT(composite_risk_score, 0.50), 2) AS median_risk_score,
    ROUND(QUANTILE_CONT(releases_last_90d, 0.50), 1) AS median_releases_90d,
    ROUND(QUANTILE_CONT(total_release_count, 0.50), 0) AS median_total_releases
FROM latest_state
GROUP BY ecosystem_code, age_cohort
ORDER BY ecosystem_code, age_cohort;
```

#### `Q18` — Category-Level Health vs. Risk Cohort Matrix
- **Business Question:** Which technology categories (`Frontend UI`, `Backend Web Framework`, `Data Analysis`, `ORM / Database`, etc.) show the highest median risk and lowest median health?
- **Tables Required:** `dim_technology_category`, `dim_package`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`
- **Key SQL Constructs:** Multi-table `JOIN`, `GROUP BY`, `FILTER (WHERE ...)`, `QUANTILE_CONT`.
- **Output Columns:** `category_name`, `package_count`, `npm_count`, `pypi_count`, `median_health_score`, `median_risk_score`, `high_or_critical_count`
- **Expected Interpretation:** Pinpoints structural risk hotspots by software layer (e.g., meta-frameworks/ORMs vs. zero-dep utilities).
- **Required Data Availability:** `T0`.

```sql
WITH latest_snap AS (
    SELECT MAX(snapshot_date) AS snap_dt FROM fact_ecosystem_health_snapshot
)
SELECT
    c.category_name,
    COUNT(*) AS package_count,
    COUNT(*) FILTER (WHERE p.ecosystem_code = 'npm') AS npm_count,
    COUNT(*) FILTER (WHERE p.ecosystem_code = 'pypi') AS pypi_count,
    ROUND(QUANTILE_CONT(hs.ecosystem_health_score, 0.50), 2) AS median_health_score,
    ROUND(QUANTILE_CONT(rs.composite_risk_score, 0.50), 2) AS median_risk_score,
    COUNT(*) FILTER (WHERE rs.risk_tier IN ('HIGH', 'CRITICAL')) AS high_or_critical_count
FROM dim_package p
JOIN dim_technology_category c ON p.category_key = c.category_key
JOIN latest_snap ls ON TRUE
JOIN fact_ecosystem_health_snapshot hs ON p.package_key = hs.package_key AND hs.snapshot_date = ls.snap_dt
JOIN fact_dependency_risk_snapshot rs ON p.package_key = rs.package_key AND rs.snapshot_date = ls.snap_dt
WHERE p.is_active_cohort = TRUE
GROUP BY c.category_name
ORDER BY median_risk_score DESC;
```

#### `Q19` — PyPI Yanked-Release Behavior Cohort Analysis
- **Business Question:** How prevalent are yanked releases across the 24 PyPI packages, and does high yank frequency correlate with rapid release velocity?
- **Tables Required:** `fact_package_release`, `dim_package`, `fact_package_snapshot`
- **Key SQL Constructs:** `FILTER (WHERE is_yanked = TRUE)`, ratio computation, cohort segmentation (`0 yanked`, `1–5 yanked`, `> 5 yanked`).
- **Output Columns:** `yank_cohort`, `package_count`, `packages`, `median_total_releases`, `max_yanked_count`, `median_yank_rate_pct`
- **Expected Interpretation:** Confirms `15/24` validated PyPI packages have historical yanks, led by `polars` (`67/435` yanked) and `transformers` (`6` yanked).
- **Required Data Availability:** `T0` (Category 1/2 PyPI metadata).

```sql
WITH pypi_yanks AS (
    SELECT
        p.package_name,
        COUNT(*) AS total_releases,
        COUNT(*) FILTER (WHERE r.is_yanked = TRUE) AS yanked_count,
        100.0 * COUNT(*) FILTER (WHERE r.is_yanked = TRUE) / NULLIF(COUNT(*), 0) AS yank_rate_pct
    FROM dim_package p
    JOIN fact_package_release r ON p.package_key = r.package_key
    WHERE p.is_active_cohort = TRUE
      AND p.ecosystem_code = 'pypi'
    GROUP BY p.package_name
)
SELECT
    CASE
        WHEN yanked_count = 0 THEN '0_Clean (0 yanked)'
        WHEN yanked_count <= 5 THEN '1_Low (1-5 yanked)'
        ELSE '2_Elevated (>5 yanked)'
    END AS yank_cohort,
    COUNT(*) AS package_count,
    STRING_AGG(package_name || ' (' || yanked_count || ')', ', ' ORDER BY yanked_count DESC) AS packages,
    ROUND(QUANTILE_CONT(total_releases, 0.50), 0) AS median_total_releases,
    MAX(yanked_count) AS max_yanked_count,
    ROUND(QUANTILE_CONT(yank_rate_pct, 0.50), 2) AS median_yank_rate_pct
FROM pypi_yanks
GROUP BY 1
ORDER BY 1;
```

#### `Q20` — Release-Year Cohort Adoption Retention (Package Creation Vintage)
- **Business Question:** How do current 30-day download percentiles compare across package creation-year cohorts (`<= 2015`, `2016–2019`, `>= 2020`)?
- **Tables Required:** `dim_package`, `fact_benchmark_ranking_snapshot`
- **Key SQL Constructs:** `EXTRACT(YEAR FROM first_published_at_utc)`, `CASE`, `QUANTILE_CONT`, `AVG`.
- **Output Columns:** `ecosystem_code`, `creation_vintage`, `package_count`, `avg_adoption_pct`, `median_adoption_pct`, `sample_packages`
- **Expected Interpretation:** Evaluates incumbent persistence (`express`, `lodash`, `numpy`, `requests`) vs. modern challengers (`zod`, `vitest`, `ruff`, `polars`, `fastapi`).
- **Required Data Availability:** `T0`.

```sql
WITH latest_bench AS (
    SELECT package_key, ecosystem_code, adoption_percentile_in_eco
    FROM fact_benchmark_ranking_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_benchmark_ranking_snapshot)
)
SELECT
    p.ecosystem_code,
    CASE
        WHEN EXTRACT(YEAR FROM p.first_published_at_utc) <= 2015 THEN '2015_and_earlier'
        WHEN EXTRACT(YEAR FROM p.first_published_at_utc) BETWEEN 2016 AND 2019 THEN '2016_to_2019'
        ELSE '2020_and_later'
    END AS creation_vintage,
    COUNT(*) AS package_count,
    ROUND(AVG(lb.adoption_percentile_in_eco) * 100, 1) AS avg_adoption_pct,
    ROUND(QUANTILE_CONT(lb.adoption_percentile_in_eco, 0.50) * 100, 1) AS median_adoption_pct,
    STRING_AGG(p.package_name, ', ' ORDER BY lb.adoption_percentile_in_eco DESC) AS sample_packages
FROM dim_package p
JOIN latest_bench lb ON p.package_key = lb.package_key
WHERE p.is_active_cohort = TRUE
GROUP BY 1, 2
ORDER BY p.ecosystem_code, creation_vintage;
```

---

### Section E: Concentration Analysis (Bus Factor, Dependency Hubs, Gini & HHI) (`Q21`–`Q25`)

#### `Q21` — Repository Bus-Factor Concentration Screening
- **Business Question:** Which active repositories exhibit single-maintainer dominance (`top_contributor_commit_share >= 0.70`) and low OpenSSF Scorecard scores?
- **Tables Required:** `fact_repository_snapshot`, `dim_repository`, `dim_package`
- **Key SQL Constructs:** CTE with `QUALIFY`, multi-condition risk labeling, `STRING_AGG` for monorepo mapping.
- **Output Columns:** `github_owner_repo`, `mapped_packages`, `monorepo_shared_flag`, `top_contributor_commit_share`, `top3_contributors_commit_share`, `active_contributors_sampled_10`, `openssf_scorecard_overall`, `bus_factor_risk_flag`
- **Expected Interpretation:** Uses `/contributors?per_page=10&anon=1` safely (respecting the 500-author API limit). Flags single-author concentration without invoking rejected `/stats/commit_activity`.
- **Required Data Availability:** `T0` (post-reset GitHub Actions `GITHUB_TOKEN` run).

```sql
WITH latest_repo AS (
    SELECT * FROM fact_repository_snapshot
    WHERE http_status IN (200, 304)
    QUALIFY ROW_NUMBER() OVER (PARTITION BY repo_key ORDER BY snapshot_date DESC) = 1
),
pkg_names AS (
    SELECT repo_key, STRING_AGG(package_name, ', ' ORDER BY package_name) AS mapped_packages
    FROM dim_package
    WHERE is_active_cohort = TRUE
    GROUP BY repo_key
)
SELECT
    dr.github_owner_repo,
    pn.mapped_packages,
    lr.monorepo_shared_flag,
    ROUND(lr.top_contributor_commit_share * 100, 1) AS top1_share_pct,
    ROUND(lr.top3_contributors_commit_share * 100, 1) AS top3_share_pct,
    lr.active_contributors_sampled_10,
    lr.openssf_scorecard_overall,
    CASE
        WHEN lr.top_contributor_commit_share >= 0.70 THEN 'HIGH_BUS_FACTOR_RISK'
        WHEN lr.top3_contributors_commit_share >= 0.85 THEN 'MODERATE_CONCENTRATION'
        ELSE 'DISTRIBUTED'
    END AS bus_factor_risk_flag
FROM latest_repo lr
JOIN dim_repository dr ON lr.repo_key = dr.repo_key
JOIN pkg_names pn ON lr.repo_key = pn.repo_key
ORDER BY lr.top_contributor_commit_share DESC NULLS LAST;
```

#### `Q22` — Shared Transitive Dependency Hubs Across the 48-Package Portfolio
- **Business Question:** Which transitive child packages (`depth <= 2`) appear as shared dependencies across the highest number of our 48 root packages (supply-chain concentration hubs)?
- **Tables Required:** `fact_resolved_dependency_edge`, `dim_package`
- **Key SQL Constructs:** `COUNT(DISTINCT root_package_key)`, `SUM(CASE WHEN depth = 1 ...)`, `STRING_AGG(DISTINCT ...)`.
- **Output Columns:** `child_ecosystem_code`, `child_package_name`, `dependent_root_count`, `direct_root_count`, `transitive_d2_root_count`, `portfolio_penetration_pct`, `dependent_roots`
- **Expected Interpretation:** Identifies critical shared leaf/mid-graph hubs (e.g., `typing-extensions` / `urllib3` / `certifi` / `idna` in PyPI; `ms` / `debug` / `picomatch` / `semver` in npm) where a single upstream CVE creates portfolio-wide blast radius.
- **Required Data Availability:** `T0`.

```sql
WITH latest_edges AS (
    SELECT DISTINCT
        e.root_package_key,
        e.child_ecosystem_code,
        e.child_package_name,
        MIN(e.depth) AS min_depth
    FROM fact_resolved_dependency_edge e
    JOIN dim_package p ON e.root_package_key = p.package_key
    WHERE p.is_active_cohort = TRUE
      AND e.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_resolved_dependency_edge)
    GROUP BY e.root_package_key, e.child_ecosystem_code, e.child_package_name
)
SELECT
    le.child_ecosystem_code,
    le.child_package_name,
    COUNT(DISTINCT le.root_package_key) AS dependent_root_count,
    COUNT(DISTINCT le.root_package_key) FILTER (WHERE le.min_depth = 1) AS direct_root_count,
    COUNT(DISTINCT le.root_package_key) FILTER (WHERE le.min_depth = 2) AS transitive_d2_root_count,
    ROUND(100.0 * COUNT(DISTINCT le.root_package_key) / 24.0, 1) AS eco_portfolio_penetration_pct,
    STRING_AGG(p.package_name, ', ' ORDER BY p.package_name) AS dependent_roots
FROM latest_edges le
JOIN dim_package p ON le.root_package_key = p.package_key
GROUP BY le.child_ecosystem_code, le.child_package_name
HAVING COUNT(DISTINCT le.root_package_key) >= 3
ORDER BY dependent_root_count DESC, le.child_ecosystem_code, le.child_package_name;
```

#### `Q23` — Herfindahl-Hirschman Index (HHI) & Gini Coefficient of Ecosystem Adoption
- **Business Question:** How concentrated are 30-day downloads within each 24-package ecosystem cohort using formal HHI ($\sum s_i^2$) and exact SQL Gini coefficient?
- **Tables Required:** `fact_adoption_metrics_daily`, `dim_package`
- **Key SQL Constructs:** Windowed `ROW_NUMBER()` rank-ordered Gini formula $G = \frac{2\sum i \cdot x_i}{n \sum x_i} - \frac{n+1}{n}$, HHI sum of squared shares.
- **Output Columns:** `ecosystem_code`, `n_packages`, `total_cohort_downloads_30d`, `hhi_0_to_10000`, `gini_coefficient_0_to_1`, `top3_share_pct`
- **Expected Interpretation:** Quantifies market concentration within npm vs. PyPI cohorts without external Python libraries (`scipy`/`numpy`). `HHI > 2500` indicates high concentration; `Gini > 0.50` confirms heavy-tailed download skew.
- **Required Data Availability:** `T0`.

```sql
WITH latest_dl AS (
    SELECT
        a.ecosystem_code,
        p.package_name,
        a.downloads_30d_rolling AS dl_30d
    FROM fact_adoption_metrics_daily a
    JOIN dim_package p ON a.package_key = p.package_key
    WHERE p.is_active_cohort = TRUE
    QUALIFY ROW_NUMBER() OVER (PARTITION BY a.package_key ORDER BY a.metric_date DESC) = 1
),
ranked AS (
    SELECT
        ecosystem_code,
        package_name,
        dl_30d,
        ROW_NUMBER() OVER (PARTITION BY ecosystem_code ORDER BY dl_30d ASC) AS rank_asc,
        ROW_NUMBER() OVER (PARTITION BY ecosystem_code ORDER BY dl_30d DESC) AS rank_desc,
        COUNT(*) OVER (PARTITION BY ecosystem_code) AS n,
        SUM(dl_30d) OVER (PARTITION BY ecosystem_code) AS total_dl
    FROM latest_dl
)
SELECT
    ecosystem_code,
    MAX(n) AS n_packages,
    MAX(total_dl) AS total_cohort_downloads_30d,
    ROUND(SUM(POWER(100.0 * dl_30d / NULLIF(total_dl, 0), 2)), 1) AS hhi_0_to_10000,
    ROUND(
        (2.0 * SUM(rank_asc * dl_30d) / NULLIF(MAX(n) * MAX(total_dl), 0))
        - ((MAX(n) + 1.0) / MAX(n)),
        4
    ) AS gini_coefficient_0_to_1,
    ROUND(100.0 * SUM(dl_30d) FILTER (WHERE rank_desc <= 3) / NULLIF(MAX(total_dl), 0), 2) AS top3_share_pct
FROM ranked
GROUP BY ecosystem_code
ORDER BY ecosystem_code;
```

#### `Q24` — Transitive Vulnerability Blast Radius Concentration
- **Business Question:** Which shared dependency packages account for the highest share of indirect (`depth = 2`) vulnerability exposure across our 48 packages?
- **Tables Required:** `fact_resolved_dependency_edge`, `bridge_package_advisory`, `dim_vulnerability`, `dim_package`
- **Key SQL Constructs:** Multi-hop join (`root -> child -> alias_cluster_id`), `COUNT(DISTINCT ...)`.
- **Output Columns:** `child_ecosystem_code`, `child_package_name`, `child_version`, `affected_root_count`, `distinct_vuln_clusters`, `critical_high_clusters`, `affected_root_packages`
- **Expected Interpretation:** Distinguishes direct risk (`nuxt@4.7.1`) from hidden supply-chain risk inherited through depth-2 dependencies.
- **Required Data Availability:** `T0`.

```sql
WITH latest_edges AS (
    SELECT DISTINCT root_package_key, child_ecosystem_code, child_package_name, child_version
    FROM fact_resolved_dependency_edge
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_resolved_dependency_edge)
),
active_child_vulns AS (
    SELECT DISTINCT
        p.ecosystem_code,
        p.package_name,
        b.affected_version,
        b.alias_cluster_id,
        v.severity_bucket
    FROM bridge_package_advisory b
    JOIN dim_package p ON b.package_key = p.package_key
    JOIN dim_vulnerability v ON b.vuln_key = v.vuln_key
    WHERE b.is_active_unwithdrawn = TRUE
      AND b.snapshot_date = (SELECT MAX(snapshot_date) FROM bridge_package_advisory)
)
SELECT
    le.child_ecosystem_code,
    le.child_package_name,
    le.child_version,
    COUNT(DISTINCT le.root_package_key) AS affected_root_count,
    COUNT(DISTINCT acv.alias_cluster_id) AS distinct_vuln_clusters,
    COUNT(DISTINCT acv.alias_cluster_id) FILTER (WHERE acv.severity_bucket IN ('CRITICAL', 'HIGH')) AS critical_high_clusters,
    STRING_AGG(DISTINCT rp.package_name, ', ' ORDER BY rp.package_name) AS affected_root_packages
FROM latest_edges le
JOIN dim_package rp ON le.root_package_key = rp.package_key AND rp.is_active_cohort = TRUE
JOIN active_child_vulns acv
  ON le.child_ecosystem_code = acv.ecosystem_code
 AND le.child_package_name = acv.package_name
 AND le.child_version = acv.affected_version
GROUP BY le.child_ecosystem_code, le.child_package_name, le.child_version
ORDER BY affected_root_count DESC, distinct_vuln_clusters DESC;
```

#### `Q25` — Zero-Dependency vs. Deep-Graph Portfolio Segmentation
- **Business Question:** What percentage of each ecosystem has zero runtime dependencies (`runtime_deps_count = 0`), and how does their risk score compare to high-fan-out packages (`transitive_dep_count_d2 >= 50`)?
- **Tables Required:** `dim_package`, `fact_dependency_graph_snapshot`, `fact_dependency_risk_snapshot`
- **Key SQL Constructs:** `CASE` tiering, `QUANTILE_CONT`, `COUNT(*)`.
- **Output Columns:** `ecosystem_code`, `graph_complexity_tier`, `package_count`, `median_direct_deps`, `median_transitive_d2`, `median_blast_subscore`, `median_composite_risk`
- **Expected Interpretation:** Contrasts zero-dependency anchors (`react`, `zod`, `prettier`, `lodash`, `tailwindcss`, `redux`, `numpy`, `ruff`) against deep-tree packages (`nuxt`, `jest`, `transformers`, `jupyterlab`).
- **Required Data Availability:** `T0`.

```sql
WITH latest_snap AS (
    SELECT MAX(snapshot_date) AS snap_dt FROM fact_dependency_risk_snapshot
)
SELECT
    p.ecosystem_code,
    CASE
        WHEN gs.direct_dep_count = 0 THEN '0_Zero_Dep'
        WHEN gs.transitive_dep_count_d2 < 20 THEN '1_Compact (1-19)'
        WHEN gs.transitive_dep_count_d2 < 50 THEN '2_Moderate (20-49)'
        ELSE '3_Heavy (>=50)'
    END AS graph_complexity_tier,
    COUNT(*) AS package_count,
    ROUND(QUANTILE_CONT(gs.direct_dep_count, 0.50), 1) AS median_direct_deps,
    ROUND(QUANTILE_CONT(gs.transitive_dep_count_d2, 0.50), 1) AS median_transitive_d2,
    ROUND(QUANTILE_CONT(rs.dependency_blast_subscore, 0.50), 2) AS median_blast_subscore,
    ROUND(QUANTILE_CONT(rs.composite_risk_score, 0.50), 2) AS median_composite_risk
FROM dim_package p
JOIN latest_snap ls ON TRUE
JOIN fact_dependency_graph_snapshot gs ON p.package_key = gs.package_key AND gs.snapshot_date = ls.snap_dt
JOIN fact_dependency_risk_snapshot rs ON p.package_key = rs.package_key AND rs.snapshot_date = ls.snap_dt
WHERE p.is_active_cohort = TRUE
GROUP BY 1, 2
ORDER BY p.ecosystem_code, graph_complexity_tier;
```

---

### Section F: Dependency Analysis (`:dependencies` vs `:requirements` & Fan-Out) (`Q26`–`Q30`)

#### `Q26` — Declared (`:requirements`) vs. Resolved (`:dependencies`) Divergence Audit
- **Business Question:** Where do declared dependencies (`fact_dependency_declaration`) diverge most sharply from resolved Linux/runtime dependency edges (`fact_resolved_dependency_edge`), and why (PyPI `extra ==` gating vs. npm `peerDependencies`/`devDependencies`)?
- **Tables Required:** `dim_package`, `fact_dependency_declaration`, `fact_resolved_dependency_edge`, `fact_dependency_graph_snapshot`
- **Key SQL Constructs:** Dual aggregation CTEs, `LEFT JOIN`, `FILTER (WHERE dependency_scope = 'extra')`.
- **Output Columns:** `ecosystem_code`, `package_name`, `target_version`, `declared_runtime`, `declared_extra_or_optional`, `declared_peer`, `resolved_direct_d1`, `resolved_transitive_d2`, `resolution_status`
- **Expected Interpretation:** Explains cases like `pypi:transformers` (`250` declared requirements mostly `extra == "..."` vs. `9`–`15` resolved default Linux edges) and `npm:vite` (`5` runtime vs. `12` peer dependencies).
- **Required Data Availability:** `T0`.

```sql
WITH latest_graph AS (
    SELECT * FROM fact_dependency_graph_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_dependency_graph_snapshot)
),
decl_counts AS (
    SELECT
        package_key,
        version,
        COUNT(*) FILTER (WHERE dependency_scope = 'runtime') AS declared_runtime,
        COUNT(*) FILTER (WHERE dependency_scope IN ('extra', 'optional')) AS declared_extra_or_optional,
        COUNT(*) FILTER (WHERE dependency_scope = 'peer') AS declared_peer
    FROM fact_dependency_declaration
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_dependency_declaration)
    GROUP BY package_key, version
)
SELECT
    p.ecosystem_code,
    p.package_name,
    lg.target_version,
    COALESCE(dc.declared_runtime, 0) AS declared_runtime,
    COALESCE(dc.declared_extra_or_optional, 0) AS declared_extra_or_optional,
    COALESCE(dc.declared_peer, 0) AS declared_peer,
    lg.direct_dep_count AS resolved_direct_d1,
    lg.transitive_dep_count_d2 AS resolved_transitive_d2,
    lg.resolution_status
FROM dim_package p
JOIN latest_graph lg ON p.package_key = lg.package_key
LEFT JOIN decl_counts dc ON lg.package_key = dc.package_key AND lg.target_version = dc.version
WHERE p.is_active_cohort = TRUE
ORDER BY ABS(COALESCE(dc.declared_runtime, 0) + COALESCE(dc.declared_extra_or_optional, 0) - lg.direct_dep_count) DESC;
```

#### `Q27` — `deps.dev` `:dependencies` 404 Freshness Lag Impact Tracker
- **Business Question:** Which packages' latest releases triggered `HTTP 404` on `deps.dev :dependencies` due to the ~3+ week resolution lag, and which fallback strategy (`RESOLVED_PRIOR_VERSION` vs `DECLARED_ONLY_FALLBACK`) was applied?
- **Tables Required:** `fact_dependency_graph_snapshot`, `dim_package`, `fact_package_snapshot`
- **Key SQL Constructs:** `FILTER`, `CASE`, lag-day distribution.
- **Output Columns:** `ecosystem_code`, `package_name`, `latest_version`, `days_since_version_published`, `deps_dev_http_status`, `resolution_status`, `prior_resolved_version`, `direct_dep_count`
- **Expected Interpretation:** Explicitly proves we never substitute `:requirements` silently or treat `404` as `0` dependencies (directly handling the post-`2026-11-10` `fastapi` pattern).
- **Required Data Availability:** `T0`.

```sql
WITH latest_graph AS (
    SELECT * FROM fact_dependency_graph_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_dependency_graph_snapshot)
)
SELECT
    p.ecosystem_code,
    p.package_name,
    lg.target_version AS latest_version,
    lg.days_since_version_published,
    lg.deps_dev_http_status,
    lg.resolution_status,
    lg.prior_resolved_version,
    lg.direct_dep_count
FROM latest_graph lg
JOIN dim_package p ON lg.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
  AND (lg.resolution_status <> 'RESOLVED_EXACT' OR lg.deps_dev_http_status = 404)
ORDER BY lg.days_since_version_published ASC NULLS LAST;
```

#### `Q28` — Dependency Amplification Factor (`transitive_d2 / direct_d1`) & Bundled Edges
- **Business Question:** Which packages have the highest transitive amplification factor (`transitive_dep_count_d2 / direct_dep_count`) and how many edges are bundled (`is_bundled = TRUE`)?
- **Tables Required:** `fact_dependency_graph_snapshot`, `fact_resolved_dependency_edge`, `dim_package`
- **Key SQL Constructs:** Conditional aggregation over `is_bundled`, amplification ratio with `NULLIF`.
- **Output Columns:** `ecosystem_code`, `package_name`, `direct_dep_count`, `transitive_dep_count_d2`, `amplification_ratio`, `bundled_edge_count`, `was_truncated_at_2500`
- **Expected Interpretation:** Highlights deep npm dependency trees (e.g., `jest@30.5.2` with 324 nodes / 643 edges, `nuxt`) vs. flat PyPI graphs and verifies no unbounded graph explosion past the `2,500`-node M3 cap.
- **Required Data Availability:** `T0`.

```sql
WITH latest_graph AS (
    SELECT * FROM fact_dependency_graph_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_dependency_graph_snapshot)
),
bundled_stats AS (
    SELECT
        root_package_key,
        COUNT(*) FILTER (WHERE is_bundled = TRUE) AS bundled_edge_count
    FROM fact_resolved_dependency_edge
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_resolved_dependency_edge)
    GROUP BY root_package_key
)
SELECT
    p.ecosystem_code,
    p.package_name,
    lg.direct_dep_count,
    lg.transitive_dep_count_d2,
    ROUND(lg.transitive_dep_count_d2 * 1.0 / NULLIF(lg.direct_dep_count, 0), 2) AS amplification_ratio,
    COALESCE(bs.bundled_edge_count, 0) AS bundled_edge_count,
    lg.was_truncated_at_2500
FROM latest_graph lg
JOIN dim_package p ON lg.package_key = p.package_key
LEFT JOIN bundled_stats bs ON lg.package_key = bs.root_package_key
WHERE p.is_active_cohort = TRUE
  AND lg.direct_dep_count > 0
ORDER BY amplification_ratio DESC, lg.transitive_dep_count_d2 DESC;
```

#### `Q29` — Forward Dependency Fan-Out Drift Detection
- **Business Question:** Across snapshots since `T0`, which packages added or removed direct or depth-2 transitive dependencies upon a new release or `deps.dev` re-resolution?
- **Tables Required:** `fact_dependency_graph_snapshot`, `dim_package`
- **Key SQL Constructs:** `LAG(direct_dep_count)`, `LAG(transitive_dep_count_d2)`, delta filtering.
- **Output Columns:** `ecosystem_code`, `package_name`, `snapshot_date`, `prev_version`, `target_version`, `delta_direct_deps`, `delta_transitive_d2`
- **Expected Interpretation:** Captures real-time dependency bloat or slimming (e.g., removing a heavy transitive dependency in a major bump). Forward-only from `T0`.
- **Required Data Availability:** `>= 7 snapshots` (meaningful across version changes).

```sql
WITH dep_hist AS (
    SELECT
        package_key,
        snapshot_date,
        target_version,
        direct_dep_count,
        transitive_dep_count_d2,
        LAG(target_version) OVER (PARTITION BY package_key ORDER BY snapshot_date) AS prev_version,
        LAG(direct_dep_count) OVER (PARTITION BY package_key ORDER BY snapshot_date) AS prev_direct,
        LAG(transitive_dep_count_d2) OVER (PARTITION BY package_key ORDER BY snapshot_date) AS prev_trans
    FROM fact_dependency_graph_snapshot
    WHERE resolution_status = 'RESOLVED_EXACT'
)
SELECT
    p.ecosystem_code,
    p.package_name,
    dh.snapshot_date,
    dh.prev_version,
    dh.target_version,
    dh.direct_dep_count - dh.prev_direct AS delta_direct_deps,
    dh.transitive_dep_count_d2 - dh.prev_trans AS delta_transitive_d2
FROM dep_hist dh
JOIN dim_package p ON dh.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
  AND dh.prev_direct IS NOT NULL
  AND (dh.direct_dep_count <> dh.prev_direct OR dh.transitive_dep_count_d2 <> dh.prev_trans)
ORDER BY dh.snapshot_date DESC, ABS(dh.transitive_dep_count_d2 - dh.prev_trans) DESC;
```

#### `Q30` — Cross-Package Overlap Matrix (Common Transitive Dependencies Within Category)
- **Business Question:** For pairs of competing packages in the same benchmark group (e.g., `jest` vs `vitest`, `fastapi` vs `flask`, `requests` vs `httpx`), how many depth<=2 dependencies do they share?
- **Tables Required:** `fact_resolved_dependency_edge`, `dim_package`, `dim_benchmark_group`
- **Key SQL Constructs:** Self-join on `(child_ecosystem_code, child_package_name)` within same `benchmark_group_key`, Jaccard similarity calculation.
- **Output Columns:** `benchmark_group_name`, `package_a`, `package_b`, `shared_deps`, `union_deps`, `jaccard_similarity`
- **Expected Interpretation:** Quantifies supply-chain overlap when comparing two candidate libraries (e.g., `fastapi` and `httpx` sharing `anyio`/`idna`/`sniffio`, or `jest` vs `vitest` divergence).
- **Required Data Availability:** `T0`.

```sql
WITH latest_deps AS (
    SELECT DISTINCT
        p.benchmark_group_key,
        p.package_key,
        p.package_name,
        e.child_package_name
    FROM fact_resolved_dependency_edge e
    JOIN dim_package p ON e.root_package_key = p.package_key
    WHERE p.is_active_cohort = TRUE
      AND e.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_resolved_dependency_edge)
),
dep_totals AS (
    SELECT package_key, COUNT(*) AS dep_cnt FROM latest_deps GROUP BY package_key
)
SELECT
    bg.benchmark_group_name,
    a.package_name AS package_a,
    b.package_name AS package_b,
    COUNT(*) AS shared_deps,
    (ta.dep_cnt + tb.dep_cnt - COUNT(*)) AS union_deps,
    ROUND(COUNT(*) * 1.0 / NULLIF(ta.dep_cnt + tb.dep_cnt - COUNT(*), 0), 3) AS jaccard_similarity
FROM latest_deps a
JOIN latest_deps b
  ON a.benchmark_group_key = b.benchmark_group_key
 AND a.package_key < b.package_key
 AND a.child_package_name = b.child_package_name
JOIN dim_benchmark_group bg ON a.benchmark_group_key = bg.benchmark_group_key
JOIN dep_totals ta ON a.package_key = ta.package_key
JOIN dep_totals tb ON b.package_key = tb.package_key
GROUP BY bg.benchmark_group_name, a.package_name, b.package_name, ta.dep_cnt, tb.dep_cnt
ORDER BY jaccard_similarity DESC;
```

---

### Section G: Vulnerability Exposure (Alias-Deduped OSV Clusters & Safe Upgrade Paths) (`Q31`–`Q35`)

#### `Q31` — Dimension A (Latest Version Active Exposure) vs. Dimension B (Historical Advisory Context)
- **Business Question:** Which packages have active, unwithdrawn OSV advisory clusters on their `latest_version` (Dimension A), vs. purely historical patched baggage (Dimension B)?
- **Tables Required:** `bridge_package_advisory`, `dim_vulnerability`, `dim_package`, `fact_package_snapshot`
- **Key SQL Constructs:** `COUNT(DISTINCT alias_cluster_id) FILTER (...)`, strict `withdrawn_at_utc IS NULL` guard, separation of `is_latest_version = TRUE` vs `FALSE`.
- **Output Columns:** `ecosystem_code`, `package_name`, `latest_version`, `dim_a_active_clusters_latest`, `dim_a_critical_high`, `dim_a_unknown_severity`, `dim_b_historical_clusters_all`, `max_cvss_latest`
- **Expected Interpretation:** Prevents patched packages like `django` (`162` historical clusters, `0` on latest `6.1.4`) from being penalized equally with packages having active latest-tag exposure (e.g., `nuxt@4.7.1` with `4` latest advisories).
- **Required Data Availability:** `T0`.

```sql
WITH latest_snap AS (
    SELECT MAX(snapshot_date) AS snap_dt FROM bridge_package_advisory
),
cluster_rollup AS (
    SELECT
        b.package_key,
        b.alias_cluster_id,
        MAX(CASE WHEN b.is_latest_version THEN 1 ELSE 0 END) AS hits_latest,
        MAX(CASE WHEN v.severity_bucket IN ('CRITICAL', 'HIGH') THEN 1 ELSE 0 END) AS is_crit_high,
        MAX(CASE WHEN v.severity_bucket = 'UNKNOWN' THEN 1 ELSE 0 END) AS is_unknown_sev,
        MAX(v.cvss_v3_score) AS cluster_max_cvss
    FROM bridge_package_advisory b
    JOIN dim_vulnerability v ON b.vuln_key = v.vuln_key
    JOIN latest_snap ls ON b.snapshot_date = ls.snap_dt
    WHERE b.is_active_unwithdrawn = TRUE
      AND v.withdrawn_at_utc IS NULL
    GROUP BY b.package_key, b.alias_cluster_id
)
SELECT
    p.ecosystem_code,
    p.package_name,
    ps.latest_version,
    COALESCE(COUNT(*) FILTER (WHERE cr.hits_latest = 1), 0) AS dim_a_active_clusters_latest,
    COALESCE(COUNT(*) FILTER (WHERE cr.hits_latest = 1 AND cr.is_crit_high = 1), 0) AS dim_a_critical_high,
    COALESCE(COUNT(*) FILTER (WHERE cr.hits_latest = 1 AND cr.is_unknown_sev = 1), 0) AS dim_a_unknown_severity,
    COALESCE(COUNT(*), 0) AS dim_b_historical_clusters_all,
    MAX(CASE WHEN cr.hits_latest = 1 THEN cr.cluster_max_cvss END) AS max_cvss_latest
FROM dim_package p
JOIN fact_package_snapshot ps ON p.package_key = ps.package_key
LEFT JOIN cluster_rollup cr ON p.package_key = cr.package_key
WHERE p.is_active_cohort = TRUE
  AND ps.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_package_snapshot)
GROUP BY p.ecosystem_code, p.package_name, ps.latest_version
ORDER BY dim_a_active_clusters_latest DESC, dim_b_historical_clusters_all DESC;
```

#### `Q32` — OSV Alias-Clustering Inflation Audit (Raw Records vs. Unique Clusters)
- **Business Question:** What is the exact raw-to-clustered deduplication inflation factor per package (catching the `2.00x` `GHSA-*`/`PYSEC-*` duplication on PyPI), and how many `PYSEC-*` severities were recovered from sibling `GHSA-*` records?
- **Tables Required:** `bridge_package_advisory`, `dim_vulnerability`, `dim_package`
- **Key SQL Constructs:** `COUNT(DISTINCT vuln_id)` vs `COUNT(DISTINCT alias_cluster_id)`, ratio `raw / cluster`.
- **Output Columns:** `ecosystem_code`, `package_name`, `raw_vuln_records`, `deduped_alias_clusters`, `inflation_factor`, `raw_missing_cvss_records`, `cluster_still_unknown_severity`
- **Expected Interpretation:** Verifies `django` (`324 -> 162`, `2.00x`) and `requests` (`16 -> 8`, `2.00x`) deduplication and ensures unrecovered `UNKNOWN` severity clusters are never coerced to `0` risk.
- **Required Data Availability:** `T0`.

```sql
WITH latest_bridge AS (
    SELECT DISTINCT b.package_key, b.vuln_key, b.alias_cluster_id
    FROM bridge_package_advisory b
    WHERE b.is_active_unwithdrawn = TRUE
      AND b.snapshot_date = (SELECT MAX(snapshot_date) FROM bridge_package_advisory)
),
cluster_sev AS (
    SELECT
        lb.package_key,
        lb.alias_cluster_id,
        MAX(v.cvss_v3_score) AS cluster_cvss
    FROM latest_bridge lb
    JOIN dim_vulnerability v ON lb.vuln_key = v.vuln_key
    GROUP BY lb.package_key, lb.alias_cluster_id
)
SELECT
    p.ecosystem_code,
    p.package_name,
    COUNT(DISTINCT lb.vuln_key) AS raw_vuln_records,
    COUNT(DISTINCT lb.alias_cluster_id) AS deduped_alias_clusters,
    ROUND(COUNT(DISTINCT lb.vuln_key) * 1.0 / NULLIF(COUNT(DISTINCT lb.alias_cluster_id), 0), 2) AS inflation_factor,
    COUNT(DISTINCT lb.vuln_key) FILTER (WHERE v.cvss_v3_score IS NULL) AS raw_missing_cvss_records,
    COUNT(DISTINCT cs.alias_cluster_id) FILTER (WHERE cs.cluster_cvss IS NULL) AS cluster_still_unknown_severity
FROM latest_bridge lb
JOIN dim_package p ON lb.package_key = p.package_key
JOIN dim_vulnerability v ON lb.vuln_key = v.vuln_key
JOIN cluster_sev cs ON lb.package_key = cs.package_key AND lb.alias_cluster_id = cs.alias_cluster_id
WHERE p.is_active_cohort = TRUE
GROUP BY p.ecosystem_code, p.package_name
HAVING COUNT(DISTINCT lb.vuln_key) > 0
ORDER BY inflation_factor DESC, raw_vuln_records DESC;
```

#### `Q33` — Safe Upgrade Path & Minimum Remediating Version Identification
- **Business Question:** For every package with active advisories on a tracked version (especially `latest_version` or recent releases), what is the minimum safe upgrade version (`fixed_version`) available, and are any `MAL-*` malicious advisories present?
- **Tables Required:** `bridge_package_advisory`, `dim_vulnerability`, `dim_package`, `fact_dependency_risk_snapshot`
- **Key SQL Constructs:** `BOOL_OR(v.is_malicious_package)`, `STRING_AGG(DISTINCT b.fixed_version)`, `COALESCE`.
- **Output Columns:** `ecosystem_code`, `package_name`, `affected_version`, `active_clusters`, `has_malicious_advisory`, `all_fixes_available`, `min_safe_upgrade_version`
- **Expected Interpretation:** Surfaces actionable remediation targets (e.g., if `nuxt@4.7.1` has 4 active advisories, lists available `fixed_version` or `'NO_FIX_PUBLISHED_YET'`), and elevates any `MAL-*` advisory immediately to `CRITICAL`.
- **Required Data Availability:** `T0`.

```sql
WITH latest_risk AS (
    SELECT package_key, min_safe_upgrade_version, has_malicious_advisory
    FROM fact_dependency_risk_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_dependency_risk_snapshot)
)
SELECT
    p.ecosystem_code,
    p.package_name,
    b.affected_version,
    COUNT(DISTINCT b.alias_cluster_id) AS active_clusters,
    BOOL_OR(v.is_malicious_package) AS has_malicious_advisory,
    BOOL_AND(b.has_fix_available) AS all_fixes_available,
    COALESCE(lr.min_safe_upgrade_version, STRING_AGG(DISTINCT b.fixed_version, ', '), 'NO_FIX_PUBLISHED_YET') AS min_safe_upgrade_version
FROM bridge_package_advisory b
JOIN dim_package p ON b.package_key = p.package_key
JOIN dim_vulnerability v ON b.vuln_key = v.vuln_key
LEFT JOIN latest_risk lr ON p.package_key = lr.package_key
WHERE p.is_active_cohort = TRUE
  AND b.is_latest_version = TRUE
  AND b.is_active_unwithdrawn = TRUE
  AND b.snapshot_date = (SELECT MAX(snapshot_date) FROM bridge_package_advisory)
GROUP BY p.ecosystem_code, p.package_name, b.affected_version, lr.min_safe_upgrade_version
ORDER BY has_malicious_advisory DESC, active_clusters DESC;
```

#### `Q34` — Historical Advisory Exposure Window Duration (`fixed_release - advisory_published`)
- **Business Question:** Historically, how quickly did maintainers publish patched releases after an OSV advisory was published (mean/median remediation lag in days)?
- **Tables Required:** `bridge_package_advisory`, `fact_package_release`, `dim_package`
- **Key SQL Constructs:** `JOIN` fixed version back to `fact_package_release.published_at_utc`, `DATE_DIFF('day', advisory_published_at_utc, fix_published_at)`, `QUANTILE_CONT`.
- **Output Columns:** `ecosystem_code`, `package_name`, `fixed_clusters_measured`, `median_remediation_days`, `p90_remediation_days`, `proactive_pre_disclosure_fixes`
- **Expected Interpretation:** Negative `remediation_days` means the maintainer shipped the fix *before* public OSV disclosure (proactive patching); positive values measure public exposure windows.
- **Required Data Availability:** `T0` (Category 1 OSV + Registry release timestamps).

```sql
WITH cluster_fixes AS (
    SELECT
        b.package_key,
        b.alias_cluster_id,
        MIN(b.advisory_published_at_utc) AS disclosed_at,
        MIN(r.published_at_utc) AS fix_published_at
    FROM bridge_package_advisory b
    JOIN fact_package_release r
      ON b.package_key = r.package_key
     AND b.fixed_version = r.version
    WHERE b.has_fix_available = TRUE
      AND b.is_active_unwithdrawn = TRUE
      AND b.snapshot_date = (SELECT MAX(snapshot_date) FROM bridge_package_advisory)
    GROUP BY b.package_key, b.alias_cluster_id
)
SELECT
    p.ecosystem_code,
    p.package_name,
    COUNT(*) AS fixed_clusters_measured,
    ROUND(QUANTILE_CONT(DATE_DIFF('day', cf.disclosed_at, cf.fix_published_at), 0.50), 1) AS median_remediation_days,
    ROUND(QUANTILE_CONT(DATE_DIFF('day', cf.disclosed_at, cf.fix_published_at), 0.90), 1) AS p90_remediation_days,
    COUNT(*) FILTER (WHERE cf.fix_published_at <= cf.disclosed_at) AS proactive_pre_disclosure_fixes
FROM cluster_fixes cf
JOIN dim_package p ON cf.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
GROUP BY p.ecosystem_code, p.package_name
HAVING COUNT(*) >= 2
ORDER BY median_remediation_days ASC;
```

#### `Q35` — `UNKNOWN` Severity Cluster Exposure Audit (No Silent Zero Coercion)
- **Business Question:** Which packages have active or recent vulnerability clusters whose severity remains `UNKNOWN` even after alias clustering across `GHSA`/`PYSEC`/`NVD`?
- **Tables Required:** `fact_dependency_risk_snapshot`, `dim_package`
- **Key SQL Constructs:** Filter on `unknown_severity_clusters_latest > 0` or `fact_package_snapshot.unknown_severity_cluster_count > 0`, explicit non-zero penalty audit.
- **Output Columns:** `ecosystem_code`, `package_name`, `latest_vuln_cluster_count`, `unknown_severity_cluster_count`, `security_risk_subscore`, `risk_tier`
- **Expected Interpretation:** Ensures `UNKNOWN` severity never collapses to `0` risk (each `UNKNOWN` cluster receives the conservative baseline `MEDIUM`-equivalent penalty in the deterministic security subscore).
- **Required Data Availability:** `T0`.

```sql
WITH latest_snap AS (
    SELECT MAX(snapshot_date) AS snap_dt FROM fact_package_snapshot
)
SELECT
    p.ecosystem_code,
    p.package_name,
    ps.latest_vuln_cluster_count,
    ps.unknown_severity_cluster_count,
    ROUND(rs.security_risk_subscore, 2) AS security_risk_subscore,
    rs.risk_tier
FROM dim_package p
JOIN latest_snap ls ON TRUE
JOIN fact_package_snapshot ps ON p.package_key = ps.package_key AND ps.snapshot_date = ls.snap_dt
JOIN fact_dependency_risk_snapshot rs ON p.package_key = rs.package_key AND rs.snapshot_date = ls.snap_dt
WHERE p.is_active_cohort = TRUE
  AND ps.unknown_severity_cluster_count > 0
ORDER BY ps.unknown_severity_cluster_count DESC, rs.security_risk_subscore DESC;
```

---

### Section H: Cross-Ecosystem Comparison (Normalized Percentiles Only) (`Q36`–`Q39`)

#### `Q36` — Normalized Cross-Ecosystem Benchmark Head-to-Head (npm vs. PyPI)
- **Business Question:** How do npm and PyPI packages compare within shared cross-ecosystem benchmark groups (e.g., Web Frameworks, Linters/Formatters, Testing Frameworks, HTTP Clients, ORMs) using normalized within-ecosystem percentiles?
- **Tables Required:** `fact_benchmark_ranking_snapshot`, `dim_benchmark_group`, `dim_package`
- **Key SQL Constructs:** `WHERE comparison_scope = 'CROSS_ECOSYSTEM'`, percentile scaling (`0..100`), `RANK() OVER`.
- **Output Columns:** `benchmark_group_name`, `ecosystem_code`, `package_name`, `adoption_pct_in_eco`, `stars_pct_in_eco`, `health_score`, `composite_risk_score`, `rank_in_group`
- **Expected Interpretation:** Compares e.g. `fastapi`/`django`/`flask` vs. `express`/`fastify`/`@nestjs/core`, or `ruff`/`black` vs. `eslint`/`prettier`, strictly via normalized within-ecosystem percentiles—never raw download sums.
- **Required Data Availability:** `T0`.

```sql
WITH latest_bench AS (
    SELECT * FROM fact_benchmark_ranking_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_benchmark_ranking_snapshot)
)
SELECT
    bg.benchmark_group_name,
    lb.ecosystem_code,
    p.package_name,
    ROUND(lb.adoption_percentile_in_eco * 100, 1) AS adoption_pct_in_eco,
    ROUND(lb.stars_percentile_in_eco * 100, 1) AS stars_pct_in_eco,
    ROUND(lb.health_score, 2) AS health_score,
    ROUND(lb.composite_risk_score, 2) AS composite_risk_score,
    lb.rank_in_group
FROM latest_bench lb
JOIN dim_benchmark_group bg ON lb.benchmark_group_key = bg.benchmark_group_key
JOIN dim_package p ON lb.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
  AND bg.comparison_scope = 'CROSS_ECOSYSTEM'
ORDER BY bg.benchmark_group_name, lb.rank_in_group;
```

#### `Q37` — Ecosystem-Level Structural Risk & Health Distribution Comparison
- **Business Question:** Across the 24 npm vs. 24 PyPI cohorts, how do the distributions (median, IQR, P90) of health score, composite risk, dependency fan-out, and release frequency compare?
- **Tables Required:** `dim_ecosystem`, `dim_package`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `fact_package_snapshot`
- **Key SQL Constructs:** `QUANTILE_CONT(..., 0.25/0.50/0.75/0.90)`, `IQR = P75 - P25`, `GROUP BY ecosystem_code`.
- **Output Columns:** `ecosystem_code`, `download_history_window_days`, `median_health`, `iqr_health`, `median_risk`, `p90_risk`, `median_transitive_d2`, `p90_transitive_d2`
- **Expected Interpretation:** Highlights structural ecosystem traits (e.g., npm higher transitive dependency fan-out vs. PyPI higher yanked-release prevalence) alongside explicit `180d` vs `540d` window metadata.
- **Required Data Availability:** `T0`.

```sql
WITH latest_snap AS (
    SELECT MAX(snapshot_date) AS snap_dt FROM fact_ecosystem_health_snapshot
)
SELECT
    e.ecosystem_code,
    e.download_history_window_days,
    ROUND(QUANTILE_CONT(hs.ecosystem_health_score, 0.50), 2) AS median_health,
    ROUND(QUANTILE_CONT(hs.ecosystem_health_score, 0.75) - QUANTILE_CONT(hs.ecosystem_health_score, 0.25), 2) AS iqr_health,
    ROUND(QUANTILE_CONT(rs.composite_risk_score, 0.50), 2) AS median_risk,
    ROUND(QUANTILE_CONT(rs.composite_risk_score, 0.90), 2) AS p90_risk,
    ROUND(QUANTILE_CONT(rs.transitive_dep_count_d2, 0.50), 1) AS median_transitive_d2,
    ROUND(QUANTILE_CONT(rs.transitive_dep_count_d2, 0.90), 1) AS p90_transitive_d2
FROM dim_package p
JOIN dim_ecosystem e ON p.ecosystem_key = e.ecosystem_key
JOIN latest_snap ls ON TRUE
JOIN fact_ecosystem_health_snapshot hs ON p.package_key = hs.package_key AND hs.snapshot_date = ls.snap_dt
JOIN fact_dependency_risk_snapshot rs ON p.package_key = rs.package_key AND rs.snapshot_date = ls.snap_dt
WHERE p.is_active_cohort = TRUE
GROUP BY e.ecosystem_code, e.download_history_window_days
ORDER BY e.ecosystem_code;
```

#### `Q38` — Within-Ecosystem Spearman Rank Correlation: Adoption vs. Stars vs. Risk
- **Business Question:** Within each ecosystem separately, how strongly do 30-day downloads, GitHub stars, ecosystem health, and composite risk correlate monotonically (Spearman $\rho$)?
- **Tables Required:** `fact_adoption_metrics_daily`, `fact_repository_snapshot`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `dim_package`
- **Key SQL Constructs:** `RANK() OVER (PARTITION BY ecosystem_code ...)` paired with DuckDB `CORR(rank_x, rank_y)` to compute exact Spearman $\rho$ in SQL!
- **Output Columns:** `ecosystem_code`, `n_pairs`, `spearman_dl_vs_stars`, `spearman_dl_vs_health`, `spearman_deps_vs_risk`, `spearman_stars_vs_risk`
- **Expected Interpretation:** Tests whether high-star repos always match high-download packages (noting monorepo distortion and CI-automated downloads like `zod`/`requests`/`pytest`). Never pools npm and PyPI raw downloads into one correlation.
- **Required Data Availability:** `T0`.

```sql
WITH joined AS (
    SELECT
        p.ecosystem_code,
        p.package_key,
        a.downloads_30d_rolling,
        r.stars_count,
        h.ecosystem_health_score,
        rk.transitive_dep_count_d2,
        rk.composite_risk_score
    FROM dim_package p
    JOIN fact_adoption_metrics_daily a ON p.package_key = a.package_key
    JOIN fact_repository_snapshot r ON p.repo_key = r.repo_key
    JOIN fact_ecosystem_health_snapshot h ON p.package_key = h.package_key
    JOIN fact_dependency_risk_snapshot rk ON p.package_key = rk.package_key
    WHERE p.is_active_cohort = TRUE
      AND a.metric_date = (SELECT MAX(metric_date) FROM fact_adoption_metrics_daily)
      AND r.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_repository_snapshot)
      AND h.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_ecosystem_health_snapshot)
      AND rk.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_dependency_risk_snapshot)
),
ranks AS (
    SELECT
        ecosystem_code,
        RANK() OVER (PARTITION BY ecosystem_code ORDER BY downloads_30d_rolling) AS r_dl,
        RANK() OVER (PARTITION BY ecosystem_code ORDER BY stars_count) AS r_stars,
        RANK() OVER (PARTITION BY ecosystem_code ORDER BY ecosystem_health_score) AS r_health,
        RANK() OVER (PARTITION BY ecosystem_code ORDER BY transitive_dep_count_d2) AS r_deps,
        RANK() OVER (PARTITION BY ecosystem_code ORDER BY composite_risk_score) AS r_risk
    FROM joined
)
SELECT
    ecosystem_code,
    COUNT(*) AS n_pairs,
    ROUND(CORR(r_dl, r_stars), 4) AS spearman_dl_vs_stars,
    ROUND(CORR(r_dl, r_health), 4) AS spearman_dl_vs_health,
    ROUND(CORR(r_deps, r_risk), 4) AS spearman_deps_vs_risk,
    ROUND(CORR(r_stars, r_risk), 4) AS spearman_stars_vs_risk
FROM ranks
GROUP BY ecosystem_code
ORDER BY ecosystem_code;
```

#### `Q39` — Normalized Cross-Ecosystem Top-10 Overall Radar Leaders
- **Business Question:** Using ecosystem-neutral normalized scores (`ecosystem_health_score`, `100 - composite_risk_score`, `adoption_percentile_in_eco`), which 10 packages achieve the highest overall balanced standing across both ecosystems?
- **Tables Required:** `fact_benchmark_ranking_snapshot`, `dim_package`, `dim_technology_category`
- **Key SQL Constructs:** Composite dimensionless index over `[0, 100]` scales, `QUALIFY` or `LIMIT 10`.
- **Output Columns:** `overall_rank`, `ecosystem_code`, `package_name`, `category_name`, `adoption_pct`, `health_score`, `safety_score`, `radar_overall_index`
- **Expected Interpretation:** Ensures fair 50/50 cross-ecosystem representation on the `Executive Summary` leaderboard.
- **Required Data Availability:** `T0`.

```sql
WITH latest_bench AS (
    SELECT * FROM fact_benchmark_ranking_snapshot
    WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM fact_benchmark_ranking_snapshot)
)
SELECT
    ROW_NUMBER() OVER (ORDER BY (0.40 * lb.health_score + 0.40 * (100.0 - lb.composite_risk_score) + 0.20 * (lb.adoption_percentile_in_eco * 100.0)) DESC) AS overall_rank,
    lb.ecosystem_code,
    p.package_name,
    c.category_name,
    ROUND(lb.adoption_percentile_in_eco * 100.0, 1) AS adoption_pct,
    ROUND(lb.health_score, 2) AS health_score,
    ROUND(100.0 - lb.composite_risk_score, 2) AS safety_score,
    ROUND(0.40 * lb.health_score + 0.40 * (100.0 - lb.composite_risk_score) + 0.20 * (lb.adoption_percentile_in_eco * 100.0), 2) AS radar_overall_index
FROM latest_bench lb
JOIN dim_package p ON lb.package_key = p.package_key
JOIN dim_technology_category c ON p.category_key = c.category_key
WHERE p.is_active_cohort = TRUE
ORDER BY overall_rank
LIMIT 10;
```

---

### Section I: Data Quality, Freshness, & Completeness (`Q40`–`Q44`)

#### `Q40` — Pipeline Run Health & GitHub `GITHUB_TOKEN` Rate-Limit Audit
- **Business Question:** What is the recent execution status, runtime duration, record throughput, and remaining GitHub API quota across scheduled ingestion runs?
- **Tables Required:** `dim_ingestion_run`, `fact_data_quality_result`
- **Key SQL Constructs:** `DATE_DIFF('second', started_at_utc, finished_at_utc)`, `COUNT(*) FILTER (WHERE status = 'FAIL')`, `LEFT JOIN`.
- **Output Columns:** `run_id`, `snapshot_date`, `trigger_type`, `status`, `duration_sec`, `records_fetched`, `github_rate_limit_remaining`, `dq_fail_count`, `dq_warn_count`
- **Expected Interpretation:** Verifies `GITHUB_TOKEN` (`1,000 req/hr`) remains healthy in CI and tracks any partial runs or `403`/`429` throttling events.
- **Required Data Availability:** `T0`.

```sql
SELECT
    ir.run_id,
    ir.snapshot_date,
    ir.trigger_type,
    ir.status,
    DATE_DIFF('second', ir.started_at_utc, ir.finished_at_utc) AS duration_sec,
    ir.records_fetched,
    ir.github_rate_limit_remaining,
    COUNT(dq.dq_result_key) FILTER (WHERE dq.status = 'FAIL') AS dq_fail_count,
    COUNT(dq.dq_result_key) FILTER (WHERE dq.status = 'WARN') AS dq_warn_count
FROM dim_ingestion_run ir
LEFT JOIN fact_data_quality_result dq ON ir.run_id = dq.run_id
GROUP BY 1, 2, 3, 4, 5, 6, 7
ORDER BY ir.snapshot_date DESC, ir.started_at_utc DESC
LIMIT 30;
```

#### `Q41` — Package Freshness, Stale Carry-Forward & Missing Metadata Matrix
- **Business Question:** Which packages currently have `STALE` or `MISSING` states, consecutive `304`/carry-forward runs, or missing GitHub / OpenSSF Scorecard data?
- **Tables Required:** `fact_package_snapshot`, `fact_repository_snapshot`, `dim_package`
- **Key SQL Constructs:** Boolean/state matrix, `COALESCE`, `CASE` root-cause classification.
- **Output Columns:** `ecosystem_code`, `package_name`, `freshness_state`, `carried_forward_count`, `repo_http_status`, `scorecard_age_days`, `dependency_lag_fallback_flag`, `dq_attention_reason`
- **Expected Interpretation:** Feeds the `Data Quality` Excel tab so analysts never mistake stale carry-forwards or unverified GitHub responses for live failures.
- **Required Data Availability:** `T0`.

```sql
WITH latest_snap AS (
    SELECT MAX(snapshot_date) AS snap_dt FROM fact_package_snapshot
)
SELECT
    p.ecosystem_code,
    p.package_name,
    ps.freshness_state,
    ps.carried_forward_count,
    COALESCE(rs.http_status, -1) AS repo_http_status,
    rs.scorecard_age_days,
    dr.dependency_lag_fallback_flag,
    CASE
        WHEN ps.freshness_state = 'MISSING' THEN 'UPSTREAM_MISSING'
        WHEN rs.http_status IN (403, 429, -1) THEN 'GITHUB_RATE_OR_UNVERIFIED'
        WHEN dr.dependency_lag_fallback_flag THEN 'DEPS_DEV_404_LAG_FALLBACK'
        WHEN rs.scorecard_age_days > 100 THEN 'SCORECARD_STALE_GT_100D'
        WHEN ps.freshness_state = 'STALE' THEN 'CARRIED_FORWARD_STALE'
        ELSE 'OK'
    END AS dq_attention_reason
FROM dim_package p
JOIN latest_snap ls ON TRUE
JOIN fact_package_snapshot ps ON p.package_key = ps.package_key AND ps.snapshot_date = ls.snap_dt
LEFT JOIN fact_repository_snapshot rs ON p.repo_key = rs.repo_key AND rs.snapshot_date = ls.snap_dt
LEFT JOIN fact_dependency_risk_snapshot dr ON p.package_key = dr.package_key AND dr.snapshot_date = ls.snap_dt
WHERE p.is_active_cohort = TRUE
ORDER BY (dq_attention_reason = 'OK') ASC, ps.carried_forward_count DESC, p.ecosystem_code, p.package_name;
```

#### `Q42` — Canary / RC Release & Outlier Bloat Detection (IQR / MAD SQL Check)
- **Business Question:** Which packages violate robust MAD/IQR release-count or prerelease-as-latest checks (catching `prisma` `9,458` releases + `8.0.0-rc.40` as `latest`, `playwright` `5,807` releases, `polars` `67` yanked)?
- **Tables Required:** `fact_package_snapshot`, `dim_package`
- **Key SQL Constructs:** `QUANTILE_CONT(..., 0.50)` for median and MAD (`MEDIAN(|x - median(x)|)`), modified Z-score `0.6745 * (x - median) / MAD`.
- **Output Columns:** `ecosystem_code`, `package_name`, `latest_version`, `is_latest_prerelease`, `total_release_count`, `yanked_release_count`, `mad_z_score_releases`, `outlier_flag`
- **Expected Interpretation:** Robust MAD catches extreme release bloat without being distorted by `prisma` (`9,458`) or `playwright` (`5,807`) inflating the standard deviation.
- **Required Data Availability:** `T0`.

```sql
WITH latest_pkg AS (
    SELECT p.ecosystem_code, p.package_name, ps.latest_version, ps.is_latest_prerelease,
           ps.total_release_count, ps.yanked_release_count
    FROM fact_package_snapshot ps
    JOIN dim_package p ON ps.package_key = p.package_key
    WHERE p.is_active_cohort = TRUE
      AND ps.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_package_snapshot)
),
eco_med AS (
    SELECT ecosystem_code, QUANTILE_CONT(total_release_count, 0.50) AS med_rel
    FROM latest_pkg
    GROUP BY ecosystem_code
),
eco_mad AS (
    SELECT lp.ecosystem_code, em.med_rel,
           QUANTILE_CONT(ABS(lp.total_release_count - em.med_rel), 0.50) AS mad_rel
    FROM latest_pkg lp
    JOIN eco_med em ON lp.ecosystem_code = em.ecosystem_code
    GROUP BY lp.ecosystem_code, em.med_rel
)
SELECT
    lp.ecosystem_code,
    lp.package_name,
    lp.latest_version,
    lp.is_latest_prerelease,
    lp.total_release_count,
    lp.yanked_release_count,
    ROUND(0.6745 * (lp.total_release_count - m.med_rel) / NULLIF(m.mad_rel, 0), 2) AS mad_z_score_releases,
    CASE
        WHEN lp.is_latest_prerelease THEN 'PRERELEASE_TAGGED_LATEST'
        WHEN 0.6745 * (lp.total_release_count - m.med_rel) / NULLIF(m.mad_rel, 0) > 3.5 THEN 'HIGH_RELEASE_BLOAT_OUTLIER'
        WHEN lp.yanked_release_count >= 10 THEN 'HIGH_YANK_OUTLIER'
        ELSE 'NORMAL'
    END AS outlier_flag
FROM latest_pkg lp
JOIN eco_mad m ON lp.ecosystem_code = m.ecosystem_code
ORDER BY mad_z_score_releases DESC;
```

#### `Q43` — Source-Level Data Quality Rule Pass-Rate Summary
- **Business Question:** By upstream `data_source` (`github_rest`, `deps_dev_v3`, `osv_v1`, `npm_registry`, `npm_downloads`, `pypi_json`, `pypi_simple`, `pypistats`), what are the `PASS`, `WARN`, and `FAIL` rates over the latest snapshot?
- **Tables Required:** `fact_data_quality_result`, `dim_data_source`
- **Key SQL Constructs:** `GROUP BY`, conditional counts, pass-rate percentage.
- **Output Columns:** `source_code`, `attribution_license`, `total_checks`, `pass_count`, `warn_count`, `fail_count`, `pass_rate_pct`
- **Expected Interpretation:** Pinpoints exactly which upstream API is degrading completeness or throwing `404`/`429` without masking failures behind overall averages.
- **Required Data Availability:** `T0`.

```sql
SELECT
    ds.source_code,
    ds.attribution_license,
    COUNT(*) AS total_checks,
    COUNT(*) FILTER (WHERE dq.status = 'PASS') AS pass_count,
    COUNT(*) FILTER (WHERE dq.status = 'WARN') AS warn_count,
    COUNT(*) FILTER (WHERE dq.status = 'FAIL') AS fail_count,
    ROUND(100.0 * COUNT(*) FILTER (WHERE dq.status = 'PASS') / NULLIF(COUNT(*), 0), 2) AS pass_rate_pct
FROM fact_data_quality_result dq
JOIN dim_data_source ds ON dq.data_source_key = ds.data_source_key
WHERE dq.snapshot_date = (SELECT MAX(snapshot_date) FROM fact_data_quality_result)
GROUP BY ds.source_code, ds.attribution_license
ORDER BY fail_count DESC, warn_count DESC, ds.source_code;
```

#### `Q44` — Download Gap & Imputation Audit (`pypistats` vs `npm` Continuity)
- **Business Question:** Are there missing calendar dates or upstream lag gaps in daily download series across the last 30 days, and how many days per package are flagged `is_imputed_or_lag_gap = TRUE`?
- **Tables Required:** `fact_adoption_metrics_daily`, `dim_package`
- **Key SQL Constructs:** `COUNT(*)`, `COUNT(*) FILTER (WHERE is_imputed_or_lag_gap)`, `MAX(metric_date)` lag check against `CURRENT_DATE`.
- **Output Columns:** `ecosystem_code`, `package_name`, `days_observed_30d`, `lag_gap_days`, `latest_metric_date`, `reporting_lag_days`
- **Expected Interpretation:** Verifies npm's known `1–3` day reporting lag and catches any `pypistats.org` outage gaps cleanly.
- **Required Data Availability:** `T0` (180d Category 1 backfill).

```sql
SELECT
    a.ecosystem_code,
    p.package_name,
    COUNT(*) AS days_observed_30d,
    COUNT(*) FILTER (WHERE a.is_imputed_or_lag_gap = TRUE) AS lag_gap_days,
    MAX(a.metric_date) AS latest_metric_date,
    DATE_DIFF('day', MAX(a.metric_date), CURRENT_DATE) AS reporting_lag_days
FROM fact_adoption_metrics_daily a
JOIN dim_package p ON a.package_key = p.package_key
WHERE p.is_active_cohort = TRUE
  AND a.metric_date >= CURRENT_DATE - INTERVAL '30 days'
GROUP BY a.ecosystem_code, p.package_name
HAVING COUNT(*) < 28 OR COUNT(*) FILTER (WHERE a.is_imputed_or_lag_gap = TRUE) > 0
ORDER BY reporting_lag_days DESC, days_observed_30d ASC;
```

---

## 4. Advanced Exploratory Data Analysis (EDA) Plan

All EDA procedures execute inside DuckDB `v2.0.x` (capped at `1GB` RAM / `4` threads) and pure Python `3.12`/`3.13` stdlib + `pyarrow` — requiring **zero `scipy`, zero `scikit-learn`, and zero AI/LLM calls**.

### 4.1 Data Profiling & Cardinality Verification
- **Scope:** Profile all 48 active packages + 3 excluded placeholder controls across every Gold/Silver column at `T0` and weekly thereafter.
- **Metrics Computed:** `row_count`, `null_count`, `null_pct`, `distinct_count`, `min`, `P05`, `P25`, `P50` (median), `P75`, `P95`, `max`, `mean`, `stddev`.
- **Invariants Checked:**
  - `dim_package` active count = `48` (`24` npm + `24` PyPI); excluded count = `3`.
  - `fact_package_snapshot` cardinality = `48` rows per `snapshot_date`.
  - All scores bounded cleanly in `[0.0, 100.0]`; all weights in `dim_selection_scenario` sum to `1.000000`.

### 4.2 Missingness Matrix (Structural vs. Transient)
Track missingness explicitly by cause rather than filling with `0`:

| Domain / Field | Expected Missingness Pattern (Phase 1 Grounded) | Handling & Analytical Rule |
|---|---|---|
| **GitHub Repo Live Payloads** | `0%` expected under CI `GITHUB_TOKEN`; up to `100%` if run locally during `0/60` IP exhaustion (`Not verified` in Phase 1). | Tag `http_status = 403/429`; carry forward last valid snapshot (`is_carried_forward = TRUE`) up to 7 days before marking `STALE`. |
| **OpenSSF Scorecard (`openssf_scorecard_overall`)** | Missing or `> 100` days stale on a subset of repos via `deps.dev /v3/projects/{id}`. | Store `NULL` + `scorecard_age_days`; redistribute Scorecard sub-weight proportionally across observed maintenance signals (never impute `0`). |
| **deps.dev `:dependencies` (`HTTP 404`)** | `100%` `404` for releases published within the ~3+ week lag window (verified post-`2026-11-10`). | Flag `RESOLVED_PRIOR_VERSION` or `DECLARED_ONLY_FALLBACK`; never coerce `404` to `0` dependencies. |
| **PyPI `info.license`** | `NULL` on `15/24` PEP 639 packages (`info.license_expression` populated instead); classifier-only on `seaborn`; full license text on `scipy`, `polars`, `matplotlib`, `jupyterlab`. | Deterministic 4-tier normalizer (`license_expression -> short license string -> Trove classifier -> unknown`). |
| **OSV `cvss_v3_score` / `severity`** | `31.3%–39.2%` missing on raw `PYSEC-*` records (`requests`, `django`). | Recover via `alias_cluster_id` sibling `GHSA-*`; remaining unrecovered clusters retain `severity_bucket = 'UNKNOWN'` (never `0` risk). |
| **PyPI Downloads `info.downloads`** | `100%` hardcoded `-1` in PyPI JSON API. | Strictly **rejected**; sourced exclusively from `pypistats.org` (`180d` max window). |

### 4.3 Duplicate Detection & Deduplication Verification
1. **OSV.dev Connected-Component Alias Clustering:** Construct an undirected graph over `(vuln_id, aliases[])` and extract connected components (`alias_cluster_id`) via deterministic Python BFS/Union-Find before writing Silver `dim_vulnerability`. Verify via SQL `Q32` (`raw_vuln_records / deduped_alias_clusters`), confirming `2.00x` collapse on PyPI (`django` `324 -> 162`, `requests` `16 -> 8`).
2. **Content-Addressable Payload Deduplication:** Check `COUNT(*) vs COUNT(DISTINCT payload_sha256)` in Bronze/Silver to ensure repeated `304 Not Modified` or unchanged packuments do not multiply-count events.
3. **Repository Deduplication:** Verify `dim_repository` has unique `github_owner_repo` keys (`COUNT(*) == COUNT(DISTINCT github_owner_repo)`) even when multiple monorepo packages map to one repo.

### 4.4 Distribution Skewness & Heavy-Tail Diagnostics
- **Observed Skewness:** Registry adoption metrics span **2–3 orders of magnitude** within each ecosystem (e.g., npm 30d downloads range from `nuxt` `15.09M` to `zod` `1.98B`; PyPI ranges from `tensorflow` `10.35M` to `requests` `1.49B`). Release counts span `36` (`seaborn`) to `9,458` (`prisma`).
- **DuckDB Skewness Check:** Compute Bowley quartile skewness $S_B = \frac{Q_3 + Q_1 - 2 Q_2}{Q_3 - Q_1}$ and sample Fisher-Pearson skewness on raw vs. $\log_{10}(x + 1)$ values.
- **Architectural Consequence:** Never compute z-scores or min-max scaling on raw downloads/stars/releases; use **within-ecosystem `PERCENT_RANK()`** or **$\log_{10}(x+1)$** for scoring and scatter visualizations.

### 4.5 Time-Series Decomposition & Seasonality Caveats
- **Window Asymmetry (`180d` vs. `18mo`):** Any cross-ecosystem trend analysis **must** clip npm (`548d`) to the exact `180d` overlap window of `pypistats.org`. The `18mo` analysis (`Q16`) is strictly labeled **npm-only**.
- **Weekly CI/CD Periodicity:** Both npm and PyPI daily downloads exhibit strong 7-day seasonality (Monday–Friday CI build traffic vs. 30%–50% weekend dips). Use **7-day rolling averages (`ma_7d`)** and **28-day / 30-day rolling sums** (`Q11`, `Q12`) rather than day-over-day diffs, and verify weekday vs. weekend ratios in EDA.
- **No Pre-`T0` Time-Series Decomposition on Category 3:** Stars, open issues, and composite risk scores begin strictly at `T0`. Seasonality/trend decomposition on these metrics activates only after `>= 30`–`90` snapshots.

### 4.6 Rank Correlations (Spearman $\rho$)
- Computed natively in DuckDB via `CORR(RANK() OVER (...), RANK() OVER (...))` (`Q38`).
- **Permitted Pairs (Within-Ecosystem Only, $n=24$ per ecosystem):**
  - `downloads_30d_rolling` vs. `stars_count` (tests popularity alignment vs. CI-heavy utility packages like `zod`/`requests`).
  - `transitive_dep_count_d2` vs. `composite_risk_score` (verifies structural monotonicity of blast-radius weighting).
  - `releases_last_90d` vs. `yanked_release_ratio` (PyPI quality check).
- **Prohibited Correlation:** Computing Pearson or Spearman correlation across pooled raw `npm + PyPI` downloads (mixes ecosystems with incompatible download counting semantics).

### 4.7 Outlier Detection (Tukey IQR & Robust MAD)
Because heavy tails distort mean/stddev, use both **Tukey Fences** ($> Q_3 + 1.5 \cdot \text{IQR}$) and **Modified Z-Score via MAD** ($|0.6745(x - \tilde{x}) / \text{MAD}| > 3.5$, implemented in `Q42`):
- **Known Grounded Outliers to Flag & Preserve (Not Drop):**
  - `npm:prisma`: `9,458` releases (`42.23 MiB` packument), `8.0.0-rc.40` tagged as `latest` (`PRERELEASE_TAGGED_LATEST`).
  - `npm:playwright`: `5,807` releases (`16.3 MiB`), `next`: `4,071` (`30.2 MiB`), `typescript`: `3,903` (`15.3 MiB`).
  - `pypi:polars`: `67/435` (`15.4%`) yanked releases (`HIGH_YANK_OUTLIER`).
  - `pypi:transformers`: `250` declared requirements (`extra ==` gated) vs. `9`–`15` default Linux resolved deps (`DEPENDENCY_EXTRA_DIVERGENCE`).

### 4.8 Cohort Behavior & Concentration (Gini / HHI)
- **Age Cohorts (`Q17`, `Q20`), Category Cohorts (`Q18`), Yank Cohorts (`Q19`), and Monorepo Cohorts (`Q03`):** Compare medians and IQRs across cohorts.
- **Concentration (`Q21`–`Q24`):** Compute portfolio HHI and Gini (`Q23`), top-1/top-3 contributor commit shares (`Q21`), and shared depth-2 dependency penetration (`Q22`) to detect hidden single points of failure.

### 4.9 Data Drift & Freshness Monitoring
On every scheduled CI run (`T1 ... Tn`), execute automated drift assertions stored in `fact_data_quality_result`:
1. **Volume Drift Alert:** Flag `WARN` if any package's `downloads_30d_rolling` shifts $> \pm 40\%$ week-over-week or `stars_count` drops $> 5\%$ (potential API truncation or repo rename/redirect like `facebook/react -> react/react`).
2. **Dependency Lag SLA Check:** Track `MAX(days_since_version_published)` among `LAG_404_*` packages (`Q27`); alert if `deps.dev` lag exceeds `45` days.
3. **Carry-Forward Staleness SLA:** Alert `WARN` at `carried_forward_count >= 3` days and `FAIL`/`MISSING` at `>= 7` days (`Q41`).
4. **Schema Drift Check:** Validate upstream JSON keys against Pydantic contracts before Silver promotion; quarantine unexpected type breaks without aborting healthy packages.
