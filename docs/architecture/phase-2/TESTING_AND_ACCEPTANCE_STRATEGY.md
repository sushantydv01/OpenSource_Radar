# OpenSource Radar — Phase 2 Testing, Quality Engineering & Acceptance Strategy

**Document ID:** `OSR-P2-A7-TEST`  
**Stream:** A7 — Quality Engineering, Security & ADR Coordinator  
**Phase:** Phase 2 — Architecture Design & Technical Contracts (Specification Only)  
**Date (UTC):** `2026-12-04`  
**Target Baseline:** 48-package universe (`24 npm + 24 PyPI`), Apple M3 8 GB local dev (`DuckDB <= 1GB`, `threads=4`, `Node <= 1024MB`, Python `3.12`/`3.13` via `uv`), GitHub Actions CI + Cloudflare Pages static-first delivery.

---

## 1. Quality Philosophy & Testing Pyramid Overview

OpenSource Radar operates without paid infrastructure, without AI/LLM components, and without mandatory personal API tokens. Because upstream ecosystems exhibit verified structural pitfalls—unauthenticated GitHub `60 req/hr` IP exhaustion (`HTTP 403`), `deps.dev :dependencies` ~3+ week lag (`HTTP 404` after `2026-11-10`), `OSV.dev` `2.00x` PyPI advisory duplication and `31.3%–39.2%` missing severity fields, `PyPI` `info.downloads = -1`, `npm` `42.23 MiB` packuments (`prisma`), and `openpyxl` unevaluated formula caches—**correctness cannot rely on manual spot-checks**.

Every Phase 3 implementation increment must satisfy a **13-layer verification pyramid** split across three execution cadences:
1. **PR / Local Fast Gate (`< 5 min`, zero live network calls):** Layers 1, 2, 3, 4, 5, 6, 7 (pure Python syntax audit), 8, 9, 12 (static/dependency audit).
2. **CI Full Build & Integration Gate (`ubuntu-latest`, `< 15 min`):** Layer 7 (LibreOffice `calculateAll()` + `data_only=True` numerical reconciliation), Layer 10 (Playwright against static Next.js `output: 'export'`), Layer 13 (memory/heap/Lighthouse bounds).
3. **Scheduled Ingestion Promotion Gate & Post-Deploy Smoke (`daily/weekly`):** Layer 3 (live snapshot DQ gates in `fact_data_quality_result`), Atomic Release Promotion Gate (`latest_valid.json` pointer swap), and Layer 11 (live Cloudflare Pages smoke verification).

```text
                        /\
                       /  \       L11: Deployment Smoke (CF Pages 200, manifest, <25MiB)
                      /----\      L10: E2E Playwright (7 static pages, Selection Lab, xlsx)
                     /------\     L13: Perf & Memory (<1GB DuckDB, <1GB Node, WCAG AA)
                    /--------\    L12: Security & Privacy (pip/npm audit, PII, SQL params)
                   /----------\   L09: Frontend (Vitest, strict TS, zero hardcoded mocks)
                  /------------\  L08: API Parity (FastAPI TestClient, bounds, 4xx/2xx)
                 /--------------\ L07: Excel Reconciliation (Py audit + LibreOffice calc)
                /----------------\L06: Analytical Model (MCDA monotonicity, UNKNOWN isol.)
               /------------------L05: SQL Correctness (DuckDB CTEs, windows, dedup)
              /--------------------L04: Pipeline Integration (Fixture -> Parquet -> Marts)
             /----------------------L03: Data Validation (Bronze->Silver->Gold invariants)
            /------------------------L02: Source Contract (Sanitised Phase 1 JSON fixtures)
           /--------------------------L01: Unit Tests (pytest pure functions & math)
```

---

## 2. Detailed 13-Layer Testing Specification

