# OpenSource Radar — Public Deployment & CI/CD Architecture (Phase 2)

**Stream:** A6 — Backend, Frontend & Public Deployment Architect  
**Status:** Phase 2 Architecture & Specification (No Application Code)  
**Date (UTC):** `2026-12-04`  
**Scope:** Verified Platform Limits, Zero-MacBook Public Deployment Topology, Atomic Artifact Promotion (`latest_valid.json`), Rollback & 60-Day Keepalive Mechanisms, Budget Math, and CI/CD Workflows.

---

## 1. Verified Official Service Limits & Comparison Baselines

All limits below were verified against official platform documentation on **`2026-12-04`** (combining Phase 1 R5 verification and live Phase 2 documentation checks).

| Platform / Tier | Compute & Memory Limits | Storage, File & Artifact Limits | Bandwidth & Operations Quotas | Sleep, Schedule & Operational Caveats | Role in OpenSource Radar |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cloudflare Pages (Free)** | Static edge CDN + optional Pages Functions (`100,000 req/day`, **`10 ms` CPU/invocation** on Workers Free) | **`25 MiB` max single file size**; **`20,000` files max per site** (Free; `100,000` on Paid); **`500` builds/month**; `1` concurrent build; `20 min` max build | **Unlimited** static asset bandwidth & static requests | Global edge CDN; **zero cold starts**; files `> 25 MiB` must live on external CORS object storage (e.g., R2) | **SELECTED: Primary Public Web & Static JSON API Host** |
| **Cloudflare R2 (Free Tier)** | Object storage (S3-compatible API; custom domain or `r2.dev` public bucket) | **`10 GB-month`** Standard storage/mo free (Infrequent Access has no free tier) | **Zero (`$0.00`) egress fees**; **`1,000,000` Class A ops/mo** (writes/lists); **`10,000,000` Class B ops/mo** (reads/HEAD) | Explicit **bucket CORS policy** required (`PutBucketCors` / dashboard) for browser `fetch()` or DuckDB-WASM HTTP range requests | **SELECTED: CORS-Enabled Parquet / DuckDB / Snapshot Archive Store** |
| **GitHub Actions (Public Repo)** | Standard Linux/macOS/Windows runners; **unlimited / unmetered minutes** on public repos; **`6 hours`** max job duration | **`10 GB`** default repository cache storage (LRU eviction); **`500 MB`** free GitHub Actions/Packages storage quota on Free accounts; **`90 days`** default artifact retention (configurable `1–90` days) | **`GITHUB_TOKEN` = `1,000 req/hr` per repo** (`304` rate-limit-exempt only when authenticated); expires at job end | **CRITICAL: `on: schedule` cron workflows auto-disable after `60` consecutive days with no repository commits**; top-of-hour schedule jitter | **SELECTED: Scheduled Ingestion, DuckDB/Parquet Build, LibreOffice Excel Recalc & CI/CD** |
| **GitHub Releases (Public Repo)** | Static release download distribution | **`< 2 GiB` (`2 GB`)** max per individual release asset; up to **`1,000`** assets per release; unlimited cumulative release size | **Unlimited** release download bandwidth | **No native browser CORS headers** (`302` redirect to `objects.githubusercontent.com` blocks browser JS `fetch()`); suitable for direct `<a download>` links and CLI fetches | **SELECTED: Versioned `.xlsx` & `.tar.zst` Human/CLI Release Downloads** |
| **Vercel (Hobby)** *(Baseline)* | Serverless Functions (`250 MB` uncompressed bundle; `4.5 MB` request body cap); `45 min` max build | **`100 MB`** CLI source upload limit; latest `3` prod deployments retained | **`100 GB/month`** Fast Data Transfer (site may pause if exceeded) | **Strictly non-commercial personal use only** (ToS restriction); max **`2` cron jobs** (`1x/day` max) | **REJECTED as Primary** (non-commercial ToS & 100 GB cap vs Cloudflare Pages unlimited) |
| **Render (Free Web Service)** *(Baseline)* | **`512 MB` RAM**, `~0.1` shared CPU; `500` build min/mo; `750` free instance hours/workspace/mo | **Ephemeral local filesystem** (wiped on restart/redeploy); Free Postgres `1 GB` deleted after **`30 days`** | **`5 GB/month`** workspace outbound bandwidth | **Spins down after `15 minutes` of inactivity** (`30–60s` cold start on next request) | **OPTIONAL ONLY** (Deferred; only if dynamic FastAPI filtered `.xlsx` exports are later required) |

