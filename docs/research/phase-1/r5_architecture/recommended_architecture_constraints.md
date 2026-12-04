# Recommended Architecture Constraints for OpenSource Radar

**Stream:** R5 — Senior Data Architect & Deployment Strategist  
**Date (UTC):** 2026-12-04  
**Purpose:** Binding architectural guardrails for Phase 2+ implementation based on verified hardware, API, Excel, and public hosting evidence.

---

## 1. Evidence Classification Legend

- `Verified through live API testing`
- `Verified through official documentation`
- `Inferred from evidence`
- `Recommended design decision`
- `Not verified`

---

## 2. Binding Technical Constraints

### 2.1 Runtime & Local Workstation Guardrails (8 GB Apple M3)
1. **Python Version Pinning:** Pin Python **`3.12`** or **`3.13`** via `uv` (`.python-version`) across local dev and GitHub Actions CI for maximum binary wheel parity (`duckdb`, `pyarrow`, `pydantic-core`, and future C/Rust dependencies), even though core libraries currently resolve on host Python `3.14.3` via `abi3`/`cp314` wheels. (`Verified through live API testing` / `Recommended design decision`)
2. **DuckDB Memory Ceiling:** Always enforce explicit DuckDB limits rather than trusting the `6.3 GiB` default (`Verified through live API testing`):
   - Local 8 GB M3 dev/ETL: `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`, explicit `temp_directory`. (`Recommended design decision`)
   - 512 MB cloud container (if FastAPI backend is deployed): `memory_limit='192MB'`–`'256MB'`, `threads=1` or `2`, single Uvicorn worker (`--workers 1`). (`Inferred from evidence` / `Recommended design decision`)
3. **Node / Next.js Ceiling:** Cap Node heap during local dev/builds with `NODE_OPTIONS="--max-old-space-size=1024"`. (`Recommended design decision`)
4. **Forbidden Stacks:** Do **NOT** introduce Spark, Kafka, Kubernetes, or persistent local Docker Desktop clusters. (`Recommended design decision`)

### 2.2 Ingestion, Rate Limits & Historical Integrity
5. **No Unauthenticated GitHub Loops:** Unauthenticated GitHub REST quota is `60 req/hr` (`Verified through live API testing` — `403` exhaustion observed). All scheduled GitHub collection must run inside GitHub Actions using `secrets.GITHUB_TOKEN` (`1,000 req/hr` per repo) + `ETag`/`If-None-Match` caching, or a dedicated GitHub App/PAT if scaling beyond 1,000 req/hr. (`Verified through official documentation` / `Recommended design decision`)
6. **Bounded Seed & Graph Depth:** Limit initial catalog scope (e.g., `500–2,000` seed packages) and bound dependency graph traversal to `depth <= 2` (`<= 2,500` nodes/root) with cycle detection and streaming batch Parquet writes. (`Recommended design decision`)
7. **Strict Historical Boundaries:** Never backfill daily GitHub stars/forks/open issues or composite risk scores prior to `T0`. Respect source retention windows (`~18 months` npm downloads, `180 days` `pypistats.org`), use PEP 691/700 PyPI Simple JSON (`application/vnd.pypi.simple.v1+json`) instead of deprecated `/pypi/{pkg}/json` `releases`, and always separate Category 1–4 fields in Gold schemas. (`Verified through live API testing` / `Recommended design decision`)
8. **Mandatory Lineage Envelope:** Every Bronze/Gold ingestion table must preserve `source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, and `pipeline_run_id`. (`Recommended design decision`)

### 2.3 Warehouse & Public Deployment Architecture
9. **Recommended Public Deployment Topology (Static-First):**
   - **Compute / Ingestion:** Scheduled **GitHub Actions** (public repo, unlimited Linux minutes) producing Bronze/Silver/Gold ZSTD Parquet + compact precomputed JSON UI marts + pre-built `.xlsx` executive reports. (`Verified through official documentation` / `Recommended design decision`)
   - **Anti-60-Day-Disable Guard:** Commit lightweight pipeline manifest/state metadata (or Gold summary manifest) on scheduled runs so the public repo never hits GitHub's **60-day commit inactivity auto-disable** on `on: schedule` workflows. (`Verified through official documentation` / `Recommended design decision`)
   - **Frontend Hosting:** **Cloudflare Pages** (unlimited bandwidth, static Next.js `output: 'export'`, keeping every individual static asset strictly **`< 25 MiB`** and total files `< 20,000`) or **Vercel Hobby** (only if strictly non-commercial personal project). (`Verified through official documentation` / `Recommended design decision`)
   - **Binary / Large Parquet Storage:** Store raw/historical Parquet archives and `.xlsx` downloads in **GitHub Releases** (`<= 2 GB/asset`) or **Cloudflare R2** (if browser DuckDB-WASM needs CORS range requests), never committing large `.parquet`/`.json.gz` binaries into Git history. (`Verified through official documentation` / `Recommended design decision`)
   - **Optional API Layer (Only If Needed Later):** If dynamic user-filtered `.xlsx` export or live SQL queries are required beyond static JSON/DuckDB-WASM, deploy a stateless single-worker **FastAPI** service (Render Free or Railway) configured to hydrate read-only Gold Parquet on startup within `<= 256 MB` DuckDB RAM, explicitly accepting 15-min/5-min idle sleep and 30–60s cold starts (and Render's `5 GB/mo` bandwidth cap). (`Verified through official documentation` / `Recommended design decision`)

### 2.4 Excel Export Constraints (`openpyxl`)
10. **No PivotTables, No Unvalidated Formulas:** Never rely on `openpyxl` to create PivotTables or evaluate formulas. Use `INDEX`/`MATCH` + `SUMIFS` (avoid `XLOOKUP` unless `_xlfn.`-prefixed and targeting Excel 2021+ / LibreOffice 24.8+), build sensitivity analysis via an explicit formula-driven Scenario Matrix, embed precomputed KPI snapshots alongside live formula tabs, and run CI formula-cache validation (using LibreOffice headless `calculateAll()` on Ubuntu CI runners) before releasing `.xlsx` exports. (`Verified through official documentation` / `Recommended design decision`)
