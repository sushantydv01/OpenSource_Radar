# Public Deployment Options & Free-Tier Comparison

**Stream:** R5 — Senior Data Architect & Deployment Strategist  
**Date (UTC):** 2026-12-04  
**Goal:** Zero-MacBook-dependency public deployment for OpenSource Radar (frontend UI, analytics query layer, scheduled ingestion, and artifact storage) within free-tier / zero-cost limits.

---

## 1. Evidence Classification Legend

- `Verified through live API testing`
- `Verified through official documentation`
- `Inferred from evidence`
- `Recommended design decision`
- `Not verified`

---

## 2. Verified Free-Tier Platform Limits

| Platform | Compute / RAM | Storage & File Limits | Bandwidth / Traffic Limits | Sleep / Cold Start & Operational Rules | Classification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Vercel (Hobby)** | Serverless Functions (Node/Python) + Static CDN | **100 MB** max static upload file size (Hobby); latest **3** production deployments retained; **45 min** max build time; up to 200 projects; 100 deployments/day. | Fair-use CDN / Fast Origin Transfer quotas. | **Strictly non-commercial personal use only** (commercial intent violates Hobby ToS). Max **2 cron jobs** per project, max **1x/day** frequency. | `Verified through official documentation` |
| **Cloudflare Pages** | Static assets + Pages Functions (`100,000 req/day`, **10 ms CPU time** per invocation on Free Workers) | **25 MiB max single file size**; max **20,000 files** per site; 500 builds/month; 1 concurrent build; 20 min max build. | **Unlimited** static asset bandwidth and requests. | Global edge CDN; no sleep/cold-start for static assets. Large Parquet/DuckDB files `> 25 MiB` must live on external CORS object storage (e.g., Cloudflare R2). | `Verified through official documentation` |
| **GitHub Pages** | Static HTML/CSS/JS only (no server runtime) | **1 GB** published site hard limit; **100 MB** per Git-tracked file limit (50 MB warning); 1 GB recommended repo size. | **100 GB/month** soft bandwidth limit (`429` throttling if exceeded). | Static only; cannot be used to run an online business/commercial SaaS. | `Verified through official documentation` |
| **Render (Free Web Service)** | **512 MB RAM**, `< 1` shared CPU (~0.1 CPU) | **Ephemeral local filesystem** (lost on redeploy/restart); Free Postgres limited to 1 GB and **deleted after 30 days**. | **5 GB/month** workspace outbound bandwidth; 500 build min/mo; 750 free instance hours/workspace/mo. | **Spins down after 15 minutes of inactivity**; **30–60 second cold start** on next request. | `Verified through official documentation` |
| **Railway (Free Plan)** | Up to 3 services, max **0.5 GB (512 MB) RAM**, 1 vCPU per service | 1 persistent volume (`0.5 GB`) + 1 bucket (`10 GB`). | Usage deducted from **$5/month free credit** (no card required; 30-day initial sandbox trial). | **Sleeps after 5–10 minutes of outbound inactivity**; wakes on next inbound request. | `Verified through official documentation` |
| **Fly.io (Free Plan)** | Up to 3 small Machines (e.g., `shared-cpu-1x`, **256 MB RAM**) | Up to 5 GB per volume. | Usage deducted from **$5/month allowance** (**credit card required** after 7-day $1 trial). | Can auto-stop/start Machines; tight 256 MB RAM requires minimal runtime footprint. | `Verified through official documentation` |
| **Hugging Face Spaces (CPU Basic)** | **2 vCPU, 16 GB RAM** | Ephemeral container filesystem unless using Space datasets/repo storage. | ~750 free running hours/month; concurrency limits. | **Sleeps after 48 hours of inactivity**; rebuild/reboot cold start (~30s). Geared toward ML/Gradio/Streamlit/Docker demos rather than canonical SaaS backends. | `Verified through official documentation` |
| **GitHub Actions (Public Repo)** | Standard GitHub-hosted Linux runners (2-core) | **500 MB** free artifact/package storage + 10 GB repo cache. | **Unlimited / unmetered minutes** for public repos. | **`GITHUB_TOKEN` rate limit = 1,000 req/hr per repo** (vs 60 req/hr unauthenticated). **CRITICAL: `on: schedule` cron workflows are auto-disabled after 60 consecutive days with no repository commits.** | `Verified through official documentation` |

---

## 3. Architectural Pattern Comparison

### Pattern 1: Static Next.js (`output: 'export'`) + Precomputed JSON & Optional DuckDB-WASM
- **How it works:** GitHub Actions runs ETL on schedule, generates Gold Parquet + compact precomputed JSON marts (e.g., `< 5 MB`), builds a static Next.js site, and deploys to **Cloudflare Pages** or **GitHub Pages** / **Vercel Hobby**. Optional DuckDB-WASM queries Parquet files directly in the user's browser via HTTP range requests.
- **Pros:**
  - Zero backend server sleep/cold starts; zero 512 MB server OOM risk; zero MacBook dependency.
  - Unlimited static bandwidth on Cloudflare Pages (`Verified through official documentation`).
  - Browser DuckDB-WASM supports up to `~1–2 GB` practical RAM (`4 GB` hard browser tab cap) (`Verified through official documentation`).