### Citation Sources (Verified `2026-12-04`)
- Cloudflare Pages Limits & Pricing: `developers.cloudflare.com/pages/platform/limits/`
- Cloudflare R2 Pricing & CORS: `developers.cloudflare.com/r2/pricing/`, `developers.cloudflare.com/r2/buckets/cors/`
- GitHub Actions Usage Limits, Caching, Artifacts & `GITHUB_TOKEN`: `docs.github.com/en/actions/learn-github-actions/usage-limits-billing-and-administration`, `docs.github.com/en/actions/security-guides/automatic-token-authentication`, `docs.github.com/en/actions/using-workflows/events-that-trigger-workflows#schedule`
- GitHub Releases Asset Limits & CORS Behavior: `docs.github.com/en/repositories/releasing-projects-on-github/about-releases`
- Vercel Hobby Limits & Fair Use: `vercel.com/docs/limits/overview`, `vercel.com/docs/plans/hobby`
- Render Free Tier Limits: `docs.render.com/free`

---

## 2. Selected Public Deployment Topology (Zero-MacBook, 24/7 Operation)

OpenSource Radar runs **100% autonomously in the cloud**—the public dashboard, downloadable datasets, and daily/weekly refresh pipelines continue operating 24/7 even when the developer's 8 GB Apple M3 MacBook is powered off.

```text
                       ┌───────────────────────────────────────────────┐
                       │   GitHub Actions (Public Repo, Ubuntu 24.04)  │
                       │   Python 3.12/3.13 (uv) + DuckDB (1GB, 4thr)  │
                       │   Node 20 (NODE_OPTIONS=--max-old-space=1024) │
                       └───────────────────────┬───────────────────────┘
                                               │
            ┌──────────────────────────────────┼──────────────────────────────────┐
            ▼                                  ▼                                  ▼
┌───────────────────────┐        ┌───────────────────────────┐      ┌──────────────────────────┐
│  1. Data & Excel CI   │        │  2. Artifact Publication  │      │  3. Static Web + JSON    │
│  - GITHUB_TOKEN 1k/hr │        │  - Cloudflare R2 (CORS):  │      │  - Next.js output:export │
│  - Bronze/Silver/Gold │───────►│    Gold ZSTD Parquet      │      │  - /data/v1/*.json (153) │
│  - DQ Gate Validation │        │    radar.duckdb (RO)      │      │  - Cloudflare Pages CDN  │
│  - openpyxl +         │        │    latest_valid.json      │      │  - Unlimited Bandwidth   │
│    LibreOffice Calc   │        │  - GitHub Releases:       │      │  - Zero Cold Starts      │
│    calculateAll()     │        │    radar_report.xlsx      │      └────────────┬─────────────┘
└───────────────────────┘        │    gold_bundle.tar.zst    │                   │
                                 └─────────────┬─────────────┘                   │
                                               │                                 │
                                               ▼                                 ▼
                                     ┌───────────────────────────────────────────────┐
                                     │         End Users (Browser / Analysts)        │
                                     │  - Instant Static UI + Client MCDA Lab        │
                                     │  - Direct .xlsx / Parquet / DuckDB Downloads  │
                                     │  - Optional Local FastAPI (/api/v1) on M3     │
                                     └───────────────────────────────────────────────┘
```

### Why This Topology Is Optimal
1. **Zero Cold Starts & Zero Server OOM:** Static Next.js (`output: 'export'`) + precomputed `/data/v1/*.json` served from Cloudflare Pages CDN eliminates Render Free's 15-minute sleep (`30–60s` cold start) and `512 MB` RAM OOM risk.
2. **Full Interactive Client-Side Analytics Without Heavy Compute:** For 48 validated packages, the entire Selection Lab MCDA matrix (`selection/lab.json`) is `< 80 KiB`—sliders and sensitivity curves recompute in `< 2 ms` in browser JavaScript with zero server roundtrips.
3. **CORS-Safe Large Artifact Strategy:**
   - Files `< 25 MiB` (Next.js static assets + 153 `/data/v1/*.json` files) live directly on **Cloudflare Pages**.
   - Binary analytical artifacts (Gold ZSTD Parquet partitions, `radar.duckdb`, historical archives) live on **Cloudflare R2** with explicit `GET`/`HEAD` CORS rules (`Access-Control-Allow-Origin: https://<pages-domain>`), enabling direct browser fetches or optional DuckDB-WASM range queries.
   - Human-downloadable `.xlsx` executive workbooks (recalculated via LibreOffice headless in Ubuntu CI so cached formula values are never `None`) and `.tar.zst` bundles are attached to **GitHub Releases** (`< 2 GiB`/asset) and mirrored to R2 (`<a download>` links work without XHR CORS preflight).
