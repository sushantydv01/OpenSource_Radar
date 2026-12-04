# OpenSource Radar — Ingestion & Orchestration Architecture

**Document:** `INGESTION_ARCHITECTURE.md`  
**Phase:** Phase 2 — Architecture Design & Technical Contracts (Stream A3: Ingestion & Orchestration Architect)  
**Status:** Architecture & Specification Only (No Production Code)  
**Target Cohort:** 48 Validated Packages (`24 npm` + `24 PyPI`, mapping to **48 unique GitHub repositories**; includes `@angular/core`, `@nestjs/core`, `torch`; excludes `angular`, `nestjs`, `pytorch`)  
**Hardware & Policy Guardrails:** Zero AI/LLM APIs · Zero Paid APIs · Zero Mandatory Personal PATs · Python `3.12`/`3.13` (`uv`) · DuckDB `memory_limit='1GB'`, `threads=4` (8 GB Apple M3) · No Spark, Kafka, or Kubernetes · Public Read-Only Demo Runs 24/7 Independent of Developer Hardware

---

## 1. Architectural Principles & Phase 1 Evidence Guardrails

Every ingestion contract in this document is grounded directly in the Phase 1 empirical research (`r1_github` through `r5_architecture`) and verified official documentation:

1. **Zero Personal Credentials (`GITHUB_TOKEN` vs. Personal PATs):** Automated cloud ingestion executes inside GitHub Actions using only public unauthenticated APIs and GitHub's ephemeral, auto-provisioned `secrets.GITHUB_TOKEN` (`1,000 req/hr` per repository). Personal Access Tokens (PATs), GitHub Apps, paid tiers, and third-party API keys are **never required**.
2. **Preserve Phase 1 GitHub Verification Caveat (`Not verified` Live 200/304):** In Phase 1, the shared NAT IP was already exhausted (`0/60` `core` quota, returning `HTTP 403` on `/repos/facebook/react` and `/rate_limit` confirming `graphql.limit = 0`). While `HTTP HEAD 200` reachability on `https://github.com/{owner}/{repo}` was verified for all 48 packages in Stream R4, **live `HTTP 200`/`304`/`404` GitHub REST JSON responses—and specifically `GITHUB_TOKEN` `GET` behavior against external public repositories—remain `Not verified` and MUST be verified by a mandatory Smoke Preflight Gate on the first CI / post-reset run.**
3. **Never Coerce Upstream Gaps:**
   - `deps.dev :dependencies` `HTTP 404` lag (~3+ weeks observed after `2026-11-10`) is **never** stored as `0` dependencies and **never** silently replaced with `:requirements`.
   - OSV.dev missing severity (`31.3%–39.2%` of raw PyPI records before alias clustering) remains `UNKNOWN` when absent across the entire alias cluster—**never** coerced to `0` risk.
   - PyPI `info.downloads = -1` is **rejected**; `pypistats.org` (`180-day` window) vs. `api.npmjs.org` (`18-month` window) must remain explicitly window-tagged.
4. **Fail-Safe Atomic Promotion:** Ingestion writes only to isolated run-scoped staging directories. Incomplete, throttled, or quality-failed runs **never** overwrite `latest_valid.json` or the published Gold/static artifacts.

---

## 2. Source-Specific Ingestion Jobs