### Layer 1 — Unit Tests (`pytest`)
- **Scope:** Deterministic pure Python domain functions with zero filesystem/network side effects.
- **Tooling:** `pytest`, `pytest-cov`, `hypothesis` (optional property-based bounds for CVSS/MCDA).
- **Mandatory Test Suites:**
  1. **Repository & Package Normalizers:**
     - Strip `git+`, `.git`, trailing `#readme` (`@angular/core`, `@nestjs/core`).
     - Parse npm bare shorthand `vercel/next.js` (`next`), `facebook/react` -> `react/react` redirect/canonicalization, `prisma-cli` vs `prisma-orm` redirect + `packages/prisma` monorepo flag (`prisma`), `tensorflow/tensorflow/tags` subpath strip (`tensorflow`).
     - PEP 503 PyPI canonicalization (`Scikit_Learn` -> `scikit-learn`, `SQLAlchemy` -> `sqlalchemy`, `Django` -> `django`).
     - URL percent-encoding for scoped npm packages (`@angular/core` -> `%40angular%2Fcore`, `@nestjs/core` -> `%40nestjs%2Fcore`).
     - `deps.dev` bundled path handling (`npm>12.2.1>@npmcli/agent>agent-base` flagged `is_bundled=True`, stripped before `GetVersion`).
  2. **License Normalizer:**
     - Priority cascade verified from Phase 1 R4: PEP 639 `info.license_expression` (`numpy`, `torch`, `fastapi`) -> `info.license` short string (`requests`, `tensorflow`) -> `info.classifiers` fallback (`seaborn`, `scipy`, `polars`, `matplotlib`, `jupyterlab`) -> `"UNSPECIFIED"` (never silent `"MIT"`).
  3. **CVSS v3.1 / v4.0 Deterministic Calculator:**
     - Exact FIRST.org base score vector parsing (e.g., `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` -> `9.8` `CRITICAL`; `CVSS:4.0/...` vectors from `GHSA-2gwj-7jmv-h26r`).
     - Deterministic severity precedence: `CVSS_V4` -> `CVSS_V3` -> `database_specific.severity` ordinal mapping -> `"UNKNOWN"`.
     - Explicit test that missing/unparseable vector returns `None` score and `"UNKNOWN"` bucket, never `0.0`.
  4. **OSV Alias Connected-Component Clustering:**
     - Build undirected graph over `id` + `aliases[]`; verify union-find / BFS yields exact connected components.
     - Golden fixtures: `GHSA-x` <-> `CVE-1` <-> `PYSEC-y` collapses 2+ records to 1 cluster; transitive alias bridge (`A->B`, `B->C`) merges `{A, B, C}`; disjoint CVEs remain separate clusters; `withdrawn != null` records are excluded from active exposure counts while preserved in dimension history.
  5. **MCDA Weight & Normalization Helpers:**
     - Validate `sum(weights) == 1.0` within tolerance `1e-9`; reject negative weights or zero-sum vectors with `ValueError`.
     - Min-max / log10 / rank normalization handles degenerate zero-variance cohorts (`max == min`) without `ZeroDivisionError`.
  6. **SemVer 2.0.0 & PEP 440 Version Helpers:**
     - Correctly identify `prisma@8.0.0-rc.40` (`RC_TAGGED_AS_LATEST`) as prerelease (`is_prerelease=True`) while tracking dist-tag `latest`.
     - PEP 440 ordering via `packaging.version.Version` (`5.0a1 < 5.0 < 6.0.8`); SemVer ordering for npm ranges `[introduced, fixed)`.
- **Pass Threshold:** `>= 90%` line coverage on `src/radar/domain/`, `100%` pass rate, runtime `< 10s`.

---

### Layer 2 — Source Contract Tests (Zero Live Network in PR CI)
- **Scope:** Validate every upstream API parser/adapter against **sanitised Phase 1 JSON fixtures** committed in `tests/fixtures/contracts/` (derived from `01_github`, `02_deps_dev`, `03_osv`, `04_package_registries`).
- **Hard Rule:** PR CI executes with `pytest-socket` / `httpx` MockTransport / `respx` blocking **all outbound sockets (`--disable-socket`)**. Any live HTTP call fails the test immediately.
- **Mandatory Fixtures & Schema Drift Assertions:**
  1. **GitHub REST (`api.github.com`):**
     - `rate_limit_exhausted.json` (`200`, `core.remaining=0`, `graphql.limit=0`), `repo_403_ratelimit.json` (`403`, `Varnish`, `x-ratelimit-remaining: 0`), plus synthetic/post-reset captured `200` repo response and `304 Not Modified` empty-body conditional response.
     - Assert parser rejects `/stats/*` and `/graphql` endpoints at adapter registry level.
  2. **`deps.dev` v3 (`api.deps.dev/v3`):**
     - `get_package_npm_scoped.json` (`@nestjs/core`), `get_version_fastapi.json` (`attestations[]`, `relatedProjects[]`), `get_dependencies_jest_324nodes.json`, `get_dependencies_npm_bundled.json`, `get_dependencies_404_lag.json` (`fastapi@0.165.1` plain-text `404 dependencies not found`), `get_requirements_next.json`, `get_project_zod.json` (`scorecard.date` staleness vs missing scorecard on `fastapi`).
     - Assert `404` on `:dependencies` emits `graph_resolution_status = 'DECLARED_ONLY_FALLBACK'` (or `'RESOLVED_PRIOR_VERSION'`), never `direct_dep_count = 0`.
  3. **`OSV.dev` v1 (`api.osv.dev/v1`):**
     - `pypi_django_pkg.json` (`324` raw -> `162` clusters), `npm_axios_pkg.json` (`MAL-2026-2307` without `severity[]`), `vuln_GHSA-2gwj-7jmv-h26r.json` (dual `CVSS_V3`+`CVSS_V4`), `vuln_withdrawn_ALEA-2021_4152.json` (`withdrawn` set), `querybatch_pagination_page1.json`, `edge_400_lowercase_pypi.json`.
  4. **`npm` & `PyPI` + `pypistats.org`:**
     - `npm_prisma_latest.json` (`8.0.0-rc.40`), `npm_install_v1_warning.json` (verify abbreviated metadata rejected for release timeline extraction), `npm_downloads_scoped_400.json` (assert single-package fetch for `@angular/core`, `@nestjs/core`), `pypi_simple_pep691_fastapi.json`, `pypi_json_legacy_downloads_neg1.json` (`info.downloads == -1` ignored), `pypistats_recent_180d.json`.
