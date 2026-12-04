# OpenSource Radar — Phase 2 Architecture Decision Register (ADRs)

**Document ID:** `OSR-P2-A7-ADR`  
**Stream:** A7 — Quality Engineering, Security & ADR Coordinator  
**Phase:** Phase 2 — Architecture Design & Technical Contracts (Specification Only)  
**Date (UTC):** `2026-12-04`  
**Status Summary:** 14 Accepted Decisions (`ADR-001` through `ADR-014`) binding for Phase 3 implementation.

---

## 1. ADR Index

| Decision ID | Title | Topic Area | Status |
|---|---|---|---|
| **ADR-001** | Medallion Storage Architecture: Immutable Raw `.json.gz`, Parquet Zones & Stateless DuckDB Views | Storage Architecture | Accepted |
| **ADR-002** | Scheduled GitHub Actions Orchestration, Anti-60-Day Guard & Atomic `latest_valid.json` | Ingestion Orchestration | Accepted |
| **ADR-003** | Curated 48-Package Seed Universe & Cohort Replacement Policy (`24 npm + 24 PyPI`) | Package Universe Boundaries | Accepted |
| **ADR-004** | Bounded `deps.dev` `:dependencies` Graph (`depth <= 2`, `<= 2,500` Nodes) + `:requirements` Fallback | Dependency Graph Strategy | Accepted |
| **ADR-005** | `OSV.dev` Alias Connected-Component Deduplication & `UNKNOWN` Severity Preservation | Vulnerability Deduplication | Accepted |
| **ADR-006** | Four-Category Historical Data Separation, Forward-Only `T0` Snapshots & Minimum Snapshot Thresholds | Historical Snapshot Design | Accepted |
| **ADR-007** | Dual-Parity Delivery: Precomputed Static JSON Marts (Public) + Read-Only FastAPI Contract (Local/Optional) | API Delivery | Accepted |
| **ADR-008** | Static Next.js (`output: 'export'`) on Cloudflare Pages + GitHub Releases / R2 Artifact Hosting | Frontend Hosting | Accepted |
| **ADR-009** | 7-Sheet `openpyxl` Workbook (`INDEX`/`MATCH` + `SUMIFS`, Explicit Scenario Matrix, LibreOffice CI Recalc) | Excel Implementation | Accepted |
| **ADR-010** | Strict Hardware Memory Caps (`DuckDB 1GB`/`threads=4`, `Node 1024MB`) & Python `3.12`/`3.13` Pinning via `uv` | Memory & Runtime Pinning | Accepted |
| **ADR-011** | Zero-Credential / Zero-Paid-API Policy with Ephemeral GitHub Actions `GITHUB_TOKEN` | Authentication & Credentials | Accepted |
| **ADR-012** | Deterministic Non-AI Multi-Criteria Decision Analysis (MCDA) & Risk Isolation | Analytical Model | Accepted |
| **ADR-013** | Staging Isolation, `fact_data_quality_result` Quarantine & Release Promotion Gate | Data Quality & Release Gate | Accepted |
| **ADR-014** | Cross-Ecosystem Telemetry Normalization (`pypistats.org` vs `api.npmjs.org`, PEP 691, Monorepo Badges) | Registry & Telemetry Hygiene | Accepted |

---

## 2. Formal Architecture Decision Records

---

### ADR-001

- **Decision ID:** `ADR-001`
- **Title:** Medallion Storage Architecture: Immutable Raw `.json.gz`, Parquet Zones & Stateless DuckDB Views
- **Status:** Accepted
- **Context:** OpenSource Radar ingests heterogeneous JSON payloads from five upstream families (`GitHub`, `deps.dev`, `OSV.dev`, `npm`, `PyPI`/`pypistats.org`). Phase 1 testing showed uncompressed `npm` packuments reach `42.23 MiB` (`prisma`, `9,458` releases) and `PyPI` project JSON reaches `5.96 MiB` (`ruff`), while `DuckDB v2.0.0` compresses `10,000` analytical rows to `20 KB` in `ZSTD` Parquet. Storing monolithic `.duckdb` files in Git causes binary bloat and write-lock contention, whereas querying raw JSON repeatedly wastes CPU/RAM on an 8 GB Apple M3.
- **Options Considered:**
  1. *Monolithic SQLite / Postgres / `.duckdb` database file* as primary storage.
  2. *Raw `.json.gz` only* queried directly via DuckDB `read_json_auto`.
  3. *Medallion Layout*: Immutable Raw `.json.gz` -> Bronze Parquet (envelope + raw fields) -> Silver Parquet (normalized/deduplicated) -> Gold ZSTD Parquet (canonical star/snapshot tables) -> Stateless DuckDB views (`read_parquet(..., hive_partitioning=true, union_by_name=true)`).