4. **Optional FastAPI Mode (`Mode B`) for Local M3 / Future Dynamic Server:** Developers run `uv run uvicorn radar_api.main:app` locally against read-only Gold Parquet (`memory_limit='1GB'`, `threads=4`) using the exact same `/api/v1/*` contract. If dynamic server-side filtered `.xlsx` generation is ever demanded publicly in Phase 3+, a single-worker FastAPI container (`memory_limit='192MB'`, `threads=1`) can be deployed to Render Free without changing a single frontend schema.

---

## 3. Artifact Publication, `latest_valid.json` Promotion & Rollback

### 3.1 Immutable Run Addressing & `latest_valid.json` Atomic Pointer

Failed or partial ingestion runs **must never** overwrite the live public dataset. Every pipeline run writes exclusively to an immutable run prefix:

- **R2 Object Prefix:** `v1/runs/{snapshot_date}/{pipeline_run_id}/`
  - `gold/*.parquet` (ZSTD compressed, Hive-partitioned)
  - `radar.duckdb` (read-only views + materialized UI tables)
  - `radar_executive_report_{snapshot_date}.xlsx` (LibreOffice-recalculated & validated)
  - `static_api_v1.tar.gz` (the 153 precomputed JSON files)
  - `run_manifest.json` (SHA-256 checksums + `fact_data_quality_result` summary)
- **GitHub Release Tag:** `snapshot-{snapshot_date}-{short_run_id}` (attaching `.xlsx`, `radar.duckdb`, and `gold_parquet_{snapshot_date}.tar.zst`).

Only after **all** Data Quality (DQ) Gate assertions pass (schema validation, `48/48` universe completeness check, OSV alias deduplication sanity check, Excel `data_only=True` zero-`None`/zero-`#REF!` check, and `< 25 MiB` JSON asset check) does the pipeline atomically overwrite the promotion pointer **`latest_valid.json`** (both in R2 at `v1/latest_valid.json` and in Git at `data/manifests/latest_valid.json`):

```json
{
  "pointer_version": "1.0.0",
  "active_run_id": "7f3c9a12-4b81-4e6a-9d2c-1a2b3c4d5e6f",
  "previous_valid_run_id": "2c1b0e44-8a19-4c11-b203-998877665544",
  "snapshot_date": "2026-12-04",
  "previous_snapshot_date": "2026-12-03",
  "t0_baseline_date": "2026-12-04",
  "gold_schema_version": "1.0.0",
  "api_contract_version": "1.0.0",
  "promoted_at_utc": "2026-12-04T02:14:33Z",
  "freshness_status": "PARTIAL",
  "stale_sources": [],
  "caveats": [
    "deps.dev :dependencies lagged on 3 releases published after 2026-11-10; fallback to :requirements active."
  ],
  "artifacts": {
    "static_api_tarball_r2": "v1/runs/2026-12-04/7f3c9a12-.../static_api_v1.tar.gz",
    "duckdb_r2": "v1/runs/2026-12-04/7f3c9a12-.../radar.duckdb",
    "excel_release_url": "https://github.com/sushantydv01/OpenSource_Radar/releases/download/snapshot-2026-12-04-7f3c9a12/radar_executive_report_2026-12-04.xlsx",
    "sha256_manifest": {
      "static_api_v1.tar.gz": "e3b0c442...",
      "radar.duckdb": "8f434346...",
      "radar_executive_report_2026-12-04.xlsx": "2c26b46b..."
    }
  }
}
```

### 3.2 Deterministic Rollback Procedure (`< 3 Minutes`, Zero Upstream Re-Scraping)

If a promoted snapshot exhibits a UI regression or downstream anomaly:
1. **Option A — Automated/Manual Workflow Rollback (`workflow_dispatch`):**
   - Maintainer triggers `deploy-pages.yml` via GitHub Actions UI (from phone or browser, no MacBook needed) with input `target_run_id = <previous_valid_run_id>` (or `"rollback_previous"`).
   - Workflow swaps `active_run_id` back to `previous_valid_run_id` in `data/manifests/latest_valid.json` and R2 `v1/latest_valid.json`, fetches the immutable `static_api_v1.tar.gz` for that prior run from R2, builds Next.js `output: 'export'`, and deploys to Cloudflare Pages.