- **Schema Drift Detection:** Assert presence and types of required contract fields via `pydantic` v2 models (`extra='ignore'` for additive upstream fields, strict `ValidationError` logged when required fields disappear or change primitive types).

---

### Layer 3 — Data Validation Tests (Bronze -> Silver -> Gold Invariants)
- **Scope:** Structural, referential, and semantic data quality assertions run both in CI (on fixture datasets) and at runtime during every ingestion pipeline run (persisted to `fact_data_quality_result`).
- **Mandatory Assertions:**
  1. **48-Package Universe Completeness:**
     - Active approved seed set in `dim_package` equals exactly **48 packages** (`24 npm` + `24 PyPI`), including `@angular/core`, `@nestjs/core`, and `torch`, and explicitly excluding `npm:angular`, `npm:nestjs`, and `pypi:pytorch`.
     - Every one of the 48 packages has a non-null `repo_id` joining to `dim_repository` (`48/48` valid `owner/repo`).
  2. **Non-Null & Lineage Envelope Invariants:**
     - Every Bronze/Silver ingestion record has non-null `source_url`, `fetched_at_utc`, `http_status`, `payload_sha256` (`^[0-9a-f]{64}$`), and `run_id` (FK to `dim_ingestion_run`).
     - Every Gold fact row has non-null surrogate/natural keys (`package_id`, `ecosystem_id`, `snapshot_date`, `run_id`).
  3. **Missing != Zero Invariants:**
     - If `:dependencies` returned `404`, `fact_dependency_graph_snapshot.resolved_node_count` MUST be `NULL` (not `0`), `graph_status = 'UNRESOLVED_404_FALLBACK'`, and declared counts populated from `fact_dependency_declaration` (`:requirements`).
     - If `OSV` cluster has no CVSS/severity across all aliases, `dim_vulnerability.severity_bucket = 'UNKNOWN'` and `cvss_base_score IS NULL` (never `0.0` or `'LOW'`).
     - If `OpenSSF Scorecard` is absent on `deps.dev`, `scorecard_overall IS NULL` (never `0.0`).
     - If `pypistats.org` fails or is unavailable, `downloads_30d IS NULL`, **and `PyPI info.downloads == -1` MUST NEVER enter Silver/Gold** (`CHECK (downloads_count >= 0 OR downloads_count IS NULL)`).
  4. **Category 1–4 Historical Integrity:**
     - Pre-`T0` dates (`snapshot_date < T0`) are forbidden in forward-only Category 3/4 tables (`fact_package_snapshot`, `fact_repository_snapshot`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `fact_benchmark_ranking_snapshot`, `fact_selection_evaluation`).
     - `fact_adoption_metrics_daily` enforces retention-window attribution (`npm` `<= 18 months`, `pypi` `<= 180 days`, `metric_window_days` explicitly populated).

---

### Layer 4 — Integration Tests (End-to-End Pipeline)
- **Scope:** Full local execution of the ingestion -> normalization -> Medallion Parquet -> DuckDB views -> JSON marts + Excel build pipeline using frozen fixture HTTP transport.
- **Test Flow:**
  1. Seed temporary workspace with fixture Raw `.json.gz` / mock HTTP responses for a representative multi-ecosystem cohort (at minimum `react`, `@angular/core`, `@nestjs/core`, `next`, `prisma`, `jest`, `django`, `fastapi`, `torch`, `requests`, `polars`, `ruff`—plus full 48-package synthetic expansion).
  2. Execute Bronze Parquet writer -> Silver compaction/dedup -> Gold ZSTD Parquet generation (`ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`).
  3. Materialize DuckDB analytical views (`read_parquet(..., hive_partitioning=true, union_by_name=true)`).
  4. Export static JSON UI marts (`/data/v1/manifest.json`, `overview.json`, `packages/index.json`, `packages/{eco}/{slug}.json`, `timeseries/{eco}/{slug}.json`, `ecosystems/health.json`, `dependencies/index.json`, `dependencies/{eco}/{slug}.json`, `benchmarks.json`, `selection/lab.json`, `research/quality.json`, `health.json`) and verify byte sizes, UTF-8 encoding, and cross-file referential consistency (every `package_key` in marts exists in `packages/index.json` and `dim_package`).
  5. Test **idempotency**: re-running the exact same `snapshot_date` produces identical Gold row counts, zero duplicate `(package_id, snapshot_date)` keys, and identical content hashes (excluding run timestamps).