- **Chosen Option:** Option 3 — Medallion Layout (`Raw .json.gz` -> `Bronze` -> `Silver` -> `Gold ZSTD Parquet` + stateless DuckDB views).
- **Reasons:**
  - Raw `.json.gz` cuts text payload sizes ~87%–92% (`prisma` `42.23 MiB` -> `5.44 MiB` gzipped) and allows bug recovery/re-parsing without re-hitting rate-limited APIs.
  - Bronze/Silver/Gold Parquet enforces clean separation of ingestion provenance (`source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `run_id`), canonical normalization, and dimensional star schema (`dim_*`, `fact_*`, `bridge_*`).
  - Hive partitioning (`ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/`) on daily snapshots plus unpartitioned/ecosystem-partitioned dimensions avoids the small-file problem and supports additive schema evolution via `union_by_name=true`.
  - Stateless DuckDB views avoid file write-locks between concurrent readers (FastAPI/CLI/export scripts).
- **Trade-offs:** Requires disciplined directory layout, explicit compaction per `(table, ecosystem, snapshot_date)` partition, and external release/R2 archiving for Raw/Bronze beyond rolling retention (`30–90d` Raw, `180d` Bronze) so Git history stays clean.
- **Evidence:** Phase 1 `conceptual_warehouse_design.md` (`10,000` ZSTD rows = `20 KB` on `DuckDB v2.0.0`); `npm_feasibility_report.md` (`prisma` `42.23 MiB` raw / `5.44 MiB` gzipped); `pypi_feasibility_report.md` (`ruff` `5.96 MiB` raw / `1.05 MiB` gzipped).
- **Revisit Conditions:** Revisit if tracked package count grows >100x (`>5,000` packages) where daily partition counts exceed local/CI object listing budgets and require Iceberg/Delta Lake metadata catalogs.

---

### ADR-002

- **Decision ID:** `ADR-002`
- **Title:** Scheduled GitHub Actions Orchestration, Anti-60-Day Guard & Atomic `latest_valid.json`
- **Status:** Accepted
- **Context:** The platform must run unattended even when the developer's 8 GB MacBook is powered off, within zero budget. Local shared-IP GitHub API quota was observed exhausted (`0/60` `HTTP 403`), whereas public GitHub Actions runners provide unmetered Linux minutes and `GITHUB_TOKEN` (`1,000 req/hr`). However, GitHub automatically disables `on: schedule` workflows after 60 consecutive days without repository commits.
- **Options Considered:**
  1. *Local MacBook `launchd`/cron* pushing results manually.
  2. *Render/Railway background worker cron* on free tiers (512 MB RAM, ephemeral disk, limited hours/credits).
  3. *Scheduled GitHub Actions workflows* writing to staging, committing a lightweight `latest_valid.json` / `manifest.json` state pointer on promoted runs (plus lightweight heartbeat metadata commit if upstream unchanged), and publishing artifacts atomically.
- **Chosen Option:** Option 3 — Scheduled GitHub Actions orchestration with staged execution and atomic `latest_valid.json` pointer updates.
- **Reasons:**
  - Public repos get unlimited GitHub Actions Linux minutes and `1,000 req/hr` `GITHUB_TOKEN`, executing all 240 weekly GitHub requests + 48 daily checks in one workflow with zero MacBook dependency.
  - Committing the small JSON `manifest.json` / `latest_valid.json` pointer (never large `.parquet`/`.json.gz` binaries) on promoted scheduled runs prevents the 60-day `on: schedule` auto-disable rule while keeping Git history tiny.
  - Atomic `latest_valid.json` cutover ensures partial/failed upstream runs never corrupt live dashboards.
- **Trade-offs:** GitHub Actions cron schedules experience occasional queue jitter (5–30 minutes); `500 MB` workflow artifact retention requires pushing long-term Parquet/Excel binaries to GitHub Releases or Cloudflare R2.
- **Evidence:** Phase 1 `deployment_comparison.md` (GitHub Actions public limits + 60-day auto-disable rule); `r1_github_report.md` (`0/60` unauthenticated `403` exhaustion vs `1,000 req/hr` `GITHUB_TOKEN`).
- **Revisit Conditions:** Revisit if GitHub alters public Actions free minutes or if ingestion latency SLA tightens below hourly intervals (requiring external cloud scheduler).

---

### ADR-003

- **Decision ID:** `ADR-003`
- **Title:** Curated 48-Package Seed Universe & Cohort Replacement Policy (`24 npm + 24 PyPI`)
- **Status:** Accepted
- **Context:** Attempting to mirror full npm/PyPI registries (millions of packages) is infeasible under 8 GB M3 RAM and unauthenticated/ephemeral rate budgets. Phase 1 R4 live validation of the initial 48-package cohort uncovered 3 broken entries: `npm:angular` (EOL deprecated `1.8.3`, 10 OSV vulns), `npm:nestjs` (2015 `0.0.1` placeholder, missing repository), and `pypi:pytorch` (`1.0.2` official placeholder, missing repo/license, triggers `PYSEC-2026-1856`).
- **Options Considered:**
  1. *Dynamic whole-registry or top-10,000 ingestion*.
  2. *Keep original 48 names verbatim* including placeholders.
  3. *Curated, statically governed 48-package seed universe (`24 npm + 24 PyPI`)* replacing `angular` -> `@angular/core`, `nestjs` -> `@nestjs/core`, and `pytorch` -> `torch` in `dim_package`, governed by a versioned seed manifest (`validated_package_universe.csv`).
- **Chosen Option:** Option 3 — Curated 48-package validated universe (`24 npm + 24 PyPI`), explicitly substituting `@angular/core`, `@nestjs/core`, and `torch`.
- **Reasons:**
  - Live-verified `HTTP 200` across registries, downloads APIs, and `HEAD 200` GitHub `owner/repo` slugs (`48/48`) in Phase 1.
  - Fits comfortably within `48 req/day` + `192 req/week` GitHub budget and `< 1.0 GB` DuckDB RAM.
  - Prevents placeholder packages from distorting category benchmarks (`dim_benchmark_group`, `fact_benchmark_ranking_snapshot`).
- **Trade-offs:** Platform comparisons are bounded to the curated 48-package cohort (plus their depth `<= 2` transitive dependencies) rather than arbitrary user-submitted packages in the static public demo.
- **Evidence:** Phase 1 `validated_package_universe.csv` and `repository_mapping.csv` (`48/48` `HTTP 200` + `HEAD 200` verified; 3 exclusions documented).
- **Revisit Conditions:** Revisit in Phase 4+ if expanding the curated seed list (e.g., to 100–500 packages), provided GitHub `GITHUB_TOKEN` hourly batching (`< 1,000 req/hr`) and DuckDB `< 1 GB` memory tests still pass.

---

### ADR-004

- **Decision ID:** `ADR-004`
- **Title:** Bounded `deps.dev` `:dependencies` Graph (`depth <= 2`, `<= 2,500` Nodes) + `:requirements` Fallback
- **Status:** Accepted
- **Context:** Phase 1 R2 proved two critical `deps.dev` v3 constraints: (1) `:dependencies` returned `HTTP 404 (dependencies not found)` for every tested release published after `2026-11-10` (~3+ weeks lag behind `GetPackage`/`GetVersion`/`:requirements`); (2) `:dependencies` omits npm `devDependencies`/`peerDependencies` and PyPI `extra ==` dependencies, and encodes bundled npm packages using `>` paths (e.g., `npm>12.2.1>@npmcli/agent>agent-base`). Meanwhile, unbounded transitive graph fan-out (`jest@30.5.2`: 324 nodes, 643 edges) risks `GetVersion` burst throttling (`HTTP 429`) and memory exhaustion.
- **Options Considered:**
  1. *Local SemVer/PEP 440 SAT resolution* from raw registry tarballs.
  2. *Unbounded `deps.dev :dependencies` traversal* treating `404` as `0` dependencies.
  3. *Bounded `deps.dev :dependencies` (`depth <= 2`, `<= 2,500` unique nodes/root, cycle detection)* paired with explicit `:requirements` fallback (and optional prior-resolved-version metadata) when `:dependencies` returns `404`.
- **Chosen Option:** Option 3 — Bounded `deps.dev :dependencies` (`depth <= 2`, `<= 2,500` nodes/root) + explicit `:requirements` fallback into `fact_dependency_declaration`, `fact_resolved_dependency_edge`, and `fact_dependency_graph_snapshot`.
- **Reasons:**
  - Distinguishes `HTTP 404` (`graph_status = 'UNRESOLVED_404_FALLBACK'`, `resolved_node_count = NULL`) from genuinely zero-dependency packages (`zod@4.6.7`, `react@19.3.1` with `nodes.length == 1`).
  - Preserves declared `dev`/`peer`/`optional`/`extra` counts in `fact_dependency_declaration` even when `:dependencies` is fresh (`200`).
  - `depth <= 2` + `<= 2,500` nodes/root + `visited` set guarantees bounded execution within `1 GB` RAM; bundled `>` paths are flagged `is_bundled=True` and stripped before follow-up `GetVersion` calls; scoped npm names are strictly percent-encoded (`%40nestjs%2Fcore`).
- **Trade-offs:** Transitive vulnerabilities or bloat at `depth >= 3` are excluded from the blast-radius metric, and brand-new releases (`< 3–4 weeks` old) may temporarily show declared `:requirements` counts without full transitive edges.
- **Evidence:** Phase 1 `r2_deps_dev_report.md` (`fastapi@0.162.4` `200` vs `0.162.5..0.165.1` `404`; `transformers@5.20.2` `9` resolved vs `68` extra-gated; `jest@30.5.2` `324` nodes / `643` edges).
- **Revisit Conditions:** Revisit if `deps.dev` eliminates `:dependencies` resolution lag or introduces bulk graph batch endpoints.

---

### ADR-005

- **Decision ID:** `ADR-005`
- **Title:** `OSV.dev` Alias Connected-Component Deduplication & `UNKNOWN` Severity Preservation
- **Status:** Accepted
- **Context:** Phase 1 R3 live testing revealed that un-deduplicated `OSV.dev` queries inflate PyPI vulnerability counts by **2.00x** (`PyPI/django`: 324 raw records for 162 issues; `PyPI/requests`: 16 raw records for 8 issues) because both `GHSA-*` and `PYSEC-*` publish separate records for the same CVE. Furthermore, `39.2%` of `PyPI/django` and `31.3%` of `PyPI/requests` raw records omit both `severity[]` and `database_specific.severity`, and `npm/axios` contains `MAL-2026-2307` with no severity field at all.
- **Options Considered:**
  1. *Count raw `OSV.dev` records* and default missing CVSS to `0.0` (`LOW`).
  2. *Filter to `GHSA-*` only*, dropping `PYSEC-*` and `MAL-*`.
  3. *Undirected Alias Connected-Component Clustering* over `id` + `aliases[]`, deterministic severity hierarchy (`CVSS_V4` -> `CVSS_V3` -> `database_specific.severity` -> `UNKNOWN`), explicit `UNKNOWN` preservation, separate `MAL-*` malicious-release alert, and Dimension A (version-specific active) vs Dimension B (historical profile) split.
- **Chosen Option:** Option 3 — Alias connected-component clustering in `dim_vulnerability` / `bridge_package_advisory` + strict `UNKNOWN` severity preservation and Dimension A/B separation in `fact_dependency_risk_snapshot`.
- **Reasons:**
  - Collapses `GHSA-*` + `PYSEC-*` + `CVE-*` siblings into 1 unique vulnerability cluster (`cluster_id`) while recovering CVSS scores from sibling `GHSA-*` records for ~`31%–39%` of otherwise unrated `PYSEC-*` entries.
  - Keeps `MAL-*` (OpenSSF Malicious Packages, `Apache 2.0`) and unrated advisories visible without silently treating `UNKNOWN` as `0` risk.
  - Excluding `withdrawn` records from active exposure and isolating Dimension A (`django@6.0.8`: 0 active) from Dimension B (`162` historical clusters) prevents punishing mature patched libraries.
  - Fulfills per-source attribution (`CC-BY 4.0` GHSA/PYSEC/NVD, `Apache 2.0` OpenSSF `MAL-*`).
- **Trade-offs:** Requires computing transitive closure (Union-Find/BFS) across fetched OSV records and maintaining an explicit `UNSCORED_EXPOSURE` state in UI/Excel rather than a single flat numeric count.
- **Evidence:** Phase 1 `r3_osv_report.md` (`324 -> 162` `django`, `16 -> 8` `requests`, `39.2%` missing severity on `django`, `MAL-2026-2307` on `axios`, `withdrawn` on `ALEA-2021:4152`, dual `CVSS_V3`+`CVSS_V4` on `GHSA-2gwj-7jmv-h26r`).
- **Revisit Conditions:** Revisit if OSV.dev introduces server-side canonical cluster grouping in `/v1/querybatch`.

---

### ADR-006

- **Decision ID:** `ADR-006`
- **Title:** Four-Category Historical Data Separation, Forward-Only `T0` Snapshots & Minimum Snapshot Thresholds
- **Status:** Accepted
- **Context:** Upstream APIs mix immutable historical events (release timestamps, advisory publication dates, bounded download series) with mutable current-state attributes (GitHub stars, forks, open issues, `yanked`/`deprecated` flags). Mixing them creates analytical leakage (e.g., projecting today's star count backward or fabricating pre-`T0` Radar Risk Scores).
- **Options Considered:**
  1. *Backfill synthetic history* for stars (via `/stargazers` pagination) and risk scores before `T0`.
  2. *Store current state only*, overwriting previous days.
  3. *Strict Four-Category Separation* (`Cat 1` Source Historical Events, `Cat 2` Current-State Metadata, `Cat 3` Forward-Only Snapshots from `T0`, `Cat 4` Derived Historical Metrics) with explicit minimum snapshot thresholds (`min_snapshots >= 1` for point-in-time status, `>= 7` daily/weekly points for 7d/30d velocity deltas, `>= 30` days for trend stability badges).
- **Chosen Option:** Option 3 — Four-Category separation across Gold tables (`fact_package_release` / `fact_adoption_metrics_daily` for Cat 1; `fact_package_snapshot` / `fact_repository_snapshot` for Cat 2->3; `fact_ecosystem_health_snapshot` / `fact_benchmark_ranking_snapshot` / `fact_selection_evaluation` for Cat 4), strictly forward-only from `T0`.
- **Reasons:**
  - Respects GitHub's `/stargazers` 40k cap (`REJECTED`), `pypistats.org` 180-day window, and `api.npmjs.org` 18-month window without fabricating unavailable history.
  - Minimum snapshot thresholds (`NULL` / `"INSUFFICIENT_HISTORY"` badge when `< 7` or `< 30` snapshots post-`T0`) prevent misleading 0% or infinity growth deltas during the first weeks after launch.
  - Emitting daily/scheduled snapshot rows even on HTTP `304 Not Modified` (tagged with `unchanged_etag=true` and `carried_forward_run_id`) keeps time series contiguous.
- **Trade-offs:** Trend charts for Category 3/4 metrics (star delta, risk score trajectory) start sparse at `T0` and mature organically over weeks/months.
- **Evidence:** Phase 1 `historical_data_methodology.md` (Categories 1–4 table, backfill vs non-backfill boundary table); `r1_github_report.md` (`/stargazers` ~40k cap).
- **Revisit Conditions:** Revisit only if an archival historical source (e.g., PyPI BigQuery Linehaul under dedicated funding) is added in a future phase, and even then only for Category 1 download series—never for synthetic Category 3/4 scores.

---

### ADR-007

- **Decision ID:** `ADR-007`
- **Title:** Dual-Parity Delivery: Precomputed Static JSON Marts (Public) + Read-Only FastAPI Contract (Local/Optional)
- **Status:** Accepted
- **Context:** Free-tier backend hosts impose severe constraints: Render Free limits RAM to `512 MB`, bandwidth to `5 GB/mo`, wipes ephemeral disks on restart, and sleeps after 15 minutes (`30–60s` cold start); Railway sleeps after 5–10 minutes (`0.5 GB` RAM). Conversely, interactive Selection Lab weight adjustments and package drilldowns for 48 packages fit in compact JSON marts (`< 5–10 MB` total) computable in the browser, while local M3 users or optional dynamic deployments may still benefit from a FastAPI + DuckDB query layer.
- **Options Considered:**
  1. *Mandatory FastAPI backend on Render/Railway* for all public UI traffic.
  2. *Client-side DuckDB-WASM querying large Parquet files* as the sole query path for every page load.
  3. *Static JSON Marts as primary public runtime + Parity FastAPI Contract* sharing identical Pydantic schemas and MCDA/DuckDB Gold definitions for local inspection or optional Phase 3+ server deployment.
- **Chosen Option:** Option 3 — Precomputed Static JSON Marts for public demo + Parity FastAPI Contract (`memory_limit='256MB'`, `--workers 1` if hosted).
- **Reasons:**
  - Eliminates cold-start UX failures (`30–60s`), `512 MB` server OOMs, and Render's `5 GB/mo` bandwidth cap for public visitors.
  - Selection Lab MCDA weight math is pure linear/normalized scoring over 48 rows—evaluating instantaneously in TypeScript with mathematical parity verified against Python/DuckDB in Layer 9 tests.
  - Maintaining the FastAPI OpenAPI/Pydantic parity contract enables local DuckDB exploration and clean future migration if user-submitted packages are ever added.
- **Trade-offs:** Public static demo cannot evaluate arbitrary packages outside the 48-package universe or generate custom server-filtered `.xlsx` files on the fly (mitigated by providing the pre-built interactive 7-sheet `.xlsx` workbook with Scenario Matrix).
- **Evidence:** Phase 1 `deployment_comparison.md` (Render `512 MB`/`5 GB`/15-min sleep vs Cloudflare Pages unlimited static bandwidth).
- **Revisit Conditions:** Revisit if Phase 4+ introduces user-uploaded `package.json`/`requirements.txt` dynamic SBOM scanning requiring server-side live OSV/deps.dev lookups.

---

### ADR-008

- **Decision ID:** `ADR-008`
- **Title:** Static Next.js (`output: 'export'`) on Cloudflare Pages + GitHub Releases / R2 Artifact Hosting
- **Status:** Accepted
- **Context:** The public read-only demo must remain online when the developer's MacBook is off, incur `$0` cost, and serve all 7 frontend pages plus downloadable Gold Parquet and `.xlsx` artifacts. Vercel Hobby prohibits commercial use (`Verified through official documentation`), GitHub Pages has a `100 GB/mo` soft bandwidth limit and `100 MB` file cap, while Cloudflare Pages offers **unlimited static bandwidth**, zero cold starts, and `25 MiB` per-file / `20,000`-file limits.
- **Options Considered:**
  1. *Vercel Hobby* (strictly non-commercial ToS, 2 cron limit).
  2. *GitHub Pages* (`100 GB/mo` soft cap, Git-bloat risk if committing binaries).
  3. *Cloudflare Pages* (`output: 'export'` static Next.js + JSON marts `< 20 MiB` safety cap) + *GitHub Releases / Cloudflare R2* (for Gold Parquet archives and `.xlsx` downloads, keeping large binaries out of Git history).
- **Chosen Option:** Option 3 — Cloudflare Pages for static Next.js frontend + JSON marts, paired with GitHub Releases (and optional Cloudflare R2 if browser CORS range-requests are needed) for Parquet/`.xlsx` artifacts.
- **Reasons:**
  - Unlimited static bandwidth, global edge CDN, and zero commercial-use ambiguity compared to Vercel Hobby.
  - Keeps Git repository clean (`< 100 MB`) by never committing `.parquet` or `.json.gz` dumps to Git history.
  - Enforcing `< 20 MiB` per file (safely below Cloudflare Pages' `25 MiB` hard limit) is automatically verified in Layer 11 smoke tests.
- **Trade-offs:** Cloudflare Pages free tier allows `500` builds/month and `1` concurrent build, requiring daily (not hourly) deploys and explicit `_headers` configuration for CSP/security headers.
- **Evidence:** Phase 1 `deployment_comparison.md` (Cloudflare Pages `25 MiB`/file, `20,000` files, unlimited bandwidth; Vercel Hobby non-commercial clause).
- **Revisit Conditions:** Revisit if static JSON marts exceed `20 MiB` per file (split by ecosystem/page or move large chunks to R2 with CORS).

---

### ADR-009

- **Decision ID:** `ADR-009`
- **Title:** 7-Sheet `openpyxl` Workbook (`INDEX`/`MATCH` + `SUMIFS`, Explicit Scenario Matrix, LibreOffice CI Recalc)
- **Status:** Accepted
- **Context:** Stakeholders require a downloadable, auditable Excel workbook (`.xlsx`) reflecting Gold metrics and interactive what-if weight sensitivity. Phase 1 R5 proved `openpyxl 3.1.5` writes formulas as strings only with **no calculation engine** (leaving cached values `None`), cannot create PivotTables/PivotCharts from scratch, and that unprefixed `XLOOKUP` fails with `#NAME?` in LibreOffice `< 24.8` and Excel `< 2021`. Furthermore, `soffice`/`libreoffice` is not installed on the baseline M3 MacBook.
- **Options Considered:**
  1. *`openpyxl` with `XLOOKUP` + programmatic PivotTables*, shipped un-recalculated.
  2. *CSV-only export* (no formulas or sensitivity modeling).
  3. *7-sheet `openpyxl` workbook* using `INDEX`/`MATCH`, `SUMIFS`, `AVERAGEIFS`, `IFERROR`, explicit formula-driven Scenario Matrix, precomputed summary columns alongside live formulas, zero PivotTables, standard `openpyxl.chart` visuals, pure Python formula syntax audit, and **Ubuntu CI LibreOffice headless `oDoc.calculateAll()` + `data_only=True` numerical reconciliation (`<= 1e-6`)**.
- **Chosen Option:** Option 3 — 7-sheet `openpyxl` architecture with compatibility-safe formulas and Ubuntu CI LibreOffice recalculation.
- **Reasons:**
  - `INDEX`/`MATCH` + `SUMIFS` evaluate identically across Excel 2016+, Excel 365, Google Sheets, and all LibreOffice versions without `_xlfn.` namespace breakage.
  - Ubuntu CI LibreOffice `calculateAll()` populates all cached formula values before artifact publication so Apple QuickLook, `pandas.read_excel`, and previewers never show blank/zero KPIs.
  - Explicit 2D Scenario Matrix replaces fragile `<f t="dataTable">` / Scenario Manager metadata and allows live user weight edits in Excel.
  - Pre-aggregated DuckDB summary tables + `openpyxl.chart` charts eliminate PivotTable dependency completely.
- **Trade-offs:** Local MacBook `pytest` runs only Stage 7A (pure Python syntax/banned-function audit) unless LibreOffice is installed locally, deferring full cached-value verification (Stage 7B) to Ubuntu GitHub Actions CI.
- **Evidence:** Phase 1 `excel_feasibility_report.md` (`openpyxl 3.1.5` no-calc behavior, `_xlfn.XLOOKUP` LibreOffice `24.8+` boundary, PivotTable limitation, `which soffice libreoffice` absent on M3).
- **Revisit Conditions:** Revisit if local macOS developer setup standardizes on `brew install --cask libreoffice` or if dynamic server-filtered `.xlsx` generation is later added via FastAPI.

---

### ADR-010

- **Decision ID:** `ADR-010`
- **Title:** Strict Hardware Memory Caps (`DuckDB 1GB`/`threads=4`, `Node 1024MB`) & Python `3.12`/`3.13` Pinning via `uv`
- **Status:** Accepted
- **Context:** Local development runs on an 8 GB Apple M3 (`8,589,934,592` bytes unified RAM). Phase 1 live testing proved `DuckDB CLI v2.0.0` defaults to `memory_limit = 6.3 GiB` and `8` threads, which starves macOS + IDE + Next.js (`~4.5–5.0 GB` baseline) and triggers swap thrashing/OOM. Although `duckdb 2.0.1` (`cp312-abi3`) and `pyarrow 26.0.1` resolved on host `Python 3.14.3` via `uv`, secondary C/Rust extensions and free-threaded `3.14t` builds introduce wheel/extension risk.
- **Options Considered:**
  1. *Default DuckDB settings (`6.3 GiB`) + host Python `3.14.3`*, or *Spark/Kafka/Kubernetes* microservices.
  2. *Bounded single-node runtime*: Pin Python `3.12`/`3.13` via `uv` (`.python-version` + `uv.lock`), enforce DuckDB `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`, explicit `temp_directory` spill, streaming batch JSON processing, `NODE_OPTIONS="--max-old-space-size=1024"`, and **explicitly reject Spark, Kafka, and Kubernetes**.
- **Chosen Option:** Option 2 — Strict bounded single-node runtime with `uv`-pinned Python `3.12`/`3.13`, `1GB` DuckDB cap, `1024MB` Node heap cap, and explicit rejection of Spark/Kafka/K8s.
- **Reasons:**
  - Verified on M3 host that `100,000`-row aggregations and `ZSTD` Parquet exports run cleanly under `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`.
  - Streaming one package / small batch at a time keeps `42.23 MiB` `prisma` packument parsing from accumulating heap bloat.
  - Pinning Python `3.12`/`3.13` via `uv` guarantees Linux CI and macOS `arm64` binary wheel parity for all extensions.
  - Rejecting Spark/Kafka/K8s saves `2–4+ GB` idle RAM and keeps the project operable by a solo maintainer/student team.
- **Trade-offs:** Pipeline steps must execute sequentially or in small bounded batches (`50–100` entities) rather than loading full multi-package raw corpora into memory simultaneously.
- **Evidence:** Phase 1 `duckdb_hardware_feasibility.md` (`DuckDB v2.0.0` `6.3 GiB` default vs `1GB`/`4`-thread benchmark; `uv` wheel check; 8 GB unified memory budget table).
- **Revisit Conditions:** Revisit memory limits only if minimum developer/CI hardware baseline increases above 16 GB RAM and dataset scale exceeds single-node DuckDB out-of-core capacity (`>50 GB` Parquet).

---

### ADR-011

- **Decision ID:** `ADR-011`
- **Title:** Zero-Credential / Zero-Paid-API Policy with Ephemeral GitHub Actions `GITHUB_TOKEN`
- **Status:** Accepted
- **Context:** OpenSource Radar forbids paid APIs and mandatory personal user PATs/API keys. However, Phase 1 R1 observed unauthenticated GitHub REST API shared-IP exhaustion (`0/60` `HTTP 403` on `/repos/facebook/react`), documented `graphql.limit = 0`, and confirmed that unauthenticated `304 Not Modified` responses are not guaranteed quota-exempt (`Verified through official documentation`; live unauth `200`/`304` repo payloads remain `Not verified` due to exhaustion).
- **Options Considered:**
  1. *Require personal GitHub PATs* in `.env` or repo secrets.
  2. *Use unauthenticated GitHub REST loops* locally and in CI.
  3. *Zero personal PATs / zero paid APIs*: Use **only public unauthenticated APIs** for `deps.dev`, `OSV.dev`, `npm`, `PyPI`, and `pypistats.org`; for GitHub REST (`GET /repos/{owner}/{repo}`, `/languages`, `/releases`, `/commits?since=...`, `/contributors?per_page=10&anon=1`), use **GitHub Actions' auto-provisioned ephemeral `GITHUB_TOKEN`** (`1,000 req/hr`, read-only metadata scope) in scheduled CI, and enforce staggered `48 req/hr` pacing (treating `304` as consuming quota) for optional offline/local developer runs. Reject `/graphql`, `/stats/*`, and `/stargazers`.
- **Chosen Option:** Option 3 — Zero personal credentials; ephemeral `GITHUB_TOKEN` in Actions CI for public repo collection + strict endpoint allowlist.
- **Reasons:**
  - `GITHUB_TOKEN` is ephemeral per workflow run, requires zero user secrets or PAT provisioning, provides `1,000 req/hr` (`16.7x` unauth), and unlocks quota-exempt `304` conditional caching.
  - Explicitly rejecting `/graphql` (`0` unauth), `/stats/*` (`202` cold cache / `422 >= 10k` commits), and `/stargazers` (`~40k` cap) eliminates quota traps.
  - Local developers can run offline fixture tests (`L1–L9`, `L12–L13`) with zero credentials and zero network calls.
- **Trade-offs:** GitHub live `200`/`304` repo payload schemas still require one post-reset live capture verification run at the start of Phase 3 (`PHASE1_FINAL_REPORT.md` §18.1); `GITHUB_TOKEN` stays `1,000 req/hr`, bounding collection to ~`<500` repos without a GitHub App.
- **Evidence:** Phase 1 `r1_github_report.md` (`0/60` exhaustion, `403` `Varnish`, `1,000 req/hr` Actions docs, `304` auth requirement) and `data_source_matrix.csv`.
- **Revisit Conditions:** Revisit if package universe expands beyond `~300` distinct GitHub repositories per hourly window (at which point a dedicated read-only GitHub App installation token—still avoiding personal PATs—would be evaluated).

---

### ADR-012

- **Decision ID:** `ADR-012`
- **Title:** Deterministic Non-AI Multi-Criteria Decision Analysis (MCDA) & Risk Isolation
- **Status:** Accepted
- **Context:** Users need transparent, reproducible technology evaluation, dependency risk scoring, and what-if ranking in both the web Selection Lab and the 7-sheet Excel workbook without AI/LLM black boxes.
- **Options Considered:**
  1. *LLM-generated qualitative summaries or heuristic black-box scoring*.
  2. *Simple unweighted average* across raw metrics (vulnerable to scale distortion and missing=zero bias).
  3. *Deterministic Weighted-Sum / Log-Scaled MCDA Model* persisted in `dim_selection_criteria`, `dim_selection_scenario`, `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `fact_benchmark_ranking_snapshot`, and `fact_selection_evaluation`, with strict missing-data isolation (`NULL` / `UNKNOWN` never treated as `0`) and explicit formula parity across Python, DuckDB, TypeScript, and Excel.
- **Chosen Option:** Option 3 — Deterministic, formula-transparent MCDA model with explicit missing-value isolation.
- **Reasons:**
  - Zero AI/LLM dependencies; every score is 100% reproducible across DuckDB SQL, TypeScript Selection Lab sliders, and Excel `SUMIFS`/`INDEX-MATCH` formulas (`<= 1e-6` reconciliation).
  - Separates orthogonal pillars (`Adoption Health`, `Maintenance Velocity`, `Dependency Blast Radius`, `Active Security Exposure`) so missing data in one signal (e.g., missing OpenSSF Scorecard on `fastapi`) reduces data completeness coverage rather than falsely inflating or zeroing risk.
  - Enforces mathematical monotonicity, `sum(weights) == 1.0`, and deterministic tie-breaking.
- **Trade-offs:** Linear weighted-sum MCDA assumes additive compensability between criteria; mitigated by hard security/deprecation guardrails (e.g., `MAL-*` or `DEPRECATED` surfaced as explicit warning flags alongside composite scores).
- **Evidence:** Phase 1 `r3_osv_report.md` (§7 explainable non-AI security exposure); `excel_feasibility_report.md` (§2.4 Scenario Matrix).
- **Revisit Conditions:** Revisit only if domain requirements demand non-compensatory outranking (e.g., ELECTRE/TOPSIS), noting any change must preserve full Excel formula parity.

---

### ADR-013

- **Decision ID:** `ADR-013`
- **Title:** Staging Isolation, `fact_data_quality_result` Quarantine & Release Promotion Gate
- **Status:** Accepted
- **Context:** Unattended scheduled ingestion runs can encounter transient upstream outages (`HTTP 429`/`503`), schema drift, incomplete 48-package pulls, or broken Excel formula caches. Overwriting production marts directly would break the public Cloudflare Pages demo.
- **Options Considered:**
  1. *Write directly to production Gold/JSON paths* on each cron run.
  2. *Best-effort partial updates* mixing yesterday's packages with today's failed packages silently.
  3. *Staging Isolation + `fact_data_quality_result` Gate + Atomic `latest_valid.json` Promotion*: Every run writes to `staging/runs/{run_id}/`, records all DQ checks in `fact_data_quality_result`, and promotes `latest_valid.json` **only** when all blocking gates (`48/48` universe, `>= 90%` source success, zero semantic violations, `<= 1e-6` Excel LibreOffice reconciliation, `< 25 MiB` assets) pass.
- **Chosen Option:** Option 3 — Staging isolation with `fact_data_quality_result` enforcement and atomic `latest_valid.json` pointer cutover.
- **Reasons:**
  - Guarantees the public demo never displays broken metrics, `-1` PyPI downloads, `404`-as-zero dependencies, or un-deduplicated OSV counts.
  - Provides full auditability in `dim_ingestion_run` and `fact_data_quality_result` (surfaced on Page 7 Methodology & Data Quality).
- **Trade-offs:** Prolonged outage of a required upstream API (`> 10%` packages failing) pauses public snapshot updates (holding the last valid snapshot) until resolved.
- **Evidence:** Phase 1 `PHASE1_FINAL_REPORT.md` §15 Risk Register; `recommended_architecture_constraints.md` §2.2.
- **Revisit Conditions:** Revisit source availability floor (`>= 90%`) if a third-party optional source like `pypistats.org` experiences chronic downtime—allowing optional degradation flag for `pypistats.org` while keeping registry + OSV + deps.dev strictly blocking.

---

### ADR-014

- **Decision ID:** `ADR-014`
- **Title:** Cross-Ecosystem Telemetry Normalization (`pypistats.org` vs `api.npmjs.org`, PEP 691, Monorepo Badges)
- **Status:** Accepted
- **Context:** Phase 1 R4 uncovered severe cross-ecosystem asymmetries: (1) PyPI `/pypi/{pkg}/json` `info.downloads` is hardcoded to `-1` (`25/25` packages) and `releases` is deprecated in favor of PEP 691 `/simple/{pkg}/`; (2) `pypistats.org` retains `180 days` vs `api.npmjs.org`'s `18 months` (and `api.npmjs.org` bulk comma queries return `HTTP 400` on scoped `@angular/core`, `@nestjs/core`); (3) PyPI licenses split across 4 metadata locations (`license_expression`, `info.license` text/string, `classifiers`, missing); (4) `10/24` npm packages reside in monorepos (`packages/react`, `packages/core`, `packages/next` etc.) and `prisma` tags `8.0.0-rc.40` as `latest`.
- **Options Considered:**
  1. *Compare raw download totals directly* across npm and PyPI, use `/pypi/{pkg}/json` `releases`, and aggregate monorepo GitHub stars identically to standalone repos.
  2. *Normalize & Annotate Explicitly*: Reject `PyPI info.downloads = -1` permanently; use `pypistats.org` (`180d`) + single-package `api.npmjs.org` calls (aligned on common `30d`/`90d`/`180d` comparison windows in `fact_adoption_metrics_daily`); use PEP 691 Simple JSON (`application/vnd.pypi.simple.v1+json`) for file/release upload timestamps; apply deterministic 4-tier license cascade; flag `is_monorepo` + `monorepo_directory` in `dim_package`/`dim_repository` and UI badges; flag `is_prerelease_latest` (`prisma`).
- **Chosen Option:** Option 2 — Explicit cross-ecosystem normalization and monorepo/window attribution.
- **Reasons:**
  - Eliminates `-1` download corruption, `HTTP 400` scoped bulk download failures, and deprecated PyPI `releases` reliance.
  - Prevents misleading cross-ecosystem comparisons by aligning benchmark comparisons on `30d`/`180d` windows while retaining npm's `18-month` trend series in npm-specific views.
  - Protects `@angular/core`, `@nestjs/core`, `react`, `svelte`, `nuxt`, `vite`, `prisma`, `jest`, `vitest`, and `tailwindcss` from misleading readers into thinking repo-wide stars/commits belong solely to the sub-package (`"Monorepo-level GitHub metric"` badge).
- **Trade-offs:** `pypistats.org` is a community API over PyPI Linehaul with higher throttling/uptime risk than PyPI Fastly CDN; mitigated by Bronze/Silver snapshot caching and graceful stale-carry-forward labeling.
- **Evidence:** Phase 1 `r4_package_registries/` (`validated_package_universe.csv`, `repository_mapping.csv`, `npm_feasibility_report.md`, `pypi_feasibility_report.md`, `cross_ecosystem_comparison.md`).
- **Revisit Conditions:** Revisit PyPI download ingestion if zero-billing access to `bigquery-public-data.pypi.file_downloads` becomes available under project governance.
