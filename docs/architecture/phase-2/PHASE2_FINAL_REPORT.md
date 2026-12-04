# OpenSource Radar — Phase 2: Architecture Design & Technical Contracts Final Report

**Project:** OpenSource Radar — Technology Portfolio, Adoption & Dependency Risk Intelligence Platform  
**Phase:** Phase 2 — Architecture Design & Technical Contracts (Specification Only; Zero Application Code)  
**Date (UTC):** `2026-12-04`  
**Repository:** `https://github.com/sushantydv01/OpenSource_Radar` (branch `main`, Phase 1 baseline `28cbae9`)  
**Seed Universe:** `48` Validated Packages (`24 npm` + `24 PyPI`, with `@angular/core`, `@nestjs/core`, `torch` replacing `angular`, `nestjs`, `pytorch`)

---

## 1. Executive Summary

Phase 2 translates the verified Phase 1 empirical research into a complete, non-contradictory software, data, analytical, Excel, frontend/API, deployment, and quality-engineering blueprint across **12 durable architecture specifications** and **14 formal Architecture Decision Records (ADRs)** under `docs/architecture/phase-2/`.

The design satisfies every non-negotiable constraint:
- **Zero AI / Zero Paid APIs / Zero Personal PATs:** 100% deterministic analytics and public unauthenticated endpoints (`deps.dev`, `OSV.dev`, `npm`, `PyPI` Simple/JSON, `pypistats.org`), plus GitHub Actions' ephemeral `GITHUB_TOKEN` (`1,000 req/hr` per repo).
- **24/7 Public Demo Without Developer Laptop:** GitHub Actions executes daily/weekly collection, DuckDB/Parquet transformations, LibreOffice-validated Excel generation, and static JSON mart exports (`153` files, each `< 1 MiB`), deploying a static Next.js (`output: 'export'`) site to **Cloudflare Pages** (unlimited bandwidth, zero cold starts) and binary archives to **Cloudflare R2** / **GitHub Releases**.
- **8 GB Apple M3 Guardrails:** Local Python `3.12`/`3.13` (`uv`), DuckDB bounded to `memory_limit='1GB'` and `threads=4`, Node bounded to `1024 MB`, streaming ingestion, and bounded dependency graphs (`depth <= 2`, `<= 2,500` nodes/root). Spark, Kafka, Kubernetes, and paid database servers are explicitly excluded.

---

## 2. System Architecture

See [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md).

- **Topology:** Batch Medallion Lakehouse (`Raw .json.gz` -> `Bronze` -> `Silver` -> `Gold ZSTD Parquet` + stateless `radar.duckdb` views) compiled in GitHub Actions, separated cleanly from static edge serving on Cloudflare Pages.
- **Modular Boundaries:** `osr-ingest` (HTTP + ETag + SHA-256), `osr-warehouse` (DuckDB/PyArrow normalization + OSV clustering + bounded BFS graphs), `osr-scoring` (5 deterministic analytical engines), `osr-excel` (`openpyxl` + Ubuntu CI LibreOffice UNO recalculation), `osr-static-export` (153 contract-locked JSON files), `osr-publish` (DQ gate + atomic `latest_valid.json` swap + anti-60-day commit), `web/` (Next.js static export), and `api/` (optional read-only FastAPI parity server).
- **Trust & Failure Boundaries:** Staging isolation (`staging/run_id={uuid}/`) ensures incomplete or failing runs never overwrite published datasets; zero user input ever reaches SQL or DuckDB in the primary static public demo.

---

## 3. Canonical Data Model

See [CANONICAL_DATA_MODEL.md](CANONICAL_DATA_MODEL.md).

- **23 Canonical Tables (18 Core Tables covering 17 conceptual entities + `fact_package_snapshot`, plus 5 Gold Analytical Marts):**
  - **10 Dimensions:** `dim_ecosystem`, `dim_package`, `dim_technology_category`, `dim_benchmark_group`, `dim_repository`, `dim_vulnerability`, `dim_data_source`, `dim_ingestion_run`, `dim_selection_scenario`, `dim_selection_criteria`.
  - **6 Event, Graph, Bridge & Audit Facts:** `fact_package_release`, `fact_dependency_declaration`, `fact_resolved_dependency_edge`, `fact_dependency_graph_snapshot`, `bridge_package_advisory`, `fact_data_quality_result`.
  - **7 Snapshot & Gold Analytical Marts:** `fact_repository_snapshot`, `fact_package_snapshot`, `fact_adoption_metrics_daily`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `fact_benchmark_ranking_snapshot`, `fact_selection_evaluation`.