---

### Layer 5 — SQL Correctness Tests (DuckDB Golden Datasets)
- **Scope:** Direct `pytest` + `duckdb` validation of every SQL view, CTE, window function, and Gold mart query against hand-computed golden Parquet fixtures.
- **Specific Checks:**
  1. **Deduplication Window (`QUALIFY ROW_NUMBER()`):** Multiple Bronze fetches on the same `snapshot_date` with distinct `fetched_at_utc` deterministically keep only the latest non-error payload (or carry-forward `304` lineage without overwriting valid values with `NULL`).
  2. **Alias Cluster Aggregation SQL:** Verify SQL joins through `bridge_package_advisory` count distinct `cluster_id` (not raw `vuln_id`), preventing PyPI `2.00x` inflation (`django` cluster count = `162`, not `324`).
  3. **Dependency Fan-Out & Depth-2 Deduplication:** Verify `fact_resolved_dependency_edge` diamond graphs (`A -> B -> D`, `A -> C -> D`) yield `transitive_unique_count` without double-counting `D`, and accurately populate `fact_dependency_graph_snapshot`.
  4. **`union_by_name=true` Schema Evolution:** Query across two synthetic `snapshot_date` partitions where `snapshot_date=T1` adds a new nullable column absent in `snapshot_date=T0`; assert DuckDB returns `NULL` for `T0` rows without failing.
  5. **Monorepo & Category Rollups:** Verify `dim_benchmark_group` and `fact_benchmark_ranking_snapshot` rank within `dim_technology_category` cleanly and break ties deterministically (`score DESC, downloads_30d DESC, package_name ASC`).

---