All ingestion jobs emit immutable raw payloads (`.json.gz`) plus a mandatory 6-column provenance sidecar (`source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `pipeline_run_id`) before Bronze Parquet materialization in `osr-ingest` -> `dim_ingestion_run`.

### 2.1 Job A: GitHub REST API v3 (`api.github.com`)

- **Authentication & Permissions:**
  - **Primary (GitHub Actions CI):** Ephemeral `Authorization: Bearer ${{ secrets.GITHUB_TOKEN }}` (`1,000 req/hr` per repository; `15,000 req/hr` on GitHub Enterprise Cloud). Workflow `permissions:` block follows least privilege (`contents: read` for validation/PRs; `contents: write` strictly on the scheduled publish job to create GitHub Releases and commit `latest_valid.json`).
  - **Local Dev Mode:** Unauthenticated (`60 req/hr` per IP). Local runs must use `--sample-limit` or captured fixtures and **never** execute full 48-repo unauthenticated loops against shared NAT IPs.
- **First-Run Smoke Verification Gate (Addressing Phase 1 `Not verified` Caveat):**
  - Before the first full 48-repo CI run, execute a 3-request smoke check:
    1. `GET /rate_limit` (exempt from quota) -> assert `resources.core.limit == 1000` (CI) and `remaining >= 300`.
    2. `GET /repos/react/react` with `Authorization: Bearer $GITHUB_TOKEN` -> verify `HTTP 200` (and confirm no `403 Resource not accessible by integration` scope or org IP allow-list rejection on external public repos).
    3. Re-query `GET /repos/react/react` with captured `ETag` in `If-None-Match` -> verify `HTTP 304` and `x-ratelimit-remaining` unchanged.
  - **Deterministic Auth-Fallback Rule:** If `GITHUB_TOKEN` ever receives `403 Resource not accessible by integration` on an external public repo (e.g., an upstream org enforces an IP allow-list that rejects GitHub-hosted runner tokens), the client immediately retries that single repo **without** the `Authorization` header (subject to the runner's `60/hr` unauthenticated bucket) and logs `auth_mode = unauth_fallback` in `dim_ingestion_run`; if unauthenticated `60/hr` is also exhausted, it enriches `stars_count`, `forks_count`, and `open_issues_count` from `deps.dev GetProject` with `is_stale = true` (`source_fallback = deps_dev_project`).
- **Required HTTP Headers:**
  - `Accept: application/vnd.github+json`
  - `X-GitHub-Api-Version: 2022-11-28`
  - `Accept-Encoding: gzip`
  - `User-Agent: OpenSource-Radar/1.0 (+https://github.com/sushantydv01/OpenSource_Radar)`
  - `If-None-Match: "<etag>"` (when cached ETag exists)
- **Endpoint Contract:**
  - **Preflight (`0` core quota):** `GET /rate_limit`
  - **Tier 1 — Daily Core (`1` req/unique repo = `48` req/day):** `GET /repos/{owner}/{repo}`. Extracts `stargazers_count`, `forks_count`, `subscribers_count` *(true watcher count; legacy `watchers_count` is ignored)*, `open_issues_count`, `pushed_at`, `updated_at`, `created_at`, `default_branch`, `archived`, `disabled`, `fork`, `language`, `topics[]`, `license.{key,name,spdx_id}`, `html_url`. Feeds `dim_repository` and `fact_repository_snapshot`.
  - **Tier 2 — Weekly Enrichment (`4–5` req/unique repo = `192–240` req/week):**
    1. `GET /repos/{owner}/{repo}/languages` — language byte distribution.
    2. `GET /repos/{owner}/{repo}/releases?per_page=10` — GitHub Release cadence and `prerelease`/`draft` flags.
    3. `GET /repos/{owner}/{repo}/contributors?per_page=10&anon=1` — top-10 contributor concentration (`top_1_share`, `top_3_share`). **Privacy Guardrail:** Compute aggregate ratios in memory and **discard individual email/name strings** from `anon=1` before writing Silver/Gold or public artifacts.
    4. `GET /repos/{owner}/{repo}/commits?per_page=100&since={ISO_UTC_7D}` — bounded 7-day commit velocity (`max_pages=2` cap via `Link` `rel="next"`).
  - **Tier 3 — Conditional Fallback (`1` req on subset `~5–15` repos/week):** `GET /repos/{owner}/{repo}/tags?per_page=10` **only** when `/releases` returns `[]`.
- **Explicitly Rejected Endpoints:** `POST /graphql` (`0/hr` unauthenticated), `/stats/commit_activity` (`202` cold cache, `422` at `>= 10,000` commits), `/stats/contributors` (`202`/truncation), `/stargazers` (`~40,000` star pagination cap), `/topics` and `/license` (100% redundant with `/repos/{owner}/{repo}`).

### 2.2 Job B: npm Registry & Downloads API (`registry.npmjs.org`, `api.npmjs.org`)

- **Metadata Strategy (Two-Tier; Abbreviated Packument Rejected for Silver):**
  - Phase 1 proved `Accept: application/vnd.npm.install-v1+json` strips `time`, `maintainers`, `repository`, `license`, and `keywords` on `26/26` tested packages. Therefore, `install-v1+json` is **rejected** for metadata ingestion.
  - **Daily Fast Poll (`24` req/day):** `GET https://registry.npmjs.org/{encoded_pkg}/latest` (`1.6–15.9 KiB` per package; `~120 KiB` total across cohort) with `Accept-Encoding: gzip` and `If-None-Match`. Captures `version`, `repository`, `license`, `deprecated`, `dependencies`, `peerDependencies`, `optionalDependencies`.
  - **Full Packument Fetch (`T0` + Weekly + Triggered Immediately When `/latest` Version Changes):** `GET https://registry.npmjs.org/{encoded_pkg}` with `Accept: application/json`, `Accept-Encoding: gzip`, and `If-None-Match`.
    - **8 GB M3 Memory Guard:** `prisma` (`9,458` releases) is `42.23 MiB` raw (`5.44 MiB` gzipped) and `next` is `30.19 MiB` raw (`2.30 MiB` gzipped). Process **one package sequentially** (`streaming` gzip write to Raw `.json.gz`, extract only `dist-tags`, `time`, `maintainers`, `repository`, `license`, and latest-version keys into Bronze/Silver, then `del` dict + `gc.collect()` before loading the next packument).
  - **Scoped Package Encoding:** `@angular/core` and `@nestjs/core` must be URL-safe on registry endpoints (`registry.npmjs.org/@angular%2Fcore` or `/@angular/core`) and strictly percent-encoded (`%40angular%2Fcore`) on `GET /versions/{pkg}/last-week`.
- **Downloads Ingestion (`api.npmjs.org`):**
  - **Cohort Split (Verified `HTTP 400` Constraint):** Phase 1 verified bulk comma-separated queries return `HTTP 400` when scoped packages are included.
    - **22 Unscoped npm Packages:** `1` bulk request `GET https://api.npmjs.org/downloads/range/{start_date}:{end_date}/{comma_joined_22_unscoped}` (capped at `<= 128` packages and `<= 365` days per bulk call; for `18-month` `T0` backfill, issue `2` sequential `~274-day` bulk calls = `2` requests total).
    - **2 Scoped npm Packages (`@angular/core`, `@nestjs/core`):** `2` individual requests `GET https://api.npmjs.org/downloads/range/{start_date}:{end_date}/@angular/core` and `@nestjs/core` (supports up to `18 months` per call).
  - **Lag & Window Contract:** `api.npmjs.org` enforces an **`18-month` maximum window** (earliest `2015-01-10`) and a **`1–3 day` S3 map-reduce lag**. Daily runs request a sliding `14-day` window (`today - 14d : today - 1d`) to backfill newly finalized daily buckets idempotently into `fact_adoption_metrics_daily` (`metric_window_days = 548`).

### 2.3 Job C: PyPI JSON / PEP 691 Simple API & `pypistats.org` (`pypi.org`, `pypistats.org`)

- **Rejected Legacy Surfaces:**
  - `info.downloads` (`-1` on `25/25` tested packages) is **rejected**.
  - `/pypi/{project}/json` `releases` dictionary is officially deprecated; use **PEP 691/700 Simple JSON** for file/version enumeration and `upload-time`/`yanked` status.
- **Metadata & Release Ingestion:**
  - **Daily File & Version Check (`24` req/day):** `GET https://pypi.org/simple/{pep503_name}/` with `Accept: application/vnd.pypi.simple.v1+json`, `Accept-Encoding: gzip`, and `If-None-Match`. Returns `versions[]`, `files[]` (`upload-time`, `yanked`, `hashes.sha256`, `requires-python`), `meta._last-serial`, and PEP 792 `project-status`. Largest cohort payload (`ruff`) is `809 KiB` gzipped.
  - **Version Detail Fetch (On New Version / `T0` / Weekly):** `GET https://pypi.org/pypi/{pep503_name}/{version}/json` (`2.6–147.5 KiB` uncompressed; `97.02%` smaller than full project JSON). Extracts `info.{name, version, license_expression, license, classifiers, project_urls, home_page, requires_dist, requires_python, yanked, yanked_reason}`, `ownership`, and `vulnerabilities[]`.
  - **4-Way Deterministic PyPI License Cascade:**
    1. `info.license_expression` (PEP 639 SPDX string; covers `15/24` packages)
    2. Concise `info.license` (`<= 40` chars, normalized to SPDX; avoids full-text blobs in `scipy`, `polars`, `matplotlib`, `jupyterlab`)
    3. `info.classifiers` matching `License :: ...` (covers `seaborn` and full-text fallbacks)
    4. `UNKNOWN` (never assumed permissive)
- **Downloads Ingestion (`pypistats.org`):**
  - **Daily Check (`24` req/day, paced `>= 1.0s` between calls):** `GET https://pypistats.org/api/packages/{pep503_name}/recent` (`last_day`, `last_week`, `last_month`) and `GET https://pypistats.org/api/packages/{pep503_name}/overall?mirrors=false` (daily time series, bounded to `180 days`, e.g., earliest `2026-06-06` on `2026-12-04`).
  - **Polite Throttling:** Because `pypistats.org` is a free third-party wrapper over Google BigQuery Linehaul logs, enforce `concurrency = 1` and `1.0s` inter-request delay (`~24s` total).
  - **Explicit Window Tagging:** All PyPI download rows record `metric_window_days = 180` and `source_system = 'pypistats'` in `fact_adoption_metrics_daily` (`dim_data_source`).

### 2.4 Job D: deps.dev API v3 (`api.deps.dev/v3`)

- **URL Encoding & Transport Rules:**
  - Every path segment (`name`, `version`, `projectKey.id`) **must** be strictly percent-encoded (`urllib.parse.quote(val, safe="")`): `@nestjs/core` -> `%40nestjs%2Fcore`, `github.com/react/react` -> `github.com%2Freact%2Freact`. Unencoded slashes return `404 page not found`.
  - PyPI names are PEP 503 canonicalized (`scikit-learn`).
  - Always send `Accept-Encoding: gzip` (`10–16x` wire reduction; `jest@30.5.2` 324 nodes = `6,899 B` gzipped).
  - Honor `cache-control: public, max-age=3600` (`CC-BY 4.0` attribution required; non-legal-advice license disclaimer preserved).
- **Per-Package Execution Sequence (`NPM` / `PYPI`):**
  1. `GetPackage`: `GET /v3/systems/{SYS}/packages/{encoded_name}` -> confirms `isDefault` version, `publishedAt` history, `isDeprecated`.
  2. `GetVersion`: `GET /v3/systems/{SYS}/packages/{encoded_name}/versions/{encoded_ver}` -> retrieves `licenses[]`, direct `advisoryKeys[]`, `links[]`, `slsaProvenances[]`, `attestations[]`, `relatedProjects[]`, and `projectStatus` (PyPI).
  3. `GetRequirements` **AND** `GetDependencies` (parallel/paired):
     - `GET /v3/systems/{SYS}/packages/{encoded_name}/versions/{encoded_ver}:requirements` -> populates `fact_dependency_declaration`.
     - `GET /v3/systems/{SYS}/packages/{encoded_name}/versions/{encoded_ver}:dependencies` -> populates `fact_resolved_dependency_edge` & `fact_dependency_graph_snapshot`.
     - **Verified `~3+ Week` `:dependencies` Lag Handling:** If `:dependencies` returns `HTTP 404` (`dependencies not found`) for a recently published version (verified boundary in Phase 1: releases after `2026-11-10` returned `404` on `2026-12-04`), **do not** record `0` dependencies and **do not** substitute `:requirements` into `fact_resolved_dependency_edge`:
       - Set `dependency_resolution_status = 'REQUIREMENTS_FALLBACK'` (if no prior resolved version exists) or `'PRIOR_VERSION_CARRY'` (if a prior version in `GetPackage.versions[]`, e.g., `fastapi@0.162.4`, returns `:dependencies == 200`).
       - Record `resolved_for_version` alongside `target_version` so UI/Excel explicitly labels the lag.
       - Add the pending `(system, name, version)` to `pending_deps_dev_resolution` queue so daily runs re-check it until resolved.
  4. **Bounded Transitive Node Hydration (`depth <= 2`, `<= 2,500` nodes/root):**
     - Perform BFS from `SELF` (`node 0`) over `edges[]` up to `depth <= 2` with cycle detection.
     - Identify `bundled: true` nodes containing `>` (e.g., `npm>12.2.1>@npmcli/agent>agent-base`); **flag `is_bundled = true` and do not pass `>`-encoded paths to `GetVersion`**.
     - Collect unique `(system, name, version)` tuples across all 48 packages, subtract already-cached tuples (TTL `1h` for mutable `advisoryKeys`/`isDeprecated`; immutable `licenses`/`publishedAt` cached permanently), and issue deduplicated `GetVersion` requests (`concurrency <= 4`, `0.15s` pacing).
  5. **Project Scorecard Join (`GetProject`):**
     - Select highest-provenance project from `GetVersion.relatedProjects[]` (`SLSA_ATTESTATION` / `PYPI_PUBLISH_ATTESTATION` > `UNVERIFIED_METADATA`) and call `GET /v3/projects/{encoded_project_id}` (`~48` calls).
     - Record `scorecard.overallScore` and `scorecard.date` (`NULL` if absent, e.g., `fastapi`, or stale `> 100d` as observed on `zod`).

### 2.5 Job E: OSV.dev API v1 (`api.osv.dev/v1`)

- **Transport & Ecosystem Rules:**
  - Use an **HTTP/2-enabled client** (`httpx.Client(http2=True)`) to bypass HTTP/1.1's `32 MiB` response cap and eliminate repeated TLS handshakes.
  - Strictly enforce case-sensitive ecosystem strings: `"npm"` and `"PyPI"` (never `"pypi"`, which returns `HTTP 400 invalid ecosystem`).
- **Stage 1 — Batch Screening (`POST /v1/querybatch`):**
  - Chunk queries in batches of `<= 500` (hard API max `1,000`), covering:
    - **Dimension A (Active Version Exposure):** `48` target `(ecosystem, name, latest_version)` tuples + `~400–650` deduplicated depth-1/depth-2 transitive `(ecosystem, name, version)` tuples = `~450–700` queries (`1–2` HTTP calls total).
    - **Dimension B (Historical Package Profile — Weekly / On-Demand):** `48` versionless `(ecosystem, name)` queries (`1` HTTP call).
  - Handle per-item `next_page_token` pagination (triggered if any single query `> 1,000` vulns or total batch `> 3,000`).
- **Stage 2 — `modified` Timestamp Delta Hydration (`GET /v1/vulns/{id}`):**
  - `querybatch` returns minimal `{id, modified}` objects (`~76x` smaller than `/v1/query`).
  - Compare each returned `(id, modified)` against `dim_vulnerability.modified_at_utc`. Fetch `GET /v1/vulns/{id}` **only** for new IDs or IDs where `response.modified > stored.modified_at_utc`.
  - Also re-verify cached active advisories if absent from `querybatch` (since `querybatch` silently omits newly `withdrawn` records, whereas `GET /v1/vulns/{id}` returns `"withdrawn": "<RFC3339>"`).
- **Stage 3 — Mandatory Alias Connected-Component Clustering & Severity Resolution:**
  - Construct undirected graph linking `vuln.id` <-> every ID in `vuln.aliases[]` within each package/version exposure set.
  - Each connected component = **1 unique vulnerability cluster** (eliminates verified `2.00x` PyPI `GHSA-*` + `PYSEC-*` duplication) written to `dim_vulnerability` and `bridge_package_advisory`.
  - Resolve cluster severity deterministically: `CVSS_V4` vector -> `CVSS_V3` vector -> `database_specific.severity` (often recovered from sibling `GHSA-*` when `PYSEC-*` is null) -> **`UNKNOWN`** (never coerced to `0` or `LOW`). Flag any `MAL-*` record as `MALICIOUS_RELEASE`.
  - Attribution required in UI/exports: OSV.dev upstream sources (`CC-BY 4.0` GHSA/PYSEC/NVD; `Apache 2.0` OpenSSF `MAL-*`).

---

## 3. Workflow Schedule & Cadence Justification

OpenSource Radar runs **two distinct scheduled GitHub Actions workflows** (plus manual `workflow_dispatch`) rather than a single monolithic daily scrape:

| Dimension | Daily Lightweight Refresh (`ingest-daily.yml`) | Weekly Deep Enrichment (`ingest-weekly.yml`) |
| :--- | :--- | :--- |
| **Cron Schedule (UTC)** | `15 2 * * *` (`02:15 UTC` daily) | `30 3 * * 0` (`03:30 UTC` Sundays) |
| **Why This Time?** | Offsets from `:00` scheduler spikes; runs after `api.npmjs.org` and `pypistats.org` daily rollups settle. | Runs after Daily (`02:15 UTC`), giving full Sunday headroom without overlapping daily promotion. |
| **GitHub REST Scope** | Tier 1 only (`48` calls `GET /repos/{owner}/{repo}` with `If-None-Match`). | Tier 1 (`48`) + Tier 2 (`192–240`: `/languages`, `/releases`, `/contributors`, `/commits?since=7d`) + Tier 3 (`/tags` subset `~5–15`). |
| **npm & PyPI Metadata** | `npm /{pkg}/latest` (`24`) + `PyPI /simple/{pkg}/` (`24`). Full npm packument / PyPI version JSON **only** if `latest_version` changed! | Full npm packuments (`24`, gzip + ETag) + PyPI `/simple/` (`24`) + `/pypi/{pkg}/{ver}/json` (`24`) to refresh `yanked`, `deprecated`, maintainers, classifiers. |
| **Downloads** | `api.npmjs.org` (`3` calls, 14d window) + `pypistats.org` (`24` calls, `recent` + 14d `overall`). | Same (`3` + `24` calls) + reconciliation check on 30d window. |
| **deps.dev Scope** | **Delta-only:** Packages with new `latest_version` OR in `pending_deps_dev_resolution` (`404` retry queue). | **Full cohort refresh:** All `48` packages (`GetPackage`, `GetVersion`, `:requirements`, `:dependencies`), depth `<= 2` transitive `GetVersion` TTL refresh, + `48` `GetProject` Scorecards. |
| **OSV.dev Scope** | `querybatch` Dimension A (`48` latest + cached transitive nodes) + delta `/vulns/{id}` for changed `modified`. | `querybatch` Dimension A + Dimension B (48 versionless package profiles) + delta `/vulns/{id}`. |
| **Cadence Justification** | Daily snapshots capture fast-moving CVE disclosures (`OSV`), star/issue trends (`GitHub Tier 1`), release bumps, and download velocity at tiny quota/bandwidth cost (`~5–10` min total runtime). | Languages, contributors, 7d commit totals, full packuments (`42 MiB` `prisma`), transitive graph fan-out, and OpenSSF Scorecards (updated weekly/monthly) do not justify daily bandwidth or quota burn. |
| **Anti-60-Day-Disable Guard** | Commits updated `< 5 KB` `data/manifests/latest_valid.json` to `main` with `[skip ci]` on clean promotion. | Same atomic pointer commit; guarantees the public repository never hits GitHub's **60-day commit inactivity auto-disable** on `on: schedule` workflows. |

---

## 4. Dependency Ordering (DAG)

```mermaid
flowchart TD
    S0["S0: Preflight & Seed Load\n(validated_package_universe.csv, repository_mapping.csv,\nlatest_valid.json, etag_cache.json, GET /rate_limit)"]
    S1["S1: Registry Metadata & Downloads\n(npm /latest or full packument + api.npmjs.org;\nPyPI PEP 691 + /ver/json + pypistats.org)"]
    S2["S2: Repo Normalization & Monorepo Dedup\n(bare shorthand, /tags strip, 301 redirects,\nmonorepo_directory flag -> 48 unique repos <= 48)"]

    S3A["S3a: GitHub REST Enrichment\n(Tier 1 Daily / Tier 2+3 Weekly,\nGITHUB_TOKEN + ETag)"]
    S3B["S3b: deps.dev v3 Enrichment\n(GetPackage, GetVersion, :requirements,\n:dependencies + 404 fallback, depth<=2 BFS, GetProject)"]
    S3C["S3c: OSV.dev v1 Batch + Delta\n(/v1/querybatch for 48 roots + transitive nodes,\nmodified delta -> /v1/vulns/{id})"]

    S4["S4: Bronze Parquet Materialization\n(Streaming PyArrow + 6-col Provenance Envelope)"]
    S5["S5: Silver Normalization & Clustering\n(DuckDB 1GB/4 threads, OSV alias components,\n4-way PyPI license, Quarantine routing)"]
    S6["S6: Gold Marts, Scoring & Quality Fact\n(23 Canonical Tables, Category 1-4 strict separation,\nfact_data_quality_result)"]
    S7["S7: Static Export & Excel CI Validation\n(Static JSON <25 MiB + openpyxl 7-sheet .xlsx\n+ Ubuntu LibreOffice calculateAll)"]
    S8{"S8: Atomic Quality Gate\nPASS?"}
    S9_PASS["Promote: GitHub Release + Cloudflare Pages\n+ Commit latest_valid.json [skip ci]"]
    S9_FAIL["Abort Promotion: Keep Prior latest_valid.json\n& Publish Intact + CI Alert"]

    S0 --> S1
    S1 --> S2
    S2 --> S3A
    S1 --> S3B
    S2 --> S3B
    S3B --> S3C
    S1 --> S3C
    S3A --> S4
    S3B --> S4
    S3C --> S4
    S4 --> S5
    S5 --> S6
    S6 --> S7
    S7 --> S8
    S8 -->|"PASS"| S9_PASS
    S8 -->|"FAIL"| S9_FAIL
```

### Monorepo Deduplication Verification (`48 Packages -> 48 Unique Repos Today`)

Inspecting `validated_package_universe.csv` and `repository_mapping.csv` confirms:
- **Included Cohort:** `48` packages (`24 npm` + `24 PyPI`; excluding `angular`, `nestjs`, `pytorch`).
- **Monorepo-Hosted Packages (`10/48`, all npm):** `react` (`react/react`, `packages/react`), `@angular/core` (`angular/angular`, `packages/core`), `svelte` (`sveltejs/svelte`, `packages/svelte`), `nuxt` (`nuxt/nuxt`, `packages/nuxt`), `@nestjs/core` (`nestjs/nest`, `packages/core`), `vite` (`vitejs/vite`, `packages/vite`), `prisma` (`prisma/prisma-cli`, `packages/prisma`), `jest` (`jestjs/jest`, `packages/jest`), `vitest` (`vitest-dev/vitest`, `packages/vitest`), and `tailwindcss` (`tailwindlabs/tailwindcss`, `packages/tailwindcss`).
- **Exact Unique Repo Count:** Across the 48 validated packages, deduplicating on `(forge, canonical_owner_repo)` yields **48 unique repositories** (`<= 48` invariant holds at `48/48` today). Stage `S2` enforces deduplication before `S3a` so any future cohort addition sharing a monorepo (e.g., `react-dom` or `@angular/common`) fetches the shared GitHub repository **once per cycle** while preserving per-package `monorepo_directory` attribution in `dim_package` / `dim_repository`.

---

## 5. API Request Budget & Rate-Limit Management

### 5.1 Exact Request Budget Math (48-Package / 48-Repo Cohort)

*Assumptions:* `48` packages (`24 npm`, `24 PyPI`), `48` unique GitHub repos, `~550` unique depth-`<= 2` transitive dependency `(eco, pkg, ver)` nodes across the 48 roots (`~10–30` newly published/changed nodes/week after `T0`), `~2` package version bumps/day on average.

| Source & Endpoint Group | Published Rate Limit / Policy | `T0` Initial Bootstrap | Daily Run (Cold / `0%` Cache) | Daily Run (Steady-State w/ ETag & Delta) | Weekly Deep Run (Cold / Steady-State) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **GitHub REST** (`/rate_limit` + Tier 1/2/3) | **CI `GITHUB_TOKEN`:** `1,000 req/hr/repo` (`304` exempt)<br>**Local Unauth:** `60 req/hr/IP` (`304` counted) | `49` (Tier 1) + `207` (Tier 2/3) = **`256`** | `1` + `48` = **`49`** (`4.9%` of CI quota) | `1` + `~10–15` counted (`304`s exempt w/ `GITHUB_TOKEN`) | `1` + `48` + `192` + `~15` (Tier 3/pag.) = **`256`** (`25.6%` cold; `~80–110` counted w/ `304`) |
| **npm Registry** (`/{pkg}/latest`, `/{pkg}`) | No fixed public numeric cap; Cloudflare CDN | `24` full packuments = **`24`** | `24` `/latest` + `~2` full = **`26`** | `~2–6` `200` + `~20` `304` (`0` bytes) | `24` full packuments (`~6–10` `200`, `~14–18` `304`) = **`24`** |
| **npm Downloads** (`api.npmjs.org`) | Max `128` unscoped / `365d` bulk; scoped individual | `4` (2x22 unscoped chunks + 2x2 scoped) = **`6`** | `1` (22 unscoped) + `2` (scoped) = **`3`** | **`3`** | **`3`** |
| **PyPI Metadata** (`/simple/` PEP 691, `/ver/json`) | No fixed public numeric cap; Fastly CDN | `24` PEP 691 + `24` `/ver/json` = **`48`** | `24` PEP 691 + `~1` `/ver/json` = **`25`** | `~1–3` `200` + `~22` `304` (`0` bytes) | `24` PEP 691 + `24` `/ver/json` = **`48`** |
| **pypistats.org** (`/recent`, `/overall`) | Third-party wrapper; unstated dynamic limit | `24` `/recent` + `24` `/overall` = **`48`** | `24` `/recent` + `24` `/overall` = **`48`** *(paced 1s)* | **`48`** (or `24` `/overall` only = `24s`) | **`48`** *(paced 1s)* |
| **deps.dev v3** (`GetPackage`, `GetVersion`, `:deps`, `:reqs`, `GetProject`) | Dynamic `429` throttling; no static quota; `max-age=3600` | `192` core + `48` `GetProject` + `~550` transitive `GetVersion` = **`~790`** | `~2` new ver (`8`) + `~10` `404`-queue `:deps` = **`~18`** | **`~10–25`** | `192` core + `48` `GetProject` + `~550` TTL `GetVersion` = **`~790`** |
| **OSV.dev v1** (`/querybatch`, `/vulns/{id}`) | **Zero rate limits**; `1,000` queries/batch; HTTP/2 | `3` batch (`48` roots + `~550` trans + `48` hist) + `~250` `/vulns/{id}` = **`~253`** | `2` batch + `~0–5` changed `/vulns/{id}` = **`~2–7`** | **`~2–7`** | `3` batch + `~5–20` changed `/vulns/{id}` = **`~8–23`** |
| **TOTAL HTTP CALLS** | All 5 Sources Combined | **`~1,425` req** | **`~172` req** | **`~75–120` counted** | **`~1,177` req** (`~900` w/ `304`) |

### 5.2 Execution Mode Comparison (`GITHUB_TOKEN` vs. Personal PATs vs. Unauthenticated Fallback)

| Execution Mode | GitHub Hourly Cap | Who / Where | `304` Exempt? | 48-Repo Weekly Execution Strategy |
| :--- | :---: | :--- | :---: | :--- |
| **CI Ephemeral `GITHUB_TOKEN`** *(Production Primary)* | **`1,000 req/hr`** per repository (`15,000` GHEC) | GitHub Actions runner (`secrets.GITHUB_TOKEN`); **zero personal PATs/secrets** | **Yes** (`Authorization` header sent) | Runs `T0` (`256` calls = `25.6%`) and Weekly (`256` calls) in **1 single ~2-minute job** with `>= 74%` headroom. |
| **Personal Access Token (PAT)** *(Explicitly Avoided / Optional Override)* | `5,000 req/hr` per user | Not used in baseline; violates zero-personal-token requirement | Yes | Unnecessary for 48 repos (`256 << 1,000`). Only relevant if catalog ever scales above `~350+` repos. |
| **Unauthenticated Local Fallback** | **`60 req/hr`** per outbound IP | Developer MacBook (shared NAT IP risk!) | **No** (not guaranteed; budget `1` req per `304`) | Daily Tier 1 = `48` calls (**1 hourly window**, 12-req buffer). Weekly Tier 2 = `192–240` calls (**4–5 staggered hourly windows** at `48 req/hr`). **Never run full unauth loops on shared IPs during local dev.** |

### 5.3 Concurrency & Pacing Controls

- **GitHub REST:** `max_concurrency = 2`, `min_delay = 0.25s` (~8 req/sec max; stays orders of magnitude below GitHub's secondary limits of `100` concurrent requests and `900` REST points/minute).
- **deps.dev v3:** `max_concurrency = 4`, `min_delay = 0.15s` (~25 req/sec max; completes `~790` weekly calls in `~35–50s` without triggering `429`).
- **pypistats.org:** `max_concurrency = 1`, `min_delay = 1.0s` (`48` calls = `~48s`, protecting third-party BigQuery wrapper availability).
- **npm / PyPI / OSV.dev:** `max_concurrency = 4` (with `1`-at-a-time sequential streaming for large npm packuments `> 5 MiB` to honor the 8 GB M3 / `1GB` DuckDB memory discipline).

---

## 6. ETag & Conditional Requests Strategy

`osr-ingest` maintains a persistent `etag_cache.json` (keyed by canonical `source_url` + `auth_scope`) persisted alongside `latest_valid.json` (or cached via GitHub Actions `actions/cache` + state artifact):

| Source | Caching / Conditional Mechanism | Verified TTL / CDN Headers | `304 Not Modified` Behavior | Special Caveats & Rules |
| :--- | :--- | :--- | :--- | :--- |
| **GitHub REST** | `ETag` + `If-None-Match` (and `Last-Modified` fallback) | `ETag` quoted string (`"..."`) | Empty body (`0 B`); **primary quota-exempt ONLY when `Authorization` header is present** | Retain exact surrounding quotes in `If-None-Match`. Note: GitHub ETags can be token-scoped when `GITHUB_TOKEN` rotates per workflow run—verify hit rate in CI Smoke Gate; even if a token rotation causes `200`, `payload_sha256` dedup still prevents redundant Bronze/Silver writes! |
| **npm Registry** | `ETag` + `If-None-Match` | Cloudflare CDN (`cache-control: public, max-age=300`) | `HTTP 304`, `0` body bytes (verified `59.4 ms` on `lodash`) | Store separate ETags for `/{pkg}/latest` vs `/{pkg}` full packument (different `Vary: accept-encoding, accept` representations). |
| **PyPI Simple & JSON** | `ETag` + `If-None-Match` (+ `X-PyPI-Last-Serial`) | Fastly CDN (`cache-control: max-age=900, public`) | `HTTP 304`, `0` body bytes (verified on `fastapi/json` and `/simple/`) | Store separate ETags for `Accept: application/vnd.pypi.simple.v1+json` vs `/json`. |
| **deps.dev v3** | Local time-based & immutable-version cache | `cache-control: public, max-age=3600` (caching expressly permitted) | N/A (TTL cache hit skips HTTP call) | Cache `(system, name, version)` `GetVersion` **permanently** for immutable fields (`licenses`, `publishedAt`, `attestations`); refresh mutable fields (`advisoryKeys`, `isDeprecated`) only when `age > 7 days` (Weekly run) or version is in root cohort. |
| **OSV.dev v1** | Application-level `modified` timestamp delta | Freshness SLO `<= 15 min`; no ETag needed | Skip `GET /v1/vulns/{id}` when `querybatch.modified <= stored.modified_at_utc` | Never skip `querybatch` itself—`querybatch` is tiny (`~76x` smaller than `/query`) and detects newly published or modified advisories. |
| **npm Downloads & pypistats.org** | Closed-date window skip | Daily S3 / BigQuery rollups | Skip re-fetching closed dates (`date < today - 3d` npm; `< today - 2d` pypistats) | Only fetch the trailing `14-day` sliding window on daily runs (`18mo` / `180d` on `T0` only). |

---

## 7. Retry, Exponential Backoff, Jitter & Error Handling

Every HTTP client in `osr-ingest` enforces strict status-code routing with bounded wait ceilings (total single-run timeout `<= 25 min` in CI):

| HTTP Status / Error | Source(s) | Retryable? | Exact Backoff, Jitter & Handling Policy |
| :--- | :--- | :---: | :--- |
| **`200 OK`** | All | N/A | Validate `Content-Type` JSON, compute `payload_sha256`, write `.json.gz` + provenance sidecar. |
| **`301 / 302 / 307 / 308`** | GitHub, PyPI, npm | Follow (`<= 5` hops) | Follow `Location`. On GitHub `/repos/{owner}/{repo}` `301` (e.g., `facebook/react` -> `react/react`, `prisma/prisma` -> `prisma/orm`), **persist both `canonical_full_name` and `redirect_aliases[]` in `dim_repository`** so historical joins never break. |
| **`304 Not Modified`** | GitHub, npm, PyPI | N/A | Emit Bronze carry-forward provenance row (`http_status=304`, `unchanged_etag=true`, `payload_sha256` copied from prior LKG). |
| **`403` (GitHub Primary Quota)** | GitHub (`x-ratelimit-remaining: 0`) | Conditional | Read `x-ratelimit-reset` UTC epoch. If `reset_wait <= 120s`, sleep `reset_wait + uniform(1, 5)s` and retry once; if `reset_wait > 120s`, **halt GitHub stage cleanly**, mark remaining repos `CARRIED_FORWARD`, and do not stall CI runner. |
| **`403` (GitHub Secondary / Scope)** | GitHub (`remaining > 0`) | Depends | If `Retry-After` present -> secondary limit: sleep `Retry-After + uniform(1, 5)s` (max 3 tries). If `"Resource not accessible by integration"` -> token scope / IP allow-list block: **do not retry w/ same token**; fall back to unauth `GET` (if `60/hr` budget available) or `deps.dev GetProject`. |
| **`429 Too Many Requests`** | GitHub, deps.dev, pypistats | Yes (`<= 4` tries) | Honor `Retry-After` header (`+ uniform(0.5, 2.0)s` jitter, capped at `<= 60s`). If `Retry-After` absent, exponential backoff with full jitter: `sleep(random(0.5, 1.0) * min(60.0, 2.0 * (2 ** attempt)))`. |
| **`404` (`deps.dev :dependencies`)** | deps.dev v3 | **NO** | **Expected ~3+ week lag, non-fatal.** Do not retry, do not emit `0` deps. Set `dependency_resolution_status = 'REQUIREMENTS_FALLBACK'` / `'PRIOR_VERSION_CARRY'`, use `:requirements` + prior resolved graph, enqueue into `pending_deps_dev_resolution`. |
| **`404` (Other Sources)** | GitHub, npm, PyPI, OSV | **NO** | GitHub repo `404`: log `CRITICAL` in `fact_data_quality_result`, carry forward LKG within SLA. OSV `/vulns/{id}` `404`: non-fatal warning + skip. |
| **`400 / 422`** | All | **NO** | Contract/parameter bug (e.g., OSV `"pypi"` instead of `"PyPI"`, unencoded `%2F`, scoped bulk npm downloads). Abort offending entity to `quarantine/` and log `fact_data_quality_result`. |
| **`500 / 502 / 503 / 504` / Timeout** | All | Yes (`<= 3` tries) | Timeout `20s` connect+read (`45s` for `prisma`/`next` full packuments). Exponential backoff + jitter: `attempt 1: 1.5–3s`, `attempt 2: 3–6s`, `attempt 3: 6–12s`. On final failure, carry forward LKG with `is_stale = true`. |

---

## 8. Idempotency, Partial Failure Recovery, Run Manifests & Data Versioning

### 8.1 Content-Addressable Raw Storage & Run Identifiers

1. **Run Identity (`dim_ingestion_run`):** Every execution mints a UUIDv4 `pipeline_run_id`, records `run_mode` (`daily | weekly | backfill_t0 | replay_from_raw`), `started_at_utc`, `code_git_sha`, `trigger_type` (`ci_cron | workflow_dispatch | local`), and per-source request/error counters.
2. **Content-Addressable Blobs (`payload_sha256`):** Raw HTTP bodies are hashed (`SHA-256` over uncompressed JSON bytes) and stored deduplicated at `raw/{source}/sha256={prefix2}/{payload_sha256}.json.gz`, while run-level provenance sidecars index `(pipeline_run_id, source_url, fetched_at_utc, http_status, etag, payload_sha256)`. Re-running after a `304` or identical `200` writes **zero duplicate raw blobs**.
3. **Silver/Gold Partition Idempotency:**
   - All outputs for a run are built in an isolated directory: `staging/run_id={pipeline_run_id}/`.
   - Silver compaction deduplicates within `(ecosystem, natural_key, snapshot_date)` using `ROW_NUMBER() OVER (PARTITION BY natural_key, snapshot_date ORDER BY fetched_at_utc DESC) = 1`.
   - Re-running the same `snapshot_date` atomically replaces only that `snapshot_date=YYYY-MM-DD/` staging partition—never appending duplicate snapshot rows.

### 8.2 Atomic `latest_valid.json` Pointer Contract

Incomplete, crashed, or quality-failed runs **never** touch production paths or overwrite the last valid published dataset. Promotion happens **only** after `fact_data_quality_result` passes all blocking assertions (48/48 universe coverage, OSV cluster invariants, zero LibreOffice formula errors, Cloudflare `< 25 MiB` asset limits) by atomically updating **`data/manifests/latest_valid.json`** (which also serves as the lightweight `manifest.json` committed to `main` with `[skip ci]`):

```json
{
  "schema_version": "1.0.0",
  "lkg_run_id": "8f3c1e7a-9b2d-4c5e-a104-6d7e8f9a0b1c",
  "lkg_snapshot_date": "2026-12-05",
  "promoted_at_utc": "2026-12-05T02:24:18Z",
  "code_git_sha": "a1b2c3d4e5f6...",
  "release_tag": "v2026.12.05-run1",
  "cohort_coverage": { "expected": 48, "present": 48, "quarantined": 0 },
  "per_source_status": {
    "github_rest": { "status": "FRESH", "last_success_utc": "2026-12-05T02:17:04Z", "is_stale": false, "stale_since_utc": null, "consecutive_failures": 0 },
    "pypistats": { "status": "CARRIED_FORWARD", "last_success_utc": "2026-12-04T02:18:10Z", "is_stale": true, "stale_since_utc": "2026-12-05T02:19:00Z", "consecutive_failures": 1 }
  },
  "artifacts_sha256": {
    "gold_bundle_tar_zst": "...",
    "radar_duckdb": "...",
    "workbook_xlsx": "..."
  }
}
```

### 8.3 Sustained Multi-Run Outage Carry-Forward Policy

When an external source fails across multiple consecutive scheduled runs while other sources succeed:

1. **Carry-Forward Enrichment:** Silver/Gold pulls the last valid rows for the failed source from `latest_valid.json`'s `lkg_run_id`, preserves the original `fetched_at_utc`, and stamps **`is_stale = true`**, **`stale_since_utc = <timestamp of first consecutive failed run>`**, and `consecutive_failures += 1`.
2. **Escalation Tiers:**
   - **1–2 Consecutive Failures (`<= 48h`):** `status = 'CARRIED_FORWARD'` (`WARNING`). Pipeline **promotes** healthy sources (e.g., OSV advisories still update!) and renders an informational stale badge (`"PyPI downloads cached from YYYY-MM-DD"`).
   - **3–6 Consecutive Failures (`72h – 144h`):** `status = 'DEGRADED'`. Stale metrics are **excluded from day-over-day delta calculations** (preventing fake `0` drops) and display an amber UI/Excel degradation banner.
   - **Hard Outage Threshold (`> 7 days` / `168h` for core sources `npm`, `PyPI`, `OSV`, OR `> 2` quarantined packages):** Quality Gate **FAILS** and blocks promotion; `latest_valid.json` remains pinned to the prior valid dataset while GitHub Actions emits a failure notification. *(Note: `pypistats.org` is a third-party wrapper; if `pypistats` exceeds `7 days` outage, allow degraded promotion with PyPI download metrics explicitly marked `UNAVAILABLE` rather than blocking OSV security updates!)*

---

## 9. Backfill Strategy & Manual Rerun Procedure

### 9.1 Strict Category 1 vs. Category 3 Backfill Boundary

Per `historical_data_methodology.md`, ingestion enforces a hard boundary between native source history (**Category 1**) and platform-observed state (**Category 3**):

| Data Domain | Category | Backfill Allowed Pre-`T0`? | Exact Technical Bound & Implementation |
| :--- | :---: | :---: | :--- |
| **Package Releases & Publish Dates** | Cat 1 | **Yes (Full History)** | Backfill full lifetime release history on `T0` from `npm.time{}`, PyPI PEP 691 `files[].upload-time`, and `deps.dev GetPackage.versions[].publishedAt` into `fact_package_release`. |
| **npm Download Volume Series** | Cat 1 | **Partial (`<= 18 months`)** | `api.npmjs.org/downloads/range/{T0-548d}:{T0-1d}` into `fact_adoption_metrics_daily` (`metric_window_days = 548`). |
| **PyPI Download Volume Series** | Cat 1 | **Partial (`<= 180 days`)** | `pypistats.org/api/packages/{pkg}/overall?mirrors=false` (`~180 days`) into `fact_adoption_metrics_daily` (`metric_window_days = 180`). Pre-180d BigQuery is out of scope for zero-billing baseline. |
| **OSV Advisory Lifecycle** | Cat 1 | **Yes (Bounded Caveat)** | Full advisory `published`, `modified`, `withdrawn` timestamps into `dim_vulnerability` & `bridge_package_advisory` (preserving `published <= D` caveat). |
| **GitHub Commits & Releases** | Cat 1 | **Bounded (`90 days` on `T0`)** | Initial `T0` bootstrap fetches `since = T0 - 90d` (`max_pages=2`) to establish recent cadence without blowing rate limits. |
| **GitHub Stars, Forks, Open Issues, Watchers** | Cat 3 | **NO (Strictly Forward-Only from `T0`)** | GitHub REST exposes current counts only (`/stargazers` capped at ~40k, lacks unstars/forks/issues). `fact_repository_snapshot` begins strictly at `T0`. |
| **npm `deprecated` / PyPI `yanked` Transition Dates** | Cat 3 | **NO (Forward-Only)** | Registries expose current state without change timestamps; `fact_package_snapshot` tracks transitions forward from `T0`. |
| **Composite Risk Scores, Rankings & Selection Evals** | Cat 4 (from Cat 3) | **NO (Strictly Forward-Only from `T0`)** | `fact_ecosystem_health_snapshot`, `fact_dependency_risk_snapshot`, `fact_benchmark_ranking_snapshot`, and `fact_selection_evaluation` are **never fabricated pre-`T0`**. |

### 9.2 Manual Rerun & Offline Replay Procedure

Maintainers trigger reruns safely via GitHub Actions `workflow_dispatch` (or local `uv run osr-ingest`):
- **Inputs:**
  - `run_mode`: `daily | weekly | backfill_t0 | replay_from_raw`
  - `target_snapshot_date`: `YYYY-MM-DD` (defaults to today UTC)
  - `source_filter`: `all | github | npm | pypi | pypistats | deps_dev | osv`
  - `dry_run`: `true | false` (if `true`, executes Bronze/Silver/Gold/Quality Gate in `staging/` without publishing Releases or updating `latest_valid.json`)
- **Offline Raw Replay (`replay_from_raw`):** When fixing a normalization bug (e.g., PyPI license regex or OSV clustering rule), `replay_from_raw` reads immutable `.json.gz` + provenance sidecars from the target run's Raw archive, executes **0 external HTTP requests**, rebuilds Silver -> Gold -> `.xlsx` -> Static JSON, and promotes atomically upon Quality Gate pass.

---

## 10. Source-Specific Freshness Targets & SLA Table

| Source / Ingestion Job | Refresh Cadence | Target Freshness SLA | Known Upstream Lag | `is_stale=true` Warning Threshold | `DEGRADED` Threshold | Hard Gate / Escalation Policy |
| :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| **GitHub REST — Tier 1 Core** (`/repos/{owner}/{repo}`) | Daily (`02:15 UTC`) | `<= 24 hours` | Real-time (cached briefly on edge) | `> 36 hours` (`>= 2` failed runs) | `> 72 hours` (`>= 3` failed runs) | Carry forward up to `168h` (fallback to `deps.dev GetProject` counts if `GITHUB_TOKEN` blocked); fail promotion `> 168h` unless manual override. |
| **GitHub REST — Tier 2/3** (`/languages`, `/releases`, `/contributors`, `/commits`, `/tags`) | Weekly (`Sun 03:30 UTC`) | `<= 7 days` | `/contributors` cached a few hours; first 500 emails mapped | `> 9 days` | `> 14 days` | Carry forward weekly enrichment; never block Daily Tier 1 / OSV security runs for Tier 2 lag. |
| **npm Registry** (`/{pkg}/latest` & `/{pkg}`) | Daily fast / Weekly full | `<= 24 hours` | Cloudflare `max-age=300` (5 min) | `> 36 hours` | `> 72 hours` | **Critical core source:** Carry forward `<= 72h`; **block promotion `> 168h`**. |
| **npm Downloads** (`api.npmjs.org`) | Daily (`02:15 UTC`) | `<= 72 hours` *(latest bucket)* | **`1–3 days`** (AWS S3 map-reduce lag) | `> 5 days` without new daily bucket | `> 7 days` | Carry forward with `metric_window_days = 548`; exclude stale day deltas `> 7d`. |
| **PyPI Metadata** (PEP 691 `/simple/` & `/ver/json`) | Daily check / On-bump | `<= 24 hours` | Fastly `max-age=900` (15 min) | `> 36 hours` | `> 72 hours` | **Critical core source:** Carry forward `<= 72h`; **block promotion `> 168h`**. |
| **PyPI Downloads** (`pypistats.org`) | Daily (`02:15 UTC`) | `<= 48 hours` | `~24–48h` BigQuery Linehaul wrapper lag | `> 72 hours` | `> 96 hours` | Third-party service: carry forward `<= 7d`; if `> 7d`, allow degraded promotion with PyPI downloads marked `UNAVAILABLE` (`metric_window_days = 180`). |
| **deps.dev Metadata & `:requirements`** (`GetPackage`, `GetVersion`) | Daily delta / Weekly full | `<= 24h` (new ver) / `<= 7d` | `max-age=3600` (1 hr) | `> 48 hours` (delta) / `> 9 days` (full) | `> 72h` / `> 14d` | Carry forward LKG; fallback to registry `package.json` / `requires_dist` if needed. |
| **deps.dev `:dependencies`** (Resolved Graph) | Daily pending-queue / Weekly | `<= 30 days` *(bounded by upstream lag)* | **`~3+ weeks`** observed on new releases (`404`) | Immediate explicit status `REQUIREMENTS_FALLBACK` / `PRIOR_VERSION_CARRY` | `> 45 days` unresolved on active release | **Never fatal `404`.** Track `resolved_for_version` vs `target_version`; never emit `0` deps. |
| **deps.dev `GetProject` Scorecard** | Weekly (`Sun 03:30 UTC`) | `<= 7 days` fetch (`upstream varies`) | Upstream Scorecard scan age (`0–100+` days or absent) | N/A (preserve upstream `scorecard.date`) | N/A | Nullable `scorecard` is normal (`fastapi` has none); surface `scorecard.date` directly. |
| **OSV.dev Security** (`/querybatch` + `/vulns/{id}`) | Daily (`02:15 UTC`) | `<= 24 hours` | Upstream OSV SLO `<= 15 min` | `> 36 hours` | `> 48 hours` | **Critical security source:** Carry forward `<= 48h` with explicit stale warning; **block promotion `> 72h`** so stale security posture is never presented as fresh. |
