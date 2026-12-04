# OpenSource Radar — System Architecture & Data Flow

**Document:** `SYSTEM_ARCHITECTURE.md`  
**Phase:** Phase 2 — Architecture Design & Technical Contracts (Stream A1)  
**Status:** Architecture & Specification Only (No Production Code)  
**Target Universe:** 48 Validated Packages (`24 npm + 24 PyPI`, including `@angular/core`, `@nestjs/core`, `torch`)  
**Baseline Constraints:** Zero AI/LLM APIs · Zero Paid APIs · Zero Mandatory Personal PATs · 8 GB Apple M3 Local Ceiling · 24/7 Public Read-Only Demo Independent of Developer Hardware

---

## 1. Architecture Overview

OpenSource Radar is a **static-first, deterministic open-source intelligence platform** built around a **batch Medallion lakehouse (`Raw -> Bronze -> Silver -> Gold`)** compiled in **GitHub Actions** and served globally via **Cloudflare Pages** and **GitHub Releases** (with optional **Cloudflare R2** for CORS-enabled Parquet range access).

The core architectural thesis is the **strict separation of batch intelligence compute from zero-maintenance read serving**:

1. **Automated Cloud Ingestion & Transformation (GitHub Actions):**
   - Scheduled workflows run unattended in GitHub Actions (public repository, unmetered Linux runner minutes) using only public unauthenticated endpoints (`deps.dev` v3, `OSV.dev` v1, `registry.npmjs.org`, `api.npmjs.org`, `pypi.org` JSON & PEP 691 Simple API, `pypistats.org`) and the ephemeral, zero-secret **`GITHUB_TOKEN`** (`1,000 req/hr` per repo) for GitHub REST enrichment.
   - Raw HTTP responses are archived as immutable `.json.gz` payloads alongside HTTP provenance sidecars (`source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `pipeline_run_id`), then transformed through **Bronze -> Silver -> Gold** ZSTD-compressed Parquet partitions using **Python 3.12/3.13 (pinned via `uv`)**, **PyArrow**, and **DuckDB** (`memory_limit='1GB'`, `threads=4` locally; bounded in CI).
2. **Deterministic Analytics, Workbook Generation & Validation:**
   - All scoring, ranking, dependency blast-radius calculation (`depth <= 2`, `<= 2,500` nodes/root), OSV alias connected-component clustering, and multi-criteria selection evaluations are **100% deterministic and mathematical**—zero LLMs, zero generative AI, and zero heuristics hidden behind black-box models.
   - From the Gold Parquet marts and read-only `radar.duckdb` analytical views, the build stage exports:
     1. **Precomputed Static JSON API Artifacts** (`< 25 MiB` per file, versioned with an atomic manifest pointer).
     2. **7-Sheet Executive & Analyst `.xlsx` Workbook** built with `openpyxl` (`INDEX`/`MATCH` + `SUMIFS`, explicit formula-driven Scenario Matrix, zero PivotTables) and **validated via LibreOffice headless (`oDoc.calculateAll()`) on Ubuntu CI** to populate cached formula values and assert zero `#REF!`/`#NAME?`/`#VALUE!` errors.
     3. **Versioned Gold Parquet & `radar.duckdb` Snapshot Artifacts** published to **GitHub Releases** (with SHA-256 checksums).
3. **Zero-Cost, Always-On Public Serving (Cloudflare Pages + Releases):**
   - A static **Next.js (`output: 'export'`, React, TypeScript, Tailwind CSS)** web application is compiled against the validated static JSON artifacts and deployed to **Cloudflare Pages** (unlimited static bandwidth, global edge CDN, zero server sleep/cold starts).
   - A lightweight `manifest.json` / run-state commit on `main` (only on clean promotion) prevents GitHub's **60-day commit-inactivity schedule auto-disable** without bloating Git history with `.parquet` or `.json.gz` binaries.
   - Public visitors browse, filter, compare benchmarks, run client-side scenario weighting, and download the pre-validated `.xlsx` workbook **24/7 even when the developer's MacBook is switched off**.
4. **Optional Local / Thin-Backend FastAPI Mode (Contract Parity):**
   - For local analyst workflows or an optional future thin server, a stateless single-worker **FastAPI** service (`uvicorn --workers 1`) queries the exact same **Gold Parquet / read-only `radar.duckdb`** (`read_only=True`) using parameterized SQL and emits the **exact same JSON response schemas** as the static JSON generator.

---

## 2. Mermaid Diagrams

### 2.1 System Context Diagram

```mermaid
flowchart LR
    subgraph Upstream["External Public Data Sources (Zero Paid APIs)"]
        GH["GitHub REST API v3 (GITHUB_TOKEN 1,000 req/hr)"]
        DD["deps.dev API v3 (Unauth, CC-BY 4.0)"]
        OSV["OSV.dev API v1 (Unauth, CC-BY 4.0 / Apache-2.0)"]
        NPM["npm Registry & Downloads API (Unauth, 18-mo window)"]
        PYPI["PyPI JSON + PEP 691 Simple & pypistats.org (Unauth, 180-day window)"]
    end

    subgraph CICD["GitHub Actions (Unattended Cloud Compute)"]
        PIPE["Scheduled Ingestion, Medallion ETL, Scoring, Excel + LibreOffice CI"]
    end

    subgraph Storage["Versioned Artifact & Release Plane"]
        REPO["GitHub Repo (Code + Lightweight manifest.json)"]
        RELEASES["GitHub Releases (Gold Parquet, radar.duckdb, 7-Sheet .xlsx, SHA256)"]
        R2["Optional Cloudflare R2 (CORS Range Parquet for Browser/External Tools)"]
    end

    subgraph PublicEdge["Cloudflare Pages (24/7 Static CDN)"]
        CDN["Next.js Static App (output: 'export') + Precomputed JSON API"]
    end

    subgraph Consumers["Users & Local Analyst Mode"]
        VISITOR["Public Read-Only Visitors (Zero Login, MacBook Off)"]
        ANALYST["Local Analyst / Optional FastAPI Thin Service (8 GB M3 or 512 MB Container)"]
    end

    Upstream -->|"HTTPS GET/POST + ETag"| PIPE
    PIPE -->|"Atomic Manifest Commit (Anti-60d Disable)"| REPO
    PIPE -->|"Release Assets + Checksums"| RELEASES
    PIPE -.->|"Optional Sync"| R2
    PIPE -->|"Static Bundle Deploy (<25 MiB/file)"| CDN
    VISITOR -->|"HTTPS Read-Only"| CDN
    VISITOR -->|"Direct .xlsx / Parquet Download"| RELEASES
    RELEASES -->|"Hydrate Read-Only Gold Snapshots"| ANALYST
    ANALYST -->|"Same JSON Contracts (Localhost)"| VISITOR
```

### 2.2 Container / Component Diagram

```mermaid
flowchart TD
    subgraph IngestionLayer["1. Ingestion CLI (osr-ingest)"]
        FETCH["Async/Rate-Paced HTTP Client (ETag, gzip, Retry/Backoff)"]
        RAW_W["Immutable Raw Writer (.json.gz + Provenance Sidecar)"]
        BRONZE_W["Streaming Bronze Parquet Writer (PyArrow)"]
    end

    subgraph WarehouseLayer["2. DuckDB / Parquet Medallion Engine (osr-warehouse)"]
        NORM["Deterministic Normalizers (Repo URLs, 4-Way PyPI License, Monorepo Flags)"]
        OSV_C["OSV Alias Connected-Component Clusterer (2.00x Dedup + Severity Recovery)"]
        DEP_G["Bounded Dependency Graph Builder (depth<=2, <=2500 nodes, :requirements fallback)"]
        SILVER_GOLD["Silver & Gold ZSTD Parquet Materializer (23 Canonical Tables)"]
        DUCK["Read-Only radar.duckdb Analytical Views (1GB RAM, 4 Threads)"]
    end

    subgraph ComputeExport["3. Deterministic Scoring, Excel & Static Export"]
        SCORE["Deterministic Scoring & Selection Engine (Zero AI/LLM)"]
        XLSX["openpyxl 7-Sheet Builder + Pre-Flight Audit + LibreOffice CI Calc Gate"]
        SJSON["Static JSON API Generator (Contract-Locked Marts <25 MiB)"]
        GATE["Atomic Promotion Gate & LKG Pointer Manager"]
    end

    subgraph ServingLayer["4. Serving Applications"]
        NEXT["Next.js Static App (output: 'export', React, TS, Tailwind)"]
        FASTAPI["Optional FastAPI Service (Read-Only DuckDB, Parameterized SQL)"]
    end

    FETCH --> RAW_W --> BRONZE_W
    BRONZE_W --> NORM --> SILVER_GOLD
    BRONZE_W --> OSV_C --> SILVER_GOLD
    BRONZE_W --> DEP_G --> SILVER_GOLD
    SILVER_GOLD --> DUCK
    DUCK --> SCORE
    SCORE --> SILVER_GOLD
    DUCK --> XLSX
    DUCK --> SJSON
    XLSX --> GATE
    SJSON --> GATE
    SILVER_GOLD --> GATE
    GATE -->|"Promoted Static JSON"| NEXT
    GATE -.->|"Promoted Gold Parquet / radar.duckdb"| FASTAPI
    FASTAPI -.->|"Optional Local/Thin API Mode"| NEXT
```

### 2.3 End-to-End Data Flow Diagram (Raw Fetch to Atomic Publication)

```mermaid
flowchart TD
    A["Trigger: GitHub Actions Cron / Manual Dispatch"] --> B["Load Seed Universe (48 Packages) & Prior ETag / LKG State"]
    B --> C["HTTP Fetch with ETag / If-None-Match & gzip"]
    C --> D{"HTTP Status?"}
    D -->|"304 Not Modified"| E["Emit Carry-Forward Provenance Pointer (unchanged_etag=true)"]
    D -->|"200 OK"| F["Compute payload_sha256 & Store Immutable Raw .json.gz"]
    D -->|"403 / 404 / 429 / 5xx"| G["Log Error in dim_ingestion_run & Trigger Source Fallback Policy"]

    E --> H["Bronze Parquet Staging (Provenance Envelope + Raw Structs)"]
    F --> H
    G --> H

    H --> I["Silver Normalization, OSV Alias Clustering & Quarantine Routing"]
    I --> J["Gold Deterministic Scoring, Rankings & Selection Evaluations"]
    J --> K["Build Read-Only radar.duckdb Views + Precomputed Static JSON"]
    J --> L["Generate 7-Sheet .xlsx (openpyxl) -> LibreOffice headless calculateAll()"]

    K --> M{"Atomic Promotion Quality Gate (fact_data_quality_result + LibreOffice Zero Errors)?"}
    L --> M

    M -->|"PASS"| N["Write Release Artifacts (Gold Parquet, .xlsx, radar.duckdb) + SHA256"]
    N --> O["Atomically Swap LKG Pointer & Commit manifest.json"]
    O --> P["Build & Deploy Next.js Static Export to Cloudflare Pages"]

    M -->|"FAIL (Corrupt / Critical Threshold Breach)"| Q["Abort Promotion: Keep Previous LKG Pointer Untouched & Alert via CI Summary"]
```

---

## 3. Component Responsibilities

Each software module has a single, well-bounded contract so local debugging on an 8 GB Apple M3 and headless execution in GitHub Actions share identical code paths.

| Module / Package | Primary Inputs | Primary Outputs | Core Responsibilities |
| :--- | :--- | :--- | :--- |
| **`osr-ingest`** *(Ingestion CLI)* | `validated_package_universe.csv` (48 packages), `repository_mapping.csv`, prior `etag_cache.json` | Raw `.json.gz` + JSON sidecars, Bronze Parquet partitions, `dim_ingestion_run` | Executes rate-paced HTTP `GET`/`POST` across all 6 upstream surfaces; enforces `GITHUB_TOKEN` auth header for GitHub REST (`1,000 req/hr`), `Accept-Encoding: gzip`, `If-None-Match` conditional polling, strict URL encoding (`%40nestjs%2Fcore`), and `payload_sha256` hashing. Streams one package/batch at a time without buffering full packuments (`42.23 MiB` `prisma`) in RAM. |
| **`osr-warehouse`** *(Medallion Engine)* | Bronze Parquet, prior Silver/Gold LKG state | Silver & Gold ZSTD Parquet (23 canonical tables), `radar.duckdb` views | Enforces DuckDB bounds (`memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`). Runs deterministic URL/monorepo/license normalizers, OSV `aliases` connected-component deduplication + severity recovery (`UNKNOWN` preserved, never `0`), bounded `deps.dev` graph traversal (`depth <= 2`, `<= 2,500` nodes/root) with explicit `:dependencies` lag tracking (`:requirements` / prior-resolved fallback), and routes malformed rows to quarantine + `fact_data_quality_result`. |
| **`osr-scoring`** *(Deterministic Scoring Engine)* | Silver normalized facts, `dim_selection_criteria`, `dim_selection_scenario`, `dim_benchmark_group` | Gold `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `fact_benchmark_ranking_snapshot`, `fact_selection_evaluation` | Computes transparent, reproducible numeric subscores and composite scores using pure mathematical formulas (no LLMs). Strictly separates **Dimension A (Active Version Exposure)** from **Dimension B (Historical Advisory Context)** and enforces Category 1–4 historical separation (no pre-`T0` backfilling of current-state counts or scores). |
| **`osr-excel`** *(Workbook Exporter & Validator)* | Gold Parquet / `radar.duckdb` read-only views | 7-sheet `.xlsx` workbook (`OpenSource_Radar_Snapshot_YYYY-MM-DD.xlsx`) | Generates deterministic `openpyxl` workbooks using `INDEX`/`MATCH` + `SUMIFS` (no unprefixed `XLOOKUP`, no PivotTables), an explicit formula-driven Scenario Matrix, `openpyxl.chart` visuals, and precomputed summary values. Executes pure-Python formula lint locally and LibreOffice UNO/headless `oDoc.calculateAll()` + `data_only=True` zero-error assertion in Ubuntu CI. |
| **`osr-static-export`** *(Static JSON Generator)* | Gold Parquet / `radar.duckdb` read-only views, Pydantic v2 contract schemas | Versioned static JSON tree (`public/data/v1/...`), `manifest.json` | Serializes precomputed JSON endpoints matching the exact API schema contract (overview KPIs, package directory, per-package deep dives, dependency graphs, advisory clusters, benchmark comparisons, selection scenarios, data quality & freshness metadata). Verifies every single file is strictly `< 25 MiB` (Cloudflare Pages limit) and total files `< 20,000`. |
| **`osr-publish`** *(Promotion Gate & Publisher)* | Staged Gold Parquet, `.xlsx`, `radar.duckdb`, static JSON, `fact_data_quality_result` | GitHub Release assets + `sha256sums.txt`, atomic `LKG` pointer & `manifest.json` commit | Evaluates blocking quality assertions before any public surface changes. If all gates pass, publishes release binaries, atomically updates the `LKG` dataset pointer, commits lightweight `manifest.json` to `main` (preventing GitHub Actions 60-day schedule auto-disable), and triggers Cloudflare Pages deployment. |
| **`web/`** *(Next.js Static App)* | Static JSON marts (`output: 'export'`) or optional FastAPI base URL | Static HTML/CSS/JS bundle deployed to Cloudflare Pages | Read-only interactive dashboard (React, TypeScript, Tailwind CSS) supporting ecosystem filtering, benchmark comparison, client-side deterministic weight simulation matching `dim_selection_scenario`, stale-source warning badges, `180d` vs `18mo` window disclosures, monorepo attribution badges, and `.xlsx`/Parquet release download links. |
| **`api/`** *(Optional FastAPI Service)* | Read-only Gold Parquet / `radar.duckdb` (`read_only=True`) | HTTP JSON responses (+ optional dynamic `.xlsx` if ever enabled) | Thin stateless contract server (`uvicorn --workers 1`, DuckDB `memory_limit='256MB'` in 512 MB cloud tiers or `1GB` locally). Uses parameterized DuckDB SQL and shares the exact Pydantic v2 response models used by `osr-static-export`. Not required for the 24/7 public demo. |

### 3.1 Canonical Silver & Gold Table Allocation Across Components

All warehouse transformations converge on the **23 canonical Silver/Gold tables** partitioned cleanly to avoid small-file proliferation (`ecosystem={npm|pypi}/` for dimensions/events; `ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/` for daily snapshots):

- **Core & Governance Dimensions (10):** `dim_ecosystem`, `dim_package`, `dim_technology_category`, `dim_benchmark_group`, `dim_repository`, `dim_vulnerability`, `dim_data_source`, `dim_ingestion_run`, `dim_selection_criteria`, `dim_selection_scenario`.
- **Event, Graph, Bridge & Quality Facts (6):** `fact_package_release` (Category 1), `fact_dependency_declaration` (`deps.dev :requirements` / registry manifests), `fact_resolved_dependency_edge` (`deps.dev :dependencies`), `fact_dependency_graph_snapshot`, `bridge_package_advisory` (alias-clustered), `fact_data_quality_result`.
- **Snapshot, Metrics, Risk, Benchmark & Selection Marts (7):** `fact_repository_snapshot` (Category 3), `fact_package_snapshot` (Category 3), `fact_adoption_metrics_daily` (Category 1 windowed), `fact_ecosystem_health_snapshot` (Category 4), `fact_dependency_risk_snapshot` (Category 4), `fact_benchmark_ranking_snapshot` (Category 4), `fact_selection_evaluation` (Category 4).

---

## 4. Technology Decisions & Alternatives

| Layer | Chosen Technology | Rationale & Verified Evidence | Considered Alternatives & Rejection Reason |
| :--- | :--- | :--- | :--- |
| **Language & Env Manager** | **Python `3.12` / `3.13` pinned via `uv`** (`.python-version`) | Core packages (`duckdb 2.0.1`, `pyarrow 26.0.1`, `pydantic-core 2.50.5`, `fastapi`, `openpyxl`, `uvicorn`) resolved in `283ms` via `uv`. Pinning `3.12`/`3.13` ensures binary wheel parity on macOS `arm64` + Linux `x86_64` CI and avoids `3.14` extension/C-compile lag. | **Host Python `3.14.3` unpinned:** Risk of source builds for secondary C/Rust packages (`orjson`, `numpy`, `uvloop`) and free-threaded `3.14t` DuckDB caveats. **Poetry/Conda:** Slower resolution, heavier footprint on 8 GB M3. |
| **Analytical Engine & Storage** | **DuckDB + ZSTD Parquet (PyArrow)** | `DuckDB v2.0.0` compressed `10,000` synthetic rows to `20 KB` ZSTD Parquet and runs sub-second SQL views directly over Hive-partitioned Parquet without a daemon process. Explicit `memory_limit='1GB'`, `threads=4` prevents OOM against DuckDB's `6.3 GiB` default. | **Apache Spark / PySpark:** Rejected—JVM driver/executors burn `1.5–4+ GB` RAM for `< 100 MB` datasets. **Postgres / Paid Cloud DB:** Rejected—violates zero-cost constraint (Render Free Postgres deletes after 30 days). |
| **Streaming / Scheduling** | **GitHub Actions `on: schedule` (Batch Cron)** | Public repos receive unmetered Linux runner minutes and `GITHUB_TOKEN` (`1,000 req/hr`). Natural fit for daily/weekly registry polling. | **Apache Kafka / Redpanda:** Rejected—persistent JVM/broker clusters cannot run within ephemeral free tiers or 8 GB M3 alongside dev tools. |
| **Container Orchestration** | **None (Direct `uv` + CI Runners)** | Zero idle RAM overhead locally and zero infrastructure management. | **Kubernetes (`k3s`/`kind`/Docker Desktop):** Rejected—consumes `2–4 GB` idle RAM on 8 GB M3 and violates zero-cost hosting. |
| **Scoring & Analytics** | **Deterministic Python / DuckDB SQL** | Reproducible, auditable, explainable formulas with versioned `scoring_model_version`. | **LLMs / AI APIs:** Strictly forbidden (cost, non-determinism, API keys, hallucination risk). |
| **API / Serving Topology** | **Precomputed Static JSON + Optional FastAPI** | Static JSON delivers zero-sleep, unlimited-bandwidth reads on Cloudflare Pages; optional FastAPI (`--workers 1`) shares identical Pydantic contracts for local analysis or future dynamic `.xlsx` filtering. | **Always-On Render/Railway Backend Only:** Rejected as primary—Render Free sleeps after 15 min (`30–60s` cold start), caps bandwidth at `5 GB/mo`, and restricts RAM to `512 MB` with ephemeral disk. |
| **Frontend Framework** | **Next.js (`output: 'export'`), React, TypeScript, Tailwind CSS** | Compiles to pure static HTML/JS/CSS (`NODE_OPTIONS="--max-old-space-size=1024"` locally) with strict TypeScript contracts and zero runtime Node server. | **Streamlit / Gradio (HF Spaces):** Sleeps after 48h, `30s` cold reboot, less control over bespoke interactive analytical UI and static edge caching. |
| **Public Hosting & Artifact Store** | **Cloudflare Pages + GitHub Releases (+ Optional R2)** | Cloudflare Pages provides **unlimited bandwidth**, global CDN, no cold starts (`< 25 MiB`/file, `< 20,000` files). GitHub Releases stores binaries up to `2 GB/asset` without bloating Git history. Optional R2 (`10 GB/mo` free) adds CORS range requests if browser DuckDB-WASM is added later. | **Vercel Hobby:** Prohibited for any commercial/monetizable usage under Hobby ToS. **GitHub Pages:** `100 GB/mo` soft bandwidth limit and `1 GB` site cap. |
| **Excel Generation & Validation** | **`openpyxl` + Ubuntu CI LibreOffice Headless** | `openpyxl 3.1.5` generates deterministic 7-sheet `.xlsx` with `INDEX`/`MATCH` + `SUMIFS`. Ubuntu CI installs `libreoffice-calc` to execute `oDoc.calculateAll()` and verify zero `#REF!`/`#NAME?`/`#VALUE!` errors, overcoming `openpyxl`'s lack of a formula evaluator. | **`openpyxl` PivotTables / `XLOOKUP`:** Rejected—`openpyxl` cannot create/refresh Pivot caches, and unprefixed `XLOOKUP` fails in older Excel and LibreOffice `< 24.8`. **Excel COM:** Windows-only. |

---

## 5. External Dependencies & Phase 1 Caveats

Every ingestion and transformation pipeline **must** encode the empirical Phase 1 boundaries rather than assuming idealized API behavior:

| External Source | Auth & Quota | Verified Phase 1 Caveats & Binding Architectural Mitigations |
| :--- | :--- | :--- |
| **GitHub REST API v3** (`api.github.com`) | Ephemeral `GITHUB_TOKEN` in CI (`1,000 req/hr`); unauth `60 req/hr` (local dev blocked from loops) | 1. **Unverified Live Repo Payloads:** In Phase 1, shared-IP `60/hr` was already exhausted (`0/60`, HTTP `403`); therefore **live `HTTP 200`/`304`/`404` repo payloads remain `Not verified`** and must be validated in the first post-reset / CI integration smoke test (`HEAD 200` on all 48 `github.com/{owner}/{repo}` slugs was verified in R4, including `facebook/react` `301 -> react/react`).<br>2. **Rejected Endpoints:** GraphQL (`0/hr` unauth), `/stats/*` (`202` cold cache, `422` >= 10,000 commits), and `/stargazers` (`~40k` star cap) are **REJECTED**. Use `/repos/{owner}/{repo}` (already embeds `topics`, `license`, `archived`, `stargazers_count`, `forks_count`), `/languages`, `/releases`, `/contributors?per_page=10&anon=1`, `/commits?per_page=100&since=7d` (`~240 req/week` across 48 repos).<br>3. **Conditional `304` Rule:** `304 Not Modified` is rate-limit-exempt **only when authenticated** (`Authorization: Bearer $GITHUB_TOKEN`).<br>4. **Monorepo Distortion:** `10/24` npm packages live in monorepos (`packages/*`, e.g., `react`, `@angular/core`, `@nestjs/core`, `vite`, `prisma`); surface `monorepo_directory` and render an explicit *"Monorepo-level GitHub metric"* badge in UI/Excel. |
| **deps.dev API v3** (`api.deps.dev/v3`) | Unauthenticated (dynamic `429` throttling, `CC-BY 4.0` attribution required) | 1. **`:dependencies` ~3+ Week Freshness Lag:** `:dependencies` returned `HTTP 404` for every tested release published after `2026-11-10` while `GetPackage`/`GetVersion`/`:requirements` returned `200`. **Never treat `404` as zero dependencies** and **never silently substitute `:requirements` for resolved graphs**. Track `dependency_resolution_status` (`RESOLVED | REQUIREMENTS_FALLBACK | PRIOR_VERSION_CARRY | UNAVAILABLE`) explicitly.<br>2. **URL & Marker Rules:** Strictly percent-encode scoped npm names (`%40nestjs%2Fcore`), canonicalize PyPI names per PEP 503 (`scikit-learn`), note npm `:dependencies` includes `optionalDependencies` & excludes `dev`/`peer`, and PyPI evaluates generic 64-bit Linux PEP 508 markers excluding `extra == "..."`.<br>3. **Scorecards:** Join `relatedProjects[]` to `GET /v3/projects/{id}` (may be missing or >100 days old). |
| **OSV.dev API v1** (`api.osv.dev/v1`) | Unauthenticated (zero documented rate limit; `CC-BY 4.0` + `Apache 2.0` `MAL-*` attribution) | 1. **2.00x PyPI Duplication:** Package queries return both `GHSA-*` and `PYSEC-*` for the same CVE (e.g., `PyPI/django`: `324` raw -> `162` unique clusters). **Mandatory:** Build connected components over `id` + `aliases[]` before counting or scoring.<br>2. **Missing Severity (`31.3%–39.2%` PyPI):** Recover CVSS/severity from `aliases` siblings inside the cluster; if still absent across the cluster, store severity as **`UNKNOWN`**—**never coerce missing severity to `0` risk**.<br>3. **Transport & Semantics:** Ecosystem names are case-sensitive (`"npm"`, `"PyPI"`); fetch `/v1/querybatch` then hydrate changed `modified` IDs via `/v1/vulns/{id}` over HTTP/2 (avoids HTTP/1.1 `32 MiB` cap). Separate **Dimension A (Active Exposure)** from **Dimension B (Historical Baggage)**. |
| **npm Registry & Downloads** (`registry.npmjs.org`, `api.npmjs.org`) | Unauthenticated | 1. **Packument Size:** Full packuments reach `42.23 MiB` (`prisma`, `9,458` releases). Always send `Accept-Encoding: gzip` (`87%–92%` reduction) + `ETag` (`304`) and stream-parse.<br>2. **Abbreviated Metadata Trap:** `application/vnd.npm.install-v1+json` strips `time`, `repository`, `license`, `maintainers`; do not use it for Silver metadata (`/{pkg}/latest` or gzipped full packument only).<br>3. **Downloads API:** Bulk comma-separated queries return **`HTTP 400`** when scoped packages (`@angular/core`, `@nestjs/core`) are included—fetch scoped packages individually. Window is capped at **`~18 months`** (`1–3` day lag).<br>4. **Edge Cases:** Handle `next` bare repo shorthand (`vercel/next.js`), `prisma` RC-tagged-as-`latest` (`8.0.0-rc.40`) & `prisma-cli` redirect. |
| **PyPI & pypistats.org** (`pypi.org`, `pypistats.org`) | Unauthenticated | 1. **`info.downloads = -1` REJECTED:** Hardcoded `-1` on 25/25 tested packages. Use **`pypistats.org/api/packages/{pkg}/recent`**, explicitly disclosing its **`180-day` retention window** vs npm's `18-month` window.<br>2. **Deprecated `releases` Key:** Use **PEP 691/700 Simple JSON** (`application/vnd.pypi.simple.v1+json`) for `upload-time` and `yanked` status (`15/24` packages have yanked historical releases, e.g., `polars` `67/435`), paired with `/pypi/{pkg}/{ver}/json` (`97%` smaller than full `/json`).<br>3. **4-Way License & URL Edge Cases:** Handle PEP 639 `license_expression`, full-text `info.license`, short string, and `classifiers`-only (`seaborn`); extract `tensorflow/tensorflow` from `Download` URL `/tags` subpath. |
| **48-Package Seed Universe & Historical Boundaries** | Static curated CSVs | 1. **Verified Replacements:** `npm:@angular/core` (replaces EOL `angular`), `npm:@nestjs/core` (replaces abandoned `nestjs`), `pypi:torch` (replaces placeholder `pytorch`).<br>2. **Zero Pre-`T0` Fabrication:** Category 1 events (`npm.time`, `upload-time`, `OSV.published`, windowed downloads) backfill cleanly; Category 2/3/4 metrics (`stars`, `forks`, `open_issues`, `yanked` transition dates, composite Radar scores) are **strictly forward-only from `T0`**. |

---

## 6. Failure Modes & Recovery Paths

Because public APIs experience transient outages, rate throttling, and upstream lag, OpenSource Radar enforces a **Fail-Safe Carry-Forward + Atomic Last-Known-Good (LKG) Promotion** model. Partial or corrupted runs **never** overwrite published public outputs.

### 6.1 Upstream & Pipeline Failure Matrix

| Failure Mode | Detection Signal | Immediate Pipeline Behavior | Recovery & Public UX Behavior |
| :--- | :--- | :--- | :--- |
| **Single-run upstream API failure** *(e.g., `pypistats.org` `503` or GitHub `403` for 1 run)* | HTTP `>= 400` / timeout recorded in `dim_ingestion_run` & `fact_data_quality_result` | Retry with exponential backoff + jitter (max 3 attempts). If still failing for a non-critical source or subset, carry forward prior LKG values for that entity/source with `source_status = CARRIED_FORWARD` and original `fetched_at_utc`. | Promotion succeeds **only if** critical coherence checks pass; UI and Excel display a **Stale Source Badge** (e.g., *"PyPI downloads: cached from 2026-12-03"*) alongside exact data age. |
| **Multi-run sustained outage** *(e.g., `pypistats.org` or `deps.dev` down `>= 3` consecutive runs)* | Consecutive `CARRIED_FORWARD` age exceeds `MAX_STALE_HOURS` (e.g., `72h` warning, `168h` degraded) | Pipeline continues refreshing healthy sources (e.g., OSV + npm + PyPI releases) while flagging affected source as `STALE` / `DEGRADED` in `fact_data_quality_result`. | Adoption/dependency panels show amber `STALE (>72h)` banner and exclude stale metrics from "latest daily delta" comparisons rather than emitting `0` or `NaN`. |
| **`deps.dev :dependencies` `404` lag on new release** | HTTP `404` on `:dependencies` while `GetVersion` / `:requirements` returns `200` | Do **not** retry indefinitely or emit `0` dependencies. Record `dependency_resolution_status = REQUIREMENTS_FALLBACK` (declared direct deps from `:requirements`) and retain last resolved transitive graph from prior version with `resolved_for_version` lineage. | UI/Excel displays *"Pending deps.dev graph resolution for vX.Y.Z; showing declared requirements + prior resolved graph (vX.Y.W)"*. |
| **Upstream schema drift / malformed JSON** | Pydantic / PyArrow contract validation error | Route offending package payload to `quarantine/` table; log row-level failure in `fact_data_quality_result`. | If quarantined count `<= 2` packages and core universe coverage `>= 95%`, carry forward LKG for quarantined packages with `DEGRADED` badge; if `> 2` packages or schema contract breaks globally, **halt promotion**. |
| **Excel / LibreOffice validation failure** | Pre-flight Python check or CI `oDoc.calculateAll()` detects `#REF!`, `#NAME?`, `#VALUE!`, or `None` cached formula | Abort `osr-publish` promotion gate before touching LKG pointer or Releases. | Previous LKG `.xlsx`, Gold Parquet, and Cloudflare Pages site remain live and unaffected; CI emits job summary error for maintainer triage. |
| **Cloudflare Pages deploy failure** | `wrangler pages deploy` non-zero exit | Do not advance `manifest.json` LKG pointer on `main` (or revert pointer step if post-release). | Cloudflare Pages automatically continues serving the previous atomic deployment globally with zero downtime. |

### 6.2 Atomic Last-Known-Good (LKG) Promotion Gate

All pipeline outputs are written to an **isolated staging prefix** (`staging/run_id={uuid}/`)—never directly into production paths (`gold/`, `public/data/`, or Cloudflare Pages):

1. **Gate Checks (`osr-publish`):**
   - **Universe Completeness:** All `48/48` validated packages present in `fact_package_snapshot` (either fresh or validly carried forward within SLA).
   - **OSV Integrity:** Zero unclustered PyPI duplicate inflation (`unique_clusters <= raw_osv_records`) and zero coerced `0`-risk scores for `UNKNOWN` severity.
   - **Excel Integrity:** Pure-Python formula lint passed **AND** Ubuntu CI LibreOffice `calculateAll()` passed with `0` error cells and `0` unevaluated (`None`) formula caches.
   - **Asset Bounds:** Every Cloudflare Pages static asset `< 25 MiB`; total file count `< 20,000`.
2. **Atomic Swap:** Only after all gate checks pass does `osr-publish` publish the versioned GitHub Release (`vYYYY.MM.DD-runN`), deploy the static bundle to Cloudflare Pages, and commit the tiny `manifest.json` (`lkg_run_id`, `lkg_snapshot_date`, `release_tag`, per-source `freshness_status`, `sha256sums`) to `main`.
3. **Corruption Immunity:** If any stage crashes mid-run (network drop, OOM, CI runner preemption), staging artifacts are discarded and the public site + LKG Parquet pointer remain 100% intact.

---

## 7. Security & Trust Boundaries

```text
[Trust Zone A: Untrusted External APIs]
   │  HTTPS TLS + Content-Type + Max Payload Size Cap + Pydantic/PyArrow Schema Validation
   ▼
[Trust Zone B: Ephemeral GitHub Actions CI Runner]
   │  - Secrets: ONLY ephemeral secrets.GITHUB_TOKEN (zero personal PATs, zero paid API keys)
   │  - Token Permissions: contents: read (PR/test) | contents: write (scheduled publish only)
   │  - Provenance Sanitization: source_url logged stripped of any query/auth headers
   ▼
[Trust Zone C: Immutable Public Artifacts (GitHub Releases / Cloudflare Pages / R2)]
   │  - Zero secrets, zero internal credentials, SHA-256 checksums for all release downloads
   │  - Static HTML/JS/JSON served read-only over HTTPS
   ▼
[Trust Zone D: Read-Only Public Visitors]          [Trust Zone E: Optional Local/Thin FastAPI]
   - Zero user input reaches SQL or DuckDB           - DuckDB opened strictly read_only=True
   - Zero dynamic DB queries in primary mode         - Strict Pydantic allowlists + parameterized SQL
```

Key security invariants:

1. **Zero Personal PATs & Zero Secrets in Repo/CDN:** No `.env` tokens, personal GitHub PATs, OpenAI/LLM keys, or cloud DB passwords exist anywhere in the codebase, CI environment, or Cloudflare Pages bundle. Scheduled GitHub Actions runs rely exclusively on GitHub's auto-provisioned ephemeral `GITHUB_TOKEN`.
2. **Least-Privilege GitHub Actions Permissions:**
   - Pull-request & CI test workflows declare `permissions: contents: read`.
   - The scheduled ingestion/publish workflow declares minimal scoped permissions (`contents: write` strictly to publish GitHub Releases and commit `manifest.json` on `main`, preventing the 60-day schedule auto-disable) and validates all downloaded payloads as untrusted data (no `eval`, no `pickle`, no arbitrary shell interpolation of upstream strings such as package descriptions or license text).
3. **Static Mode Attack Surface = Zero SQL / Zero Compute:** Because primary public serving uses precomputed static JSON on Cloudflare Pages, public visitor query parameters/filters execute purely in client-side TypeScript over already-sanitized JSON arrays—**no user input ever touches SQL, DuckDB, or a server filesystem**.
4. **Optional FastAPI Trust Boundary:** When running `api/` locally or as an optional thin service:
   - Open `radar.duckdb` strictly in read-only mode (`duckdb.connect(path, read_only=True)`).
   - Validate all route parameters (`ecosystem`, `package_name`, `snapshot_date`, `scenario_id`) via strict Pydantic v2 enums/regex patterns and pass them via **DuckDB parameterized queries (`?` / `$param`)**—never string-formatted SQL.
   - Disable arbitrary query endpoints (`POST /sql` is strictly forbidden); bind `127.0.0.1` by default in local dev; enforce explicit CORS origins and single-worker memory caps.

---

## 8. Developer Environment (8 GB Apple M3) vs. Production Environment

OpenSource Radar is explicitly engineered so a solo maintainer or small student team can develop and run partial/full pipelines safely on an **8 GB Apple M3 MacBook**, while the **public demo operates 24/7 with the MacBook completely powered off**.

| Dimension | Developer Environment (8 GB Apple M3 Baseline) | Production Environment (GitHub Actions + Cloudflare Pages + Releases) |
| :--- | :--- | :--- |
| **Compute & Memory Budget** | `8.0 GiB` unified RAM shared across macOS (`~2.5–3.0 GB`), IDE/Browser (`~1.5–2.0 GB`), and workloads; OS headroom `1.0–1.5 GB`. | GitHub-hosted Ubuntu Linux (`2-core`, `~7 GB` RAM, unmetered public repo minutes); Cloudflare Pages Edge CDN (stateless static serving). |
| **DuckDB Configuration** | `SET memory_limit='1GB'; SET threads=4; SET preserve_insertion_order=false; SET temp_directory='/tmp/osr_duckdb_spill';` *(overrides DuckDB v2.0.0 `6.3 GiB` default)*. | `SET memory_limit='2GB'; SET threads=2;` in GitHub Actions ETL; or `memory_limit='192MB'–'256MB'; threads=1;` if optional FastAPI is deployed on a `512 MB` container. |
| **Python & Node Caps** | Python `3.12`/`3.13` pinned via `uv`; `NODE_OPTIONS="--max-old-space-size=1024"` for `next dev` / `next build`. | Exact same `uv` lockfile (`Python 3.12`/`3.13`) and `NODE_OPTIONS="--max-old-space-size=2048"` (or `1024`) in CI. |
| **GitHub API Access** | Unauthenticated (`60 req/hr` per IP)—**never run full 48-repo unauth loops locally**; develop against captured raw fixtures / `ETag` single-repo tests. | Automated **`secrets.GITHUB_TOKEN` (`1,000 req/hr` per repo)** executes the full 48-repo Tier 1 + Tier 2 collection (`~240 req/week`) in seconds with zero personal PATs. |
| **Excel Validation** | `openpyxl` generates `.xlsx` + pure-Python formula syntax/lint validation (`soffice`/`libreoffice` is not required on macOS). | Ubuntu CI installs `libreoffice-calc` via `apt`, runs headless UNO `oDoc.calculateAll()` + `oDoc.store()`, and verifies `0` formula errors and `0` `None` caches via `openpyxl(..., data_only=True)`. |
| **Artifact & Static Hosting** | Local filesystem `data/{raw,bronze,silver,gold}/`, local `radar.duckdb`, local Next.js preview or optional `uvicorn api.app:app --workers 1`. | **Cloudflare Pages** serves static Next.js + JSON marts (`< 25 MiB`/file, `< 20,000` files, unlimited bandwidth); **GitHub Releases** hosts Gold Parquet, `radar.duckdb`, and `.xlsx` (`<= 2 GB/asset`); optional **R2** for CORS range access. |

### 8.1 How the Public Demo Runs 24/7 With the MacBook Switched Off

1. **Cron Independence:** GitHub Actions triggers the scheduled workflow (`on: schedule`) in GitHub's cloud infrastructure on UTC cadence (e.g., daily package/advisory snapshot + weekly full GitHub Tier 2 enrichment). No local cron, daemon, or tunnel (`ngrok`) ever runs on the developer's MacBook.
2. **Schedule Keepalive:** Each successful scheduled promotion commits a small updated `manifest.json` (`< 5 KB`) to `main`, resetting GitHub's 60-day commit clock so scheduled workflows never silently auto-disable.
3. **Edge Availability:** Cloudflare Pages serves the static Next.js frontend and precomputed JSON directly from global edge POPs with zero server spin-down (`0 ms` cold start) and zero dependency on developer hardware, local Docker containers, or sleeping `512 MB` free-tier web services.
4. **Download Availability:** Public visitors download the latest LibreOffice-validated 7-sheet `.xlsx` workbook and Gold Parquet archives directly from GitHub Releases over HTTPS at any time.