### Layer 6 — Analytical Model Tests (Scoring, MCDA & Risk Isolation)
- **Scope:** Mathematical verification of deterministic scoring (`fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `fact_benchmark_ranking_snapshot`, `fact_selection_evaluation`).
- **Mandatory Mathematical Properties:**
  1. **Weight Normalization & Bounds (`dim_selection_criteria`):**
     - Across all default profiles in `dim_selection_scenario`, `abs(sum(weight) - 1.0) <= 1e-9` and every `weight >= 0.0`.
     - Every subscore and composite score lies strictly in `[0.0, 100.0]` (or `NULL` if insufficient data—never `NaN`/`Inf`).
  2. **Monotonicity Invariants:**
     - Holding all else constant, increasing an active CVSS score or adding an unpatched `CRITICAL` cluster **strictly increases** `dependency_risk_score` (or leaves it at cap `100.0`) and **never increases** `selection_score`.
     - Holding all else constant, increasing `downloads_30d` or `stars_count` **never decreases** `adoption_score`.
     - Triggering `MAL-*` (`is_malicious_release=True`) forces `exposure_tier = 'CRITICAL_EXPOSURE'` regardless of other subscores.
  3. **`UNKNOWN` Severity Isolation:**
     - A package with 1 `UNKNOWN` severity active cluster and 0 scored clusters gets `exposure_tier = 'UNSCORED_EXPOSURE'` and `unknown_severity_count = 1`; its `scored_cvss_max` remains `NULL`, and sensitivity tests confirm `UNKNOWN` records are **never** silently imputed as `0.0` (`LOW`).
  4. **Patched Version Isolation (Dimension A vs. B):**
     - Fixture mimicking `django@6.0.8` (162 historical clusters, 0 active on `6.0.8`) yields `active_vuln_clusters = 0` (`NO_KNOWN_ADVISORIES`) and `0` active security penalty in Dimension A, while Dimension B accurately reports `162` historical clusters.
  5. **MCDA Sensitivity Stability:**
     - Perturbing any single criterion weight by `+/- 0.05` (with proportional renormalization) produces bounded rank shifts (`Spearman rho >= 0.85` on balanced benchmark cohorts) and never flips rank order for strictly dominated alternatives (Pareto dominance check).

---

### Layer 7 — Excel Formula Reconciliation (`openpyxl` + LibreOffice CI)
- **Scope:** Guarantees the 7-sheet executive `.xlsx` workbook opens cleanly in Excel, LibreOffice, and Apple QuickLook with zero broken formulas and exact numerical parity with DuckDB Gold tables.
- **Two-Stage Automated Verification:**
  1. **Stage 7A — Pure Python Formula Syntax Audit (Runs Locally & in PR CI):**
     - Inspect every formula cell (`isinstance(val, str) and val.startswith("=")`) across all 7 sheets.
     - Assert **zero banned/incompatible functions**: reject unprefixed `XLOOKUP`, `FILTER`, `UNIQUE`, `SORT`, `SEQUENCE`, `LAMBDA`, `LET`, and legacy `TABLE()`. Enforce `INDEX`/`MATCH`, `SUMIFS`, `COUNTIFS`, `AVERAGEIFS`, `IFERROR`, `MAX`, `MIN`, `SUM`.
     - Assert **zero PivotTable objects** (`len(ws._pivots) == 0` on all sheets—no programmatic PivotTable stubs).
     - Assert balanced parentheses, valid target sheet names, valid cell/range syntax, and zero hardcoded `#REF!`, `#NAME?`, `#VALUE!`, `#DIV/0!`, `#N/A`, `#NUM!` strings.
     - Assert `Executive_Summary` / KPI summary cells carry precomputed baseline fallback values or clean separation from live simulator cells, and Scenario Matrix formulas exist for every scenario row/column.
  2. **Stage 7B — Ubuntu CI Headless LibreOffice Calculation & Numerical Parity (Runs in CI Build):**
     - In `ubuntu-latest` CI with `libreoffice-calc` installed, run headless UNO / `soffice --headless` conversion/recalculation executing `oDoc.calculateAll()` and `oDoc.store()` (saving recalculated `.xlsx`).
     - Re-open the recalculated workbook via `openpyxl.load_workbook(path, data_only=True)`:
       - Assert **every formula cell has a non-`None` cached value**.
       - Assert **zero Excel error tokens** (`#REF!`, `#NAME?`, `#VALUE!`, `#DIV/0!`, `#N/A`, `#NUM!`, `Err:`) in any cell across all 7 sheets.
       - Assert **numerical reconciliation within `1e-6` (`abs(excel_val - duckdb_val) <= 1e-6`)** between recalculated workbook KPIs, Scenario Matrix outputs, and benchmark ranks against the authoritative DuckDB Gold Parquet outputs (`fact_package_snapshot`, `fact_dependency_risk_snapshot`, `fact_benchmark_ranking_snapshot`, `fact_selection_evaluation`).

---

### Layer 8 — API Tests (FastAPI Parity Contract)
- **Scope:** Even though the public demo is static-first (Cloudflare Pages), Phase 2 defines a parity FastAPI contract for local 8 GB M3 inspection and optional dynamic deployment.
- **Tooling:** `fastapi.testclient.TestClient` against fixture Gold Parquet + DuckDB read-only views.
- **Mandatory Checks:**
  1. **Schema & Serialization:** Validate OpenAPI schema + Pydantic response models for `/api/v1/health`, `/api/v1/manifest`, `/api/v1/overview`, `/api/v1/packages`, `/api/v1/packages/{ecosystem}/{package_slug}`, `/api/v1/packages/{ecosystem}/{package_slug}/timeseries`, `/api/v1/ecosystems/health`, `/api/v1/dependencies`, `/api/v1/dependencies/{ecosystem}/{package_slug}`, `/api/v1/benchmarks`, `/api/v1/selection/lab`, `/api/v1/selection/evaluate`, and `/api/v1/research/quality`.
  2. **Pagination & Filtering Bounds:** Verify `limit` (`1..100`), `offset >= 0`, invalid `ecosystem` (`pypi` vs `npm` normalization or `422`), unknown package (`404` JSON error envelope without stack trace).
  3. **Read-Only SQL Guardrails:** Verify DuckDB connection opens with `read_only=True` (for file DB) or view-only session, `memory_limit='256MB'` (API mode), `threads=2`, and `statement_timeout` / query cancellation; reject unparameterized query strings and assert SQL injection payloads (`'; DROP TABLE ...`) return `422` or safely zero matches via bound parameters.

---

### Layer 9 — Frontend Tests (Next.js Static App)
- **Scope:** Component correctness, strict TypeScript contract parity with JSON marts, and anti-mock enforcement.
- **Tooling:** `vitest` (or `jest`), `@testing-library/react`, `tsc --noEmit`, `eslint`.
- **Mandatory Checks:**
  1. **Strict TypeScript (`tsc --noEmit`):** Zero `any` leaks on mart payload types; schema types generated or mirrored from Pydantic mart contracts.
  2. **Component & Chart Unit Tests:**
     - Render tests for metric cards, monorepo attribution badge (`"Monorepo-level GitHub metric"` for the 10 flagged npm packages), `UNKNOWN` severity badge (distinct from `LOW` / `0`), and `deps.dev :dependencies` fallback indicator (`404` lag -> `:requirements` declared count).
     - Attribution footer renders `deps.dev (CC-BY 4.0)`, `OSV.dev (GHSA/PYSEC CC-BY 4.0, OpenSSF MAL-* Apache 2.0)`, and non-legal-advice license disclaimer.
     - Selection Lab client-side MCDA re-ranking logic produces exact match with Python/DuckDB MCDA outputs for identical weight inputs.
  3. **Zero Hardcoded Mock Data Check:**
     - CI AST/grep gate fails if `src/` or `app/` imports fixture/mock package metrics outside `*.test.ts(x)` or `__tests__/`; all pages must consume build-time static JSON marts from `public/data/` (or configured CDN manifest).

---

### Layer 10 — End-to-End Tests (Playwright Against Static Export)
- **Scope:** Full browser verification against the actual `next build` (`output: 'export'`) static bundle served over a local HTTP server (`npx serve out/`), simulating zero backend / zero MacBook runtime.
- **Mandatory Coverage (All 7 Pages):**
  1. **Page 1 — Technology Market Overview (`/`):** KPI summary tiles populated, `latest_valid.json` / `manifest.json` snapshot date visible, zero `NaN`/`undefined` strings, zero console/page errors, zero failed network requests (`status >= 400`).
  2. **Page 2 — Repository Explorer (`/repositories` & `/repositories/[ecosystem]/[package_slug]`):** Displays all 48 packages (`24 npm + 24 PyPI`), ecosystem filter (`npm`/`pypi`), category filter, search works for `@angular/core` (`at-angular--core`), `@nestjs/core` (`at-nestjs--core`), and `torch`. Tested on regular (`fastapi`), scoped (`@nestjs/core`), monorepo (`next` showing monorepo badge), and lagged (`deps.dev` fallback notice) packages.
  3. **Page 3 — Ecosystem Health (`/ecosystems`):** Verifies side-by-side npm vs. PyPI distributions, license fragmentation breakdown, and `180d` vs `18mo` retention disclosures.
  4. **Page 4 — Dependency Intelligence (`/dependencies` & `/dependencies/[ecosystem]/[package_slug]`):** Verifies bounded depth-2 graph, Dimension A (active version exposure) vs Dimension B (historical profile), `UNKNOWN` severity isolation pill, `deps.dev` `404` `:requirements` fallback, and safe upgrade version display.
  5. **Page 5 — Technology Benchmarking (`/benchmarks`):** Verifies category cohorts (`dim_benchmark_group`), side-by-side peer comparison, and retention-window caveat (`180-day PyPI` vs `18-month npm`).
  6. **Page 6 — Technology Selection Lab (`/selection-lab`):** Manipulates MCDA criterion weight sliders, asserts total weight auto-normalizes/validates to `100%` (`1.0`), verifies live table re-ranking updates deterministically, and scenario presets (`BALANCED`, `SECURITY_FIRST`, `ADOPTION_FIRST`, `MAINTENANCE_FIRST`, `ENTERPRISE_COMPLIANCE`) load cleanly.
  7. **Page 7 — Data & Research (`/research`):** Displays `fact_data_quality_result` summary, Category 1–4 historical rules, 3-row cohort replacement audit, and functional `.xlsx` / Parquet download links (`HEAD`/`GET` returns `200` and valid content-type).

---

### Layer 11 — Deployment Smoke Tests (Live Cloudflare Pages)
- **Scope:** Post-deploy verification executed automatically by GitHub Actions after Cloudflare Pages deployment completes.
- **Mandatory Checks:**
  1. **Route Availability:** `HTTP 200` on `/`, all 7 static routes (`/`, `/repositories`, `/ecosystems`, `/dependencies`, `/benchmarks`, `/selection-lab`, `/research`), `/data/v1/manifest.json`, and `/data/v1/health.json` (plus `HTTP 200` on `.xlsx` download URL in Cloudflare R2 / GitHub Releases).
  2. **Freshness Assertion:** `manifest.json` `snapshot_date` equals current scheduled UTC date (or within `< 26 hours` SLA), `pipeline_status == "PROMOTED"`, and `universe_count == 48`.
  3. **Cloudflare Pages Hard Limit Check:** Automated pre-deploy & post-build manifest check asserting **every single file** in `out/` is strictly **`< 25 MiB` (`26,214,400` bytes)** (fail threshold set at `20 MiB` safety ceiling) and total file count is `< 20,000` (expected `< 500` files).
  4. **Zero Broken External Artifact Links:** `HEAD` check on external `.xlsx` and Gold Parquet release/R2 URLs returns `200`/`302`.

---

### Layer 12 — Security, Privacy & Dependency Tests
- **Scope:** Supply-chain vulnerability hygiene, PII exclusion, secret prevention, and safe query/header enforcement.
- **Mandatory Checks:**
  1. **Dependency Vulnerability Scanning:**
     - Python: `uv run pip-audit --strict` (blocks `CRITICAL`/`HIGH` known CVEs in lockfile).
     - Node.js: `npm audit --audit-level=high` (blocks `HIGH`/`CRITICAL` runtime vulnerabilities; dev-only exceptions documented with justification).
  2. **Secret Scanning:**
     - `gitleaks` (or `detect-secrets`) on every PR and pre-commit; fails if any `ghp_`, `github_pat_`, AWS/R2 key, or private key pattern appears. Verify zero personal PATs exist in workflow YAML (only `${{ secrets.GITHUB_TOKEN }}`).
  3. **PII / Contributor Email Stripping:**
     - Automated test against GitHub `/commits` and `/contributors` Bronze/Silver transforms asserting **zero personal email addresses** (`@gmail.com`, `@users.noreply.github.com`, or regex `[\w.+-]+@[\w-]+\.[\w.-]+`) are persisted anywhere in Silver, Gold, JSON marts, or `.xlsx` exports. Only anonymized/public login handles or aggregate counts (`top_1_share`, `top_3_share`) are allowed.
  4. **HTTP Security Headers & CORS (`_headers` on Cloudflare Pages / FastAPI):**
     - Assert `Content-Security-Policy` (no `unsafe-eval`, restricted `script-src 'self'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`.
     - FastAPI CORS restricts origins explicitly (no wildcard `*` with credentials).
  5. **Parameterized SQL Enforcement:**
     - `bandit` / static AST rule (`S608`) banning f-strings/string concatenation in `duckdb.execute(...)`; all dynamic values bound via `?` / `$param` placeholders.

---

### Layer 13 — Performance, Memory & Accessibility Tests
- **Scope:** Protect the 8 GB Apple M3 development baseline and guarantee responsive, accessible public UX.
- **Mandatory Checks:**
  1. **DuckDB RAM Ceiling (`< 1.0 GB`):**
     - Dedicated benchmark test running full 48-package (plus depth-2 `<= 2,500` nodes/root expansion simulation up to 25,000 graph edges) Bronze -> Silver -> Gold -> Marts pipeline with `PRAGMA memory_limit='1GB'; PRAGMA threads=4; PRAGMA preserve_insertion_order=false;`.
     - Monitor process RSS (`psutil` / `/usr/bin/time -l` on macOS, `/usr/bin/time -v` on Linux); assert peak Python+DuckDB RSS `< 1.0 GB` (`1,024 MiB`) and DuckDB `duckdb_memory()` never exceeds `1GB`.
  2. **Node.js Heap Ceiling (`< 1.0 GB`):**
     - Execute `NODE_OPTIONS="--max-old-space-size=1024" npm run build` cleanly in CI; assert zero OOM / heap allocation failures.
  3. **Query & Export Latency:**
     - Gold Parquet view queries complete in `< 250 ms` P95; `.xlsx` generation completes in `< 10 s`; static JSON mart total bundle `< 10 MB`.
  4. **Accessibility & Lighthouse Gate:**
     - `@axe-core/playwright` on all 7 pages asserting **0 critical/serious WCAG 2.1 AA violations** (color contrast `>= 4.5:1`, keyboard slider focus on Selection Lab, semantic table headers).
     - Lighthouse CI thresholds on static export: `Performance >= 90`, `Accessibility >= 95`, `Best Practices >= 95`, `SEO >= 90`.

---

## 3. Measurable Phase 3 Acceptance Criteria

| ID | Acceptance Criterion | Target / Threshold | Verification Layer(s) | Blocking? |
|---|---|---|---|---|
| **AC-01** | **Package Universe Coverage** | Exactly `48/48` approved packages (`24 npm + 24 PyPI`, including `@angular/core`, `@nestjs/core`, `torch`; excluding `angular`, `nestjs`, `pytorch`) present with `48/48` valid `dim_repository` mappings. | L3, L4, L10 | **Yes** |
| **AC-02** | **Upstream Contract Fidelity & Zero-Network PR CI** | `100%` of PR unit/contract/SQL/integration tests pass offline (`--disable-socket`) using sanitised Phase 1 fixtures. | L1, L2, L4, L5 | **Yes** |
| **AC-03** | **OSV Alias Deduplication & `UNKNOWN` Isolation** | `2.00x` PyPI duplicate inflation eliminated (`django` clusters = `162`, not `324`); `0` `UNKNOWN`-severity advisories imputed as `0.0` or `LOW`; `MAL-*` flagged `CRITICAL_EXPOSURE`. | L1, L3, L6 | **Yes** |
| **AC-04** | **`deps.dev` Lag & PyPI Downloads Safety** | `404` on `:dependencies` never recorded as `0` deps (recorded `NULL` + `:requirements` fallback); PyPI `info.downloads = -1` rejected `100%`; `180d` vs `18mo` window documented in data & UI. | L2, L3, L10 | **Yes** |
| **AC-05** | **Historical Integrity (Categories 1–4)** | Zero pre-`T0` rows in Category 3/4 snapshot fact tables; `0` fabricated star/risk backfills; partition idempotency verified on re-runs. | L3, L4, L5 | **Yes** |
| **AC-06** | **MCDA Analytical Soundness** | Criteria weights sum to `1.0 ± 1e-9`; monotonicity & Pareto dominance tests pass `100%`; zero AI/LLM calls anywhere in codebase. | L1, L6 | **Yes** |
| **AC-07** | **7-Sheet Excel Reconciliation** | Pure Python audit passes (`0` banned functions, `0` PivotTables); Ubuntu CI LibreOffice `calculateAll()` produces `0` `None` caches, `0` `#REF!/#NAME?/#VALUE!` errors, and `<= 1e-6` delta vs DuckDB Gold. | L7 | **Yes** |
| **AC-08** | **8 GB Apple M3 Resource Envelope** | ETL DuckDB configured `memory_limit='1GB'`, `threads=4`, peak RSS `< 1.0 GB`; `next build` succeeds under `NODE_OPTIONS="--max-old-space-size=1024"`. | L13 | **Yes** |
| **AC-09** | **Static-First Public Demo & All 7 Pages** | Cloudflare Pages serves all 7 Next.js pages (`HTTP 200`) with MacBook powered off; every static asset `< 25 MiB` (target `< 20 MiB`); Playwright + Axe WCAG AA pass `100%`. | L9, L10, L11, L13 | **Yes** |
| **AC-10** | **Zero-Credential & PII Security Posture** | Zero personal PATs/paid keys; `gitleaks`, `pip-audit`, `npm audit`, parameterized SQL checks pass; `0` personal email addresses in Silver/Gold/UI/Excel. | L12 | **Yes** |

---

## 4. Release Promotion Gate (`latest_valid.json` Atomic Cutover)

Scheduled cloud ingestion runs write into an **isolated staging prefix** (`staging/runs/{run_id}/`) and **never** overwrite live production pointers or Cloudflare Pages `data/latest_valid.json` until every automated gate passes.

### 4.1 Gate Evaluation Pipeline
1. **Staging Materialization:** Run Bronze -> Silver -> Gold -> DuckDB Views -> JSON Marts -> 7-sheet `.xlsx` -> LibreOffice `calculateAll()` inside staging.
2. **DQ Rule Execution (`fact_data_quality_result`):** Execute all blocking checks and persist one row per check `(run_id, rule_id, severity, status, observed_value, threshold_value)`.
3. **Blocking Gate Matrix (ANY `FAIL` aborts promotion):**
   - `GATE-01 (Universe Completeness)`: `count(distinct package_id in fact_package_snapshot) == 48` (`24 npm`, `24 PyPI`).
   - `GATE-02 (Source Availability Floor)`: At least `>= 90%` (`>= 44/48`) packages succeeded HTTP `200`/`304` across core registry + OSV + deps.dev endpoints; **zero** total outage of an entire source (`0/48` GitHub or `0/48` OSV blocks promotion, preserving prior valid snapshot while alerting via GitHub Actions status).
   - `GATE-03 (Semantic Guardrails)`: `0` rows with `PyPI downloads < 0`; `0` rows where `deps_status == '404_LAG'` has `resolved_node_count == 0`; `0` rows where `severity_bucket == 'UNKNOWN'` has non-null `cvss_base_score`; `0` PII email regex matches.
   - `GATE-04 (MCDA & Referential Integrity)`: `0` orphan FKs across Gold tables; `0` `NaN`/`Inf` scores; `sum(weights) == 1.0` for all scenarios.
   - `GATE-05 (Excel & Asset Limits)`: LibreOffice recalculation returns `0` formula errors and `<= 1e-6` reconciliation delta; all static export files `< 25 MiB` (`< 20 MiB` soft cap).
4. **Atomic Pointer Swap vs. Quarantine:**
   - **If ALL Blocking Gates `PASS`:**
     1. Publish Gold ZSTD Parquet + verified `.xlsx` to release/R2 storage under `run_id`.
     2. Atomically update `manifest.json` and `latest_valid.json` (containing `run_id`, `snapshot_date`, `promoted_at_utc`, `sha256` checksums of all marts and `.xlsx`, `universe_count=48`, `dq_summary`).
     3. Trigger Cloudflare Pages deploy and run Layer 11 smoke check.
   - **If ANY Blocking Gate `FAILS`:**
     1. **Do NOT modify `latest_valid.json`** — live public users continue seeing the last known-good snapshot uninterrupted.
     2. Persist failing `fact_data_quality_result` diagnostics and quarantine log artifact in GitHub Actions (`retention-days: 14`).
     3. Exit workflow non-zero so maintainers receive GitHub failure notification (while keeping the anti-60-day-disable lightweight heartbeat/log mechanism independent of broken data promotion).