2. **Option B — Instant Cloudflare Pages Deployment Rollback:**
   - In Cloudflare Pages dashboard (or via `wrangler pages deployment rollback`), select the previous immutable production deployment. Edge routing switches globally in `< 10 seconds`.

---

## 4. 60-Day GitHub Actions Schedule Keepalive Mechanism

GitHub documentation specifies that in public repositories, **`on: schedule` workflows are automatically disabled after `60` consecutive days with no repository activity (commits)**.

OpenSource Radar prevents this trap cleanly without polluting Git history with binary files:
1. **Primary Mechanism — Lightweight Manifest Commit on Scheduled Runs:**
   - Each successful `data-pipeline.yml` run updates only two tiny text files (`data/manifests/latest_valid.json` `~1.5 KB` and `data/manifests/run_history.jsonl` `~250 B/day`, `< 100 KB/year`) and pushes a signed/bot commit (`chore(data): promote snapshot YYYY-MM-DD [run_id]`) using `GITHUB_TOKEN`.
   - Never commit `.parquet`, `.duckdb`, `.xlsx`, or raw `.json.gz` files to Git!
2. **Secondary Safeguard — Dedicated Keepalive & Drift Check (`.github/workflows/keepalive.yml`):**
   - Weekly check (`0 3 * * 0`) verifies the age of the last commit on `main`. If `days_since_last_commit >= 45` (e.g., if `data-pipeline.yml` failed for 45 straight days), it commits a minimal heartbeat timestamp to `data/manifests/heartbeat.txt` and opens/updates a GitHub Issue alert (`label: ops-alert`) so the maintainer is notified before day `60`.

---

## 5. Bandwidth, Storage, File-Count & Build Budget Math (48 Packages)

| Resource / Dimension | Projected Usage (48 Packages, 1 Year) | Platform Free Ceiling | Safety Margin |
| :--- | :--- | :--- | :--- |
| **GitHub API Calls (`GITHUB_TOKEN`)** | Tier 1 Daily: `48 req/day`; Tier 2 Weekly: `192 req/wk`; Total: `~528 req/wk` (single CI run `<= 240 req` < `1,000 req/hr`) | `1,000 req/hr` per repo | **`4.1x` headroom** per run (plus `304` exemption) |
| **GitHub Actions Compute** | Daily pipeline `~3–5 min` + Deploy `~2 min` + PR CI `~2 min` = `~250 min/mo` | **Unlimited** (public repo) | **Unbounded** (0 cost) |
| **Cloudflare Pages Single File Size** | Largest JSON (`packages/index.json` or `timeseries/*.json`) `<= 150 KiB`; Next.js JS chunk `<= 400 KiB` | **`25 MiB`** per file | **`> 60x` headroom** (enforced by CI size gate) |
| **Cloudflare Pages File Count** | `153` `/data/v1/*.json` + `~120` Next.js static HTML/JS/CSS chunks = `~273` files | **`20,000` files** (Free) | **`> 70x` headroom** |
| **Cloudflare Pages Monthly Builds** | `30` daily deploys + `~15` PR/main deploys = `~45 builds/mo` | **`500 builds/mo`** | **`> 11x` headroom** |
| **Cloudflare Pages Bandwidth** | Public demo static JSON + UI (`~2–4 MB` per full multi-page visit) | **Unlimited** | **Unbounded** |
| **Cloudflare R2 Storage (1 Year)** | Daily ZSTD Gold Parquet (`~150 KB/day * 365 = ~55 MB`) + `radar.duckdb` (`~15 MB` latest) + `.xlsx` (`~1 MB` latest + 30-day rolling) = `~120 MB` | **`10 GB-month`** free | **`> 80x` headroom** (with 90-day Raw/Bronze pruning) |
| **Cloudflare R2 Ops (Monthly)** | Class A writes: `~30 runs * ~25 objects = ~750/mo`; Class B reads: `< 50,000/mo` | **`1M` Class A / `10M` Class B** | **`> 200x` headroom** |
| **8 GB MacBook / CI Runner Memory** | DuckDB `memory_limit='1GB'`, `threads=4`; Node `--max-old-space-size=1024` | `8 GB` M3 / `7 GB` Ubuntu runner (`16 GB` on newer public runners) | Safe within `<= 2.5 GB` peak total |

---

## 6. CI/CD Workflows Architecture