- **Cons / Risks:**
  - Cloudflare Pages enforces a **25 MiB single-file limit** (so Parquet partitions or DuckDB-WASM bundles `> 25 MiB` must be split or loaded from CDN/R2/GitHub Releases with CORS). (`Verified through official documentation`)
  - Heavy DuckDB-WASM client queries can stall low-end mobile browsers; dynamic server-side Excel generation (`openpyxl`) cannot run on static hosting without browser JS/WASM or pre-generated `.xlsx` artifacts. (`Inferred from evidence`)

### Pattern 2: Lightweight FastAPI + DuckDB/Parquet Backend (Render Free / Railway / Fly.io)
- **How it works:** Next.js frontend calls a containerized FastAPI service that queries local or fetched Gold Parquet via DuckDB (`PRAGMA memory_limit='256MB'`) and serves dynamic endpoints + on-demand `openpyxl` `.xlsx` exports.
- **Pros:**
  - Enables dynamic parameterized SQL filtering and real-time `.xlsx` downloads via `openpyxl`.
- **Cons / Risks:**
  - **512 MB RAM ceiling** (Render Free / Railway) and **256 MB** (Fly.io): FastAPI + Uvicorn + Python + PyArrow + DuckDB + `openpyxl` can easily exceed 512 MB under concurrent requests or wide Parquet scans unless strictly single-worker with `memory_limit='192MB'–'256MB'` (`Inferred from evidence`).
  - **Cold starts:** Render Free sleeps after 15 min (30–60s cold start), Railway after 5–10 min; UX feels broken on first visit unless mitigated. (`Verified through official documentation`)
  - **Ephemeral disks** on Render Free wipe local Parquet on redeploy/restart; startup must download latest Gold Parquet from GitHub Releases/object storage. (`Verified through official documentation` / `Inferred from evidence`)
  - **Bandwidth cap:** Render Free includes only **5 GB/month** workspace outbound bandwidth. (`Verified through official documentation`)

### Pattern 3: Precomputed DuckDB / Parquet / Excel Artifacts in Repo / Releases / Object Storage
- **How it works:** CI builds versioned Gold Parquet snapshots, `radar.duckdb` views/extracts, and pre-built `.xlsx` executive workbooks, publishing them to GitHub Releases (up to **2 GB** per release asset) or Cloudflare R2 (10 GB/mo free tier, S3-compatible).
- **Pros:**
  - Clean separation of batch compute (CI) from read serving (Static UI / Backend).
  - Avoids bloating Git commit history with binary Parquet/JSON files (Git repos should stay `< 1 GB`, files `< 100 MB`). (`Verified through official documentation`)
- **Cons / Risks:**
  - GitHub Releases assets do not natively emit browser CORS headers for direct browser `fetch()` / DuckDB-WASM HTTPfs range requests without a proxy or Cloudflare R2/Pages hosting (`Inferred from evidence`).

### Pattern 4: Scheduled GitHub Actions Collection & Build Pipeline
- **How it works:** Public GitHub repository runs scheduled workflows (`on: schedule`) to collect API snapshots, run DuckDB/Python Bronze->Silver->Gold transforms, generate `.xlsx` reports, and trigger static site redeployment.
- **Pros:**
  - **Unlimited Linux runner minutes** on public repos and **`1,000 req/hr` `GITHUB_TOKEN`** quota (16.7x higher than unauthenticated `60 req/hr`). (`Verified through official documentation`)
  - Zero MacBook dependency—runs unattended in the cloud.
- **Cons / Risks:**
  - **60-day auto-disable trap:** If no git commit is pushed to the repo for 60 consecutive days, GitHub automatically disables `on: schedule` workflows (`Verified through official documentation`). Must commit lightweight state/manifest updates (or trigger via external keepalive/automated manifest commit) to stay active.
  - **500 MB artifact limit:** Do not rely on GitHub Actions workflow artifacts for long-term Raw JSON storage; publish compact Gold Parquet to Releases/R2 or commit compact Gold summaries. (`Verified through official documentation` / `Recommended design decision`)

---

## 4. Side-by-Side Architecture Verdict

| Criterion | Static Next.js + Precomputed JSON/Parquet (Cloudflare Pages / Vercel) | Hybrid: Static Next.js + Optional Thin FastAPI Backend (Render/Railway) |
| :--- | :--- | :--- |
| **Zero-Cost Reliability** | **High** (no sleep, unlimited static bandwidth on Cloudflare Pages) | **Medium** (15-min/5-min sleep, 30–60s cold starts, 5 GB Render bandwidth cap) |
| **Memory Risk** | **Zero server OOM** (client browser bounded) | **High** if unguarded (`512 MB` RAM cap on Render/Railway) |
| **On-Demand `.xlsx` Export** | Pre-generated `.xlsx` per snapshot/cohort in CI | Dynamic filtered `.xlsx` via FastAPI + `openpyxl` |
| **Zero-MacBook Operation** | **Full** via GitHub Actions CI + Pages deploy | **Full** via GitHub Actions CI + Render/Railway auto-deploy |
| **Recommended Role** | **Primary MVP / Phase 2 Public Deployment** | **Optional Phase 2+ Add-on** only if dynamic custom `.xlsx`/SQL queries are required |