- **Identity & Semantics:** Deterministic 64-char SHA-256 surrogate PKs; distinct `npm` (case-sensitive, SemVer 2.0.0) vs. `PyPI` (PEP 503 canonicalized, PEP 440 ordered) rules; 6-level `repo_mapping_confidence` preserving `10/24` npm `monorepo_directory` attributes; strict `Missing != Zero` invariants.

---

## 4. Data Contracts

See [DATA_CONTRACTS.md](DATA_CONTRACTS.md).

- **Medallion Contracts:** Full DuckDB + PyArrow column schemas, Hive partitioning (`ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/` for snapshots; unpartitioned or `ecosystem=` for dims/events), `ZSTD` Parquet compression, 7-column provenance envelope (`source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `pipeline_run_id`, `schema_version`), retention policies (`30–90d` Raw, `180d` Bronze, indefinite Silver/Gold), and 9 blocking/warning DQ gate rules.

---

## 5. Ingestion Strategy

See [INGESTION_ARCHITECTURE.md](INGESTION_ARCHITECTURE.md).

- **Two-Tier Schedule:** Daily lightweight (`02:15 UTC`: `~172` cold / `~75–120` ETag-cached calls) + Weekly deep enrichment (`Sun 03:30 UTC`: `~1,177` cold / `~900` cached calls, using `256` GitHub calls = `25.6%` of `GITHUB_TOKEN`'s `1,000 req/hr` per-repo quota).
- **Verified Caveat Handling:**
  - **GitHub REST:** Preserves Phase 1 `Not verified` status for live `200`/`304` repo payloads (`0/60` shared-IP exhaustion in Phase 1); enforces a 3-request CI smoke preflight gate (`GET /rate_limit`, `GET /repos/react/react`, `If-None-Match` `304`), rejects GraphQL/`/stats/*`/`/stargazers`/`/topics`/`/license`, and handles external org `403` fallback gracefully.
  - **Registries & Graphs:** Rejects npm `install-v1+json` for metadata and PyPI `info.downloads = -1`; splits npm bulk downloads (`22` unscoped bulk + `2` individual scoped `@angular/core`, `@nestjs/core`); tracks `deps.dev :dependencies` `404` lag via explicit fallback statuses and retry queue; uses HTTP/2 OSV `/querybatch` + `modified` delta hydration.

---

## 6. Analytical Methodology

See [ANALYTICAL_METHODOLOGY.md](ANALYTICAL_METHODOLOGY.md).

- **Five Deterministic Engines (`scoring_model_version = "1.0.0"`):**
  1. **Adoption Intelligence:** `downloads_7d`, `downloads_30d`, `download_growth_30d_pct`, `download_pace_ratio`, strict within-ecosystem `adoption_eco_pctl` (never pooled across npm & PyPI), `release_adoption_velocity`, and `adoption_signal_score`. Suppresses Category 3 star deltas until `>= 7` / `>= 30` forward snapshots.
  2. **Ecosystem Health:** Stable release cadence (`R_stable` excludes pre-releases like `prisma@8.0.0-rc.40` and `yanked` releases like `polars`), bounded `commits_30d`, top-10 contributor `HHI` & `effective_top10_bus_factor` (documenting the 500-author mapping cap & monorepo scope), and `archived`/`deprecated` cap (`<= 15.0`).
  3. **Dependency Risk:** Structural blast radius (`depth <= 2`, `<= 2,500` nodes/root) with 3-state `graph_completeness_status` + OSV Dimension A (alias-clustered, `CVSS_V4`/`CVSS_V3` -> `database_specific` -> `UNKNOWN` floor `>= 35.0`, `MAL-*` override `100.0`, `min_safe_upgrade_version`) vs. Dimension B (informational historical context) + SPDX license risk (`0.55*S_security + 0.30*S_blast_radius + 0.15*S_license`).
  4. **Technology Benchmarking:** 11 ecosystem-pure peer groups (`n_g >= 3`, zero singletons), mid-rank percentiles, small-sample z-score warnings (`n < 5`), and weighted `data_completeness_pct`.
  5. **Technology Selection Model:** Deterministic Weighted Sum Model across 5 canonical criteria (`adoption_momentum`, `maintenance_health`, `security_posture`, `dependency_hygiene`, `license_clarity`) and 5 canonical presets (`BALANCED`, `SECURITY_FIRST`, `ADOPTION_FIRST`, `MAINTENANCE_FIRST`, `ENTERPRISE_COMPLIANCE`), explicit missing-criterion penalty, hard gates, 10-run OAT stability, and exact analytic crossover thresholds $w_j^*$.

---

## 7. SQL Analytics & EDA Plan

See [SQL_AND_EDA_SPECIFICATION.md](SQL_AND_EDA_SPECIFICATION.md).

- **44 DuckDB SQL Queries (`Q01`–`Q44`):** Covering CTEs, window functions, rolling adoption, forward-only `T0+` deltas, cohorts, HHI/Gini concentration, dependency lag fallback, alias-deduplicated OSV counts, cross-ecosystem percentiles, and MAD/IQR outlier & data-quality audits—all under `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`.
- **Advanced EDA Plan:** Pure-DuckDB/Python profiling, structural missingness matrix, duplicate checks, Bowley/Fisher-Pearson skewness, 7-day weekday/weekend download seasonality, within-ecosystem Spearman $\rho$, MAD outlier tagging, and drift monitoring.

---

## 8. Excel Analytics Plan

See [EXCEL_ANALYTICS_SPECIFICATION.md](EXCEL_ANALYTICS_SPECIFICATION.md).

- **7-Sheet Formula-Driven Workbook:** `Executive Summary`, `Technology Benchmarking`, `Ecosystem Health`, `Dependency Risk`, `Technology Selection Model`, `Sensitivity Analysis`, `Data Quality`.
- **Explicit PivotTable Decision:** Programmatic PivotTables/PivotCharts are **rejected** because `openpyxl 3.1.5` has no creation API and cannot populate Pivot caches. Replaced with DuckDB-populated normalized tables + universal formulas (`INDEX`/`MATCH`, `SUMIFS`, `AVERAGEIFS`, `COUNTIFS`, `PERCENTRANK.INC`, `SUMPRODUCT`) + explicit 2D Scenario Matrix + `openpyxl.chart` visuals (`BarChart`, `ScatterChart`, `LineChart`).
- **Recalculation & Parity:** Ubuntu CI executes LibreOffice Calc `24.8+` headless UNO `document.calculateAll()` + `storeToURL`, followed by 6 reconciliation gates (`REC-01`..`REC-06`: zero `None` caches, zero Excel errors, `|excel_cached - duckdb_gold| < 1e-6`).

---

## 9. Frontend & API Contracts

See [API_AND_FRONTEND_CONTRACTS.md](API_AND_FRONTEND_CONTRACTS.md).

- **Dual-Delivery Parity:** Precomputed static JSON API (`/data/v1/...`, `153` files `< 1 MiB` each, URL-safe slugs `at-angular--core`, `at-nestjs--core`) for zero-cold-start Cloudflare Pages public serving, mirrored 1:1 by a local/optional FastAPI OpenAPI 3.1 contract (`/api/v1/...`) over read-only DuckDB/Gold Parquet.
- **7 Dashboard Pages:** Technology Market Overview (`/`), Repository Explorer (`/repositories`), Ecosystem Health (`/ecosystems`), Dependency Intelligence (`/dependencies`), Technology Benchmarking (`/benchmarks`), Technology Selection Lab (`/selection-lab` — live client-side MCDA sliders & 1D sensitivity curve over real Gold data), and Data & Research (`/research`).

---

## 10. Hosting & CI/CD

See [DEPLOYMENT_AND_CICD.md](DEPLOYMENT_AND_CICD.md).

- **Verified Free-Tier Stack (`2026-12-04`):** GitHub Actions (unlimited public Linux minutes, `GITHUB_TOKEN` `1,000 req/hr`) -> Cloudflare Pages (unlimited static bandwidth, `< 25 MiB`/file, `< 20,000` files, zero cold starts) + Cloudflare R2 (`10 GB-month` free, `$0` egress, bucket CORS) & GitHub Releases (`< 2 GiB`/asset, `.xlsx` & `.tar.zst` bundles).
- **24/7 MacBook-Off Operations:** Automated cron (`02:15 UTC` daily, `03:30 UTC` weekly), `latest_valid.json` manifest commits resetting GitHub's 60-day schedule auto-disable clock (+ weekly `keepalive.yml` drift check), `< 3 min` rollback, and 3 GitHub Actions workflows (`pr-ci.yml`, `data-pipeline.yml`, `deploy-pages.yml`).

---

## 11. Testing & Acceptance Strategy

See [TESTING_AND_ACCEPTANCE_STRATEGY.md](TESTING_AND_ACCEPTANCE_STRATEGY.md) and [PHASE2_ARCHITECTURE_DECISIONS.md](PHASE2_ARCHITECTURE_DECISIONS.md).

- **13-Layer Testing Pyramid (`L1`–`L13`):** Unit (`pytest`), zero-network Phase 1 fixture contract tests (`--disable-socket`), Medallion DQ invariants, pipeline integration, DuckDB golden SQL tests, MCDA/OSV mathematical property tests, 2-stage Excel LibreOffice reconciliation, FastAPI parity tests, Vitest + zero-mock AST checks, Playwright E2E across all 7 static pages, Cloudflare Pages live smoke tests, `pip-audit`/`npm audit`/`gitleaks`/PII email-stripping security checks, and `< 1.0 GB` RAM / WCAG 2.1 AA / Lighthouse gates.
- **14 Formal ADRs (`ADR-001`–`ADR-014`):** Documenting context, options, rationale, trade-offs, evidence, and revisit triggers across all core architectural choices.

---

## 12. Explicit Resolution of the 15 Design Questions (Section 6)

| # | Design Question | Phase 2 Binding Decision | Source Document(s) |
|---|---|---|---|
| **Q1** | **GitHub Actions data artifacts vs. separate API service?** | **GitHub Actions generates all authoritative data artifacts** (Gold Parquet, `radar.duckdb`, LibreOffice-validated `.xlsx`, and `153` static JSON marts) for Cloudflare Pages. **FastAPI (`/api/v1/*`) is preserved as a schema-identical optional/local service**—avoiding Render/Railway `512 MB` RAM caps and `30–60s` cold starts on the public demo. | `SYSTEM_ARCHITECTURE.md`, `DEPLOYMENT_AND_CICD.md`, `ADR-007` |
| **Q2** | **How should versioned Parquet files and DuckDB databases be published?** | Every promoted run writes to an immutable R2 prefix (`v1/runs/{snapshot_date}/{run_id}/`) and a tagged **GitHub Release** (`snapshot-{date}-{short_id}` attaching `.xlsx`, `radar.duckdb`, and `gold_parquet.tar.zst` with `sha256` checksums), linked via `data/manifests/latest_valid.json`—never committing binary Parquet/DuckDB files into Git. | `DEPLOYMENT_AND_CICD.md`, `DATA_CONTRACTS.md`, `ADR-001`, `ADR-008` |
| **Q3** | **How to distinguish source-provided history from Day 1+ snapshots?** | Enforce **Four-Category Temporal Separation**: Cat 1 (`fact_package_release.published_at_utc`, `fact_adoption_metrics_daily.metric_date`, `dim_vulnerability.published_at_utc`) backfills within upstream bounds (`18mo` npm / `180d` pypistats), while Cat 3 (`fact_repository_snapshot`, `fact_package_snapshot`) and Cat 4 scores begin strictly at `snapshot_date >= T0` with `is_carried_forward` lineage and pre-`T0` UI shading. | `CANONICAL_DATA_MODEL.md`, `INGESTION_ARCHITECTURE.md`, `ADR-006` |
| **Q4** | **How should dependency graphs be bounded?** | Hard cap at **48 seed packages** (`24 npm + 24 PyPI`), **`depth <= 2`**, **`<= 2,500` unique nodes per root**, cycle-detected BFS (`visited` set), `>`-encoded bundled nodes flagged `is_bundled = TRUE` without `GetVersion` fan-out, and deduplicated transitive `GetVersion` caching across roots. | `INGESTION_ARCHITECTURE.md`, `ANALYTICAL_METHODOLOGY.md`, `ADR-004` |
| **Q5** | **How to display declared-only info when resolved data is missing?** | Never emit `0` dependencies or silently treat `:requirements` as resolved. Surface a 3-state `graph_completeness_status` (`RESOLVED_EXACT`, `RESOLVED_PRIOR_VERSION`, `DECLARED_ONLY_FALLBACK`), render `NULL` for unavailable resolved counts, display `:requirements` declared scopes (`RUNTIME`, `PEER`, `DEV`, `EXTRA_GATED`) in a separate side-by-side table, and show the prior resolved version tag if available. | `ANALYTICAL_METHODOLOGY.md`, `API_AND_FRONTEND_CONTRACTS.md`, `ADR-004` |
| **Q6** | **How will stale repository metadata and stale dependency graphs be identified?** | Every record tracks `fetched_at_utc`, `is_carried_forward`, `carried_forward_from_run_id`, and `is_stale` / `stale_since_utc`. Repo metadata triggers `WARN` (`> 36h`), `DEGRADED` (`> 72h`), and `deps.dev GetProject` fallback if blocked; Scorecards `> 90d` carry `scorecard_status = 'STALE'`; `deps.dev` graphs track `deps_dev_lag_days` and enqueue lagged versions in `pending_deps_dev_resolution`. | `INGESTION_ARCHITECTURE.md`, `DATA_CONTRACTS.md`, `API_AND_FRONTEND_CONTRACTS.md` |
| **Q7** | **How will OSV aliases be clustered without losing original advisory references?** | Construct an undirected graph over `(advisory_id, aliases[])`, assign deterministic connected-component `alias_cluster_id = SHA256('vcluster:v1\|...')` in `dim_vulnerability`, preserve every original `GHSA-*`/`PYSEC-*`/`CVE-*`/`MAL-*` row and `aliases_json` in `dim_vulnerability` & `bridge_package_advisory`, and compute exposures via `COUNT(DISTINCT alias_cluster_id)`. | `CANONICAL_DATA_MODEL.md`, `ANALYTICAL_METHODOLOGY.md`, `ADR-005` |
| **Q8** | **How should missing severity affect risk indicators?** | Severity cascades `CVSS_V4` -> `CVSS_V3` -> `database_specific.severity` (often recovered from sibling `GHSA-*` inside the cluster) -> **`UNKNOWN` (`cvss_base_score = NULL`)**. Packages with only unrated active advisories enter `exposure_tier = 'UNSCORED_EXPOSURE'` and receive an explicit uncertainty risk floor **`S_security >= 35.0`** (capped at `60.0`), never `0.0` or `"LOW"`. | `ANALYTICAL_METHODOLOGY.md`, `DATA_CONTRACTS.md`, `ADR-005` |
| **Q9** | **What is the minimum number of snapshots before displaying growth rates or trends?** | Category 1 downloads require `>= 7` daily rows (`downloads_7d`), `>= 30` (`downloads_30d`), and `>= 60` (`download_growth_30d_pct`—valid at `T0`). **Category 3 forward snapshots** suppress 7-day deltas (`stars_delta_7d`) until **`>= 7` distinct snapshots across `>= 7` days** and suppress 30-day trends until **`>= 30` snapshots**, returning `NULL` + `INSUFFICIENT_HISTORY` beforehand. | `ANALYTICAL_METHODOLOGY.md`, `SQL_AND_EDA_SPECIFICATION.md`, `ADR-006` |
| **Q10** | **How should package comparisons be grouped into defensible categories?** | Partition all 48 packages into **11 ecosystem-pure functional benchmark groups** (`5 npm`, `6 PyPI`, every group size **$n_g \ge 3$**, zero singletons). Optional cross-ecosystem views (`XECO_*`) compare **only** within-ecosystem mid-rank percentiles (`adoption_eco_pctl`) and display explicit `180d vs 18mo` and monorepo caveats. | `ANALYTICAL_METHODOLOGY.md`, `API_AND_FRONTEND_CONTRACTS.md` |
| **Q11** | **How will technology-selection weights be normalized and stress-tested?** | Raw non-negative weights are normalized via $w_j = \tilde{w}_j / \sum \tilde{w}_k$ (rejecting zero/negative sums), scored via WSM across 5 criteria under `ABSOLUTE_DOMAIN_0_100` (with missing-criterion penalty `25.0 * missing_weight`), and stress-tested via a **5-preset Scenario Matrix**, **10-run OAT ($\pm 0.10$) rank stability %**, **2D grid (`Sensitivity Analysis` sheet)**, and **exact analytic crossover weights $w_j^*$**. | `ANALYTICAL_METHODOLOGY.md`, `EXCEL_ANALYTICS_SPECIFICATION.md`, `ADR-012` |
| **Q12** | **How should the 7-sheet Excel workbook be refreshed and validated?** | Built via `openpyxl 3.1.5` using `INDEX`/`MATCH` + `SUMIFS` (no PivotTables, no unprefixed `XLOOKUP`), checked locally via pure-Python formula lint (`Stage 7A`), recalculated deterministically in Ubuntu CI via **LibreOffice Calc headless UNO `document.calculateAll()`**, and reconciled (`Stage 7B`: `REC-01`..`REC-06`) against DuckDB Gold within `< 1e-6`. | `EXCEL_ANALYTICS_SPECIFICATION.md`, `TESTING_AND_ACCEPTANCE_STRATEGY.md`, `ADR-009` |
| **Q13** | **What is the simplest reliable public deployment architecture?** | **Static-First:** Scheduled **GitHub Actions** -> **Cloudflare Pages** (static Next.js + 153 JSON files `< 1 MiB`) + **Cloudflare R2 / GitHub Releases** (Gold Parquet, `radar.duckdb`, `.xlsx`), kept active via lightweight `latest_valid.json` commits. Zero sleeping free-tier servers, zero MacBook dependency. | `DEPLOYMENT_AND_CICD.md`, `SYSTEM_ARCHITECTURE.md`, `ADR-008` |
| **Q14** | **What happens if one external source is unavailable for multiple scheduled runs?** | Carry forward last valid values preserving original `fetched_at_utc`, stamping `is_stale = true` and `stale_since_utc`. Escalate: `1–2` failures (`WARNING`, `CARRIED_FORWARD`), `3–6` failures (`DEGRADED`, excluded from daily deltas + amber UI banner), `> 7d` outage on core sources (`npm`, `PyPI`, `> 72h` `OSV`) **blocks promotion** while optional `pypistats` >7d degrades cleanly to `UNAVAILABLE`. | `INGESTION_ARCHITECTURE.md`, `SYSTEM_ARCHITECTURE.md` |
| **Q15** | **How will the system prevent incomplete datasets from replacing the latest valid dataset?** | All pipeline outputs build inside isolated `staging/run_id={uuid}/`. Only if **all** 5 blocking DQ/Excel/Asset gates (`48/48` universe, `>= 90%` source floor, `missing != zero`, `0` LibreOffice formula errors / `<= 1e-6` parity, `< 25 MiB` assets) pass does `osr-publish` atomically swap `latest_valid.json` and deploy to Cloudflare Pages. Any failure discards staging and leaves the live demo untouched. | `TESTING_AND_ACCEPTANCE_STRATEGY.md`, `DEPLOYMENT_AND_CICD.md`, `ADR-013` |

---

## 13. Consolidated Risk Register

| Risk | Severity | Architectural Mitigation |
|---|---|---|
| **GitHub live `200`/`304` repo responses not yet verified** | **High** | Enforced 3-request CI Smoke Gate (`GET /rate_limit`, `GET /repos/react/react`, `304` `If-None-Match`) on first Phase 3 run + `deps.dev GetProject` fallback if external orgs block `GITHUB_TOKEN`. |
| **`deps.dev :dependencies` `~3+`-week lag (`404`)** | **High** | Explicit 3-state `graph_completeness_status`, prior-version carry + `:requirements` fallback, retry queue, never coercing `404` to `0`. |
| **8 GB Apple M3 memory exhaustion (`DuckDB 6.3 GiB` default)** | **High** | Hard-coded `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`, sequential packument streaming, `NODE_OPTIONS="--max-old-space-size=1024"`, Layer 13 RSS tests. |
| **OSV PyPI 2.00x duplication & missing `PYSEC-*` severity** | **High** | Mandatory `aliases` connected-component clustering (`alias_cluster_id`), `GHSA` severity recovery, `UNKNOWN` floor `>= 35.0`, Layer 3/5/6 tests. |
| **`openpyxl` unevaluated formula cache & no PivotTable API** | **Medium** | Zero PivotTables (`INDEX`/`MATCH` + `SUMIFS`), explicit Scenario Matrix, Ubuntu CI LibreOffice UNO `calculateAll()` + `REC-01`..`REC-06` reconciliation. |
| **GitHub Actions 60-day schedule auto-disable** | **Medium** | Lightweight `data/manifests/latest_valid.json` commit on clean promotion + weekly `keepalive.yml` 45-day check. |
| **`pypistats.org` third-party uptime / 180-day window** | **Medium** | `1.0s` sequential pacing, graceful `>7d` degradation without blocking OSV updates, explicit `180d vs 18mo` UI/Excel badges. |
| **PII leakage from GitHub `/commits` or `/contributors?anon=1`** | **Medium** | Compute top-10 concentration in memory, discard author emails immediately, enforce Layer 12 regex scan across Silver/Gold/JSON/Excel. |

---

## 14. Unresolved Questions

1. **Live GitHub `GITHUB_TOKEN` Behavior on All 48 External Public Repos:** Live `HTTP 200`/`304` JSON responses (and verifying no external org IP-allow-list blocks GitHub Actions runner `GITHUB_TOKEN`) remain **`Not verified`** until the Phase 3 Smoke Preflight Gate executes (`INGESTION_ARCHITECTURE.md` §2.1).
2. **Cloudflare R2 Account Provisioning vs. GitHub-Releases-Only MVP:** Phase 2 specifies Cloudflare R2 for CORS-enabled Parquet/`radar.duckdb` access alongside GitHub Releases for `.xlsx`/`.tar.zst`. If the maintainer prefers zero R2 account setup on Day 1, Phase 3 can begin with GitHub Releases + Cloudflare Pages static JSON only (`DEPLOYMENT_AND_CICD.md` §6.2) and add R2 when browser DuckDB-WASM range queries are enabled.

---

## 15. Recommended Phase 3 Implementation Sequence

1. **Milestone 3.0 — Project Scaffold & Tooling Pinning:** Initialize `pyproject.toml` + `.python-version` (`3.12`/`3.13` via `uv`), `package.json` (`Next.js` static export + TypeScript + Tailwind), `ruff`/`mypy`/`pytest`/`gitleaks`, and PR CI workflow (`.github/workflows/pr-ci.yml`).
2. **Milestone 3.1 — GitHub Smoke Verification & Fixture Harness:** Execute the Phase 1 post-reset script (`run_github_experiments.py`) / 3-request `GITHUB_TOKEN` smoke check to close the Phase 1 `Not verified` item and freeze offline contract test fixtures (`L2`).
3. **Milestone 3.2 — Ingestion & Raw/Bronze Layer (`osr-ingest`):** Build rate-paced HTTP clients (`ETag`, `gzip`, `payload_sha256`, `deps.dev` `404` queue, OSV HTTP/2 `/querybatch` + delta `/vulns/{id}`), bounded sequential packument streaming, and Raw `.json.gz` -> Bronze Parquet writers.
4. **Milestone 3.3 — Silver/Gold Warehouse & Deterministic Engines (`osr-warehouse`, `osr-scoring`):** Implement normalizers, OSV connected-component clustering, depth-`<= 2` graph builder, all 23 canonical tables in DuckDB/ZSTD Parquet (`1GB` RAM cap), 44 SQL analytical queries, and `fact_data_quality_result` promotion gate.
5. **Milestone 3.4 — Excel Workbook & LibreOffice CI Gate (`osr-excel`):** Build the 7-sheet `openpyxl` generator, Stage 7A Python formula audit, and Stage 7B Ubuntu CI LibreOffice UNO `calculateAll()` + `REC-01`..`REC-06` numerical reconciliation.
6. **Milestone 3.5 — Static JSON Exporter, Next.js UI & Optional FastAPI (`osr-static-export`, `web/`, `api/`):** Implement all 7 frontend pages consuming `/data/v1/*.json`, client-side MCDA Selection Lab parity, optional read-only FastAPI server, and Playwright + Axe + `< 1 GB` memory tests (`L8`–`L13`).
7. **Milestone 3.6 — Scheduled `T0` Production Bootstrap & Cloudflare Pages Deployment:** Run initial `T0` backfill/baseline in GitHub Actions, verify `latest_valid.json` promotion, deploy to Cloudflare Pages, and pass live smoke tests (`L11`).

---

*Phase 2 is complete and STOPPED pending project owner review and explicit approval for Phase 3.*