### 6.1 End-to-End CI/CD Flow Diagram

```mermaid
flowchart TD
    subgraph PR["1. PR CI Workflow (pr-ci.yml)"]
        PR_IN["Pull Request -> main"] --> PY_CHK["uv sync (Py 3.12/3.13) + ruff + mypy + pytest"]
        PY_CHK --> CONTRACT["Contract Parity Tests (Pydantic <-> TS / OpenAPI Schema)"]
        CONTRACT --> EXCEL_DRY["Excel Formula Audit Dry-Run (No unprefixed XLOOKUP)"]
        EXCEL_DRY --> NEXT_DRY["Next.js output:export Build + <25MiB / <20k File Check"]
    end

    subgraph SCHED["2. Scheduled Data Pipeline (data-pipeline.yml)"]
        CRON["Cron: Daily 01:15 UTC + Weekly Sun 01:45 UTC / Manual"] --> INGEST["Ingest: npm, PyPI PEP691, pypistats, deps.dev, OSV, GitHub (GITHUB_TOKEN)"]
        INGEST --> TRANSFORM["DuckDB (1GB, 4 threads): Raw .json.gz -> Bronze -> Silver -> Gold ZSTD Parquet"]
        TRANSFORM --> DQ_GATE{"DQ Gate Pass? (48 pkgs, OSV dedup, schema)"}
        DQ_GATE -- "FAIL" --> ABORT["Keep prior latest_valid.json + Open Ops Alert"]
        DQ_GATE -- "PASS" --> EXCEL_GEN["openpyxl Export + Ubuntu LibreOffice Calc calculateAll()"]
        EXCEL_GEN --> EXCEL_VAL{"openpyxl(data_only=True): 0 None & 0 #REF!?"}
        EXCEL_VAL -- "FAIL" --> ABORT
        EXCEL_VAL -- "PASS" --> EXPORT_JSON["Export 153 /data/v1/*.json + Size Check (<1 MiB)"]
        EXPORT_JSON --> PUB_ART["Upload Immutable Run to Cloudflare R2 + GitHub Release (.xlsx)"]
        PUB_ART --> PROMOTE["Atomic Update: latest_valid.json (R2 + Git Commit -> Anti-60d Guard)"]
    end

    subgraph DEPLOY["3. Public Deploy Pipeline (deploy-pages.yml)"]
        TRIG["Push to main (frontend/** or data/manifests/latest_valid.json) OR Rollback workflow_dispatch"] --> FETCH_JSON["Fetch static_api_v1.tar.gz for active_run_id from R2"]
        FETCH_JSON --> BUILD_UI["Next.js output:export (NODE_OPTIONS=--max-old-space-size=1024)"]
        BUILD_UI --> ASSET_GATE["Verify every asset < 25 MiB & file count < 20,000"]
        ASSET_GATE --> CF_DEPLOY["wrangler pages deploy ./out -> Cloudflare Pages"]
        CF_DEPLOY --> SMOKE["Post-Deploy Smoke Check (/data/v1/manifest.json == active_run_id)"]
    end

    PROMOTE --> TRIG
```

### 6.2 Workflow Specifications

#### Workflow 1: PR CI Checks (`.github/workflows/pr-ci.yml`)
- **Triggers:** `pull_request` targeting `main`, plus pushes to feature branches.
- **Jobs:**
  1. `backend-and-data-checks`:
     - Pins Python `3.12` (`.python-version`) via `astral-sh/setup-uv`.
     - Runs `ruff check`, `mypy`, and `pytest` against Phase 1-captured fixture payloads (`prisma` RC tag, `@angular/core` monorepo, `torch`, OSV `django` 2.00x alias cluster, `deps.dev` `:dependencies` `404` fallback).
     - Enforces **Zero Fake Data & Contract Parity**: validates exported fixture JSON against both Pydantic v2 schemas and generated TypeScript schema checks.
     - Executes `openpyxl` export against fixture Gold Parquet and runs headless `libreoffice --headless --convert-to` / UNO `calculateAll()` verification to assert zero `None` cached formulas and zero `#NAME?`/`#REF!`/`#VALUE!` cells.
  2. `frontend-build-check`:
     - `NODE_OPTIONS="--max-old-space-size=1024"`, `NEXT_PUBLIC_API_MODE=static`.
     - Runs `npm ci`, `eslint`, `tsc --noEmit`, and `next build` (`output: 'export'`) using CI fixture `/data/v1/*.json`.
     - Verifies `out/` has `< 20,000` files and zero files `>= 25 MiB`.

#### Workflow 2: Scheduled Daily/Weekly Data Pipeline (`.github/workflows/data-pipeline.yml`)
- **Triggers:**
  - `schedule`: Daily at `15 1 * * *` (off-peak `:15` avoids GitHub top-of-hour `:00` cron queue congestion) for Tier 1 (`/repos/{owner}/{repo}`, npm/PyPI registry latest, downloads, OSV `/querybatch`, `deps.dev`); Weekly on Sundays `45 1 * * 0` for Tier 2 GitHub enrichment (`/languages`, `/releases`, `/contributors?per_page=10&anon=1`, `/commits?since=7d`).
  - `workflow_dispatch`: Manual backfill/re-run trigger with optional `tier` (`daily` | `weekly`).
- **Concurrency:** `concurrency: { group: data-pipeline, cancel-in-progress: false }` (prevents overlapping writes).
- **Environment & Secrets:**
  - `GITHUB_TOKEN`: Auto-injected by GitHub Actions (`permissions: { contents: write }`), zero personal PATs.
  - `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_ENDPOINT`, `R2_BUCKET`: Repository secrets for S3-compatible R2 upload (optional fallback: GitHub Releases only if R2 secrets are unconfigured).
- **Execution Steps:**
  1. Checkout `main`; restore last `etags.json` cache (`actions/cache`, `< 500 KB`).
  2. Run Python ingestion (bounded concurrency `<= 4`, `ETag`/`If-None-Match`, `304` handling, `deps.dev` `:requirements` fallback on `:dependencies` `404`, OSV alias connected-component clustering).
  3. Run DuckDB Medallion pipeline (`memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`) -> Bronze -> Silver -> Gold ZSTD Parquet + `radar.duckdb`.
  4. Run **DQ Gate** (`fact_data_quality_result`): verify 48/48 packages present, `UNKNOWN` severity never coerced to `0`, no pre-`T0` backfilled stars/risk scores. Fail fast *before* touching `latest_valid.json`.
  5. Generate `.xlsx` workbook via `openpyxl` (`INDEX`/`MATCH` + `SUMIFS`, Scenario Matrix) -> install `libreoffice-calc` in Ubuntu runner (cached apt step) -> run UNO `calculateAll()` + save -> verify with `openpyxl(..., data_only=True)`.
  6. Export 153 `/data/v1/*.json` files -> verify SHA-256 and `< 1 MiB` per file -> bundle `static_api_v1.tar.gz`.
  7. Upload immutable run directory to R2 + create GitHub Release attaching `.xlsx`, `radar.duckdb`, and `gold_parquet_{snapshot_date}.tar.zst`.
  8. Atomically update `v1/latest_valid.json` on R2 and commit `data/manifests/latest_valid.json` + `data/manifests/run_history.jsonl` to `main` (triggering Workflow 3 and resetting the 60-day schedule inactivity clock).

#### Workflow 3: Public Deploy & Rollback Pipeline (`.github/workflows/deploy-pages.yml`)
- **Triggers:**
  - `push` to `main` modifying `frontend/**`, `data/manifests/latest_valid.json`, or `.github/workflows/deploy-pages.yml`.
  - `workflow_dispatch` with optional `target_run_id` (supports `"latest"` or any historical `run_id` / `"rollback_previous"`).
- **Steps:**
  1. Read `data/manifests/latest_valid.json` (or resolve `target_run_id` for rollback).
  2. Download `static_api_v1.tar.gz` for `active_run_id` from R2 (verify `sha256sum` against manifest) and extract to `frontend/public/data/v1/`.
  3. Run `next build` (`output: 'export'`, `NODE_OPTIONS="--max-old-space-size=1024"`, `NEXT_PUBLIC_API_MODE=static`).
  4. **Pre-Deploy Guardrail Script:** Assert `max(file_size_bytes) < 26_214_400` (`25 MiB`), `total_file_count < 20_000`, and `frontend/out/data/v1/manifest.json` contains `active_run_id`.
  5. Deploy `./frontend/out` to **Cloudflare Pages** via `cloudflare/wrangler-action` (`CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`).
  6. **Post-Deploy Smoke Test:** `curl` live `https://<pages-domain>/data/v1/manifest.json` and HTTP `200` check on all 7 route HTML files (`/`, `/repositories`, `/ecosystems`, `/dependencies`, `/benchmarks`, `/selection-lab`, `/research`).
