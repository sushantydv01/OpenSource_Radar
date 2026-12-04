# OpenSource Radar — Phase 1: Data Feasibility Research Report

*Status: In Progress (Initialized 2026-12-04)*

## 1. Executive Summary

*Pending completion of Research Streams R1–R5.*

## 2. Remote Repository Verification

- **Remote URL**: `https://github.com/sushantydv01/OpenSource_Radar`
- **Verification Timestamp**: `2026-12-04T10:38:35Z`
- **Status**: Verified through live testing. The repository exists, is publicly accessible (`HTTP/2 200` on web endpoint), and was genuinely empty (`git ls-remote` exited `0` with 0 refs and no initial `README.md`).
- **Action**: Local repository initialized on branch `main` and linked to `origin`. See [00_remote_repository_verification.md](00_remote_repository_verification.md).

## 3. Research Methodology

- Parallel independent research across five streams (R1: GitHub REST API, R2: deps.dev, R3: OSV.dev, R4: npm & PyPI registries + 48-package cohort, R5: Historical data, storage, DuckDB/hardware, Excel, and public deployment).
- Temporary raw artifacts stored outside Git in `~/Desktop/OpenSource_Radar_Phase1_Evidence/`.
- Every factual claim classified as: *Verified through live API testing*, *Verified through official documentation*, *Inferred from evidence*, *Recommended design decision*, or *Not verified*.

## 4. GitHub Findings

See [r1_github/r1_github_report.md](r1_github/r1_github_report.md) and [r1_github/github_endpoint_matrix.csv](r1_github/github_endpoint_matrix.csv).

- **Live Unauthenticated Observations (`Verified through live API testing`)**:
  - `GET /rate_limit` (`200 OK`, verified at `10:38:35Z`, `10:40:18Z`, and `11:02:49Z`) confirmed unauthenticated `core` = `60 req/hr` per IP (`0/60` remaining on this shared NAT IP until `2026-12-04T11:20:12Z`), `graphql.limit = 0` (completely disabled unauthenticated), and `search.limit = 10`.
  - `GET /repos/facebook/react` and `/repos/sushantydv01/OpenSource_Radar` returned **`HTTP 403`** (`Varnish`, `x-ratelimit-remaining: 0`, no `Retry-After`) while exhausted. Live `HTTP 200`/`304`/`404` payloads for repository endpoints remain **`Not verified`** in this session due to the `0/60` IP quota (`run_github_experiments.py` is prepared in external evidence for immediate execution after `11:20:12Z`). All 48 target `github.com/{owner}/{repo}` URLs were separately verified reachable (`HTTP HEAD 200`, including `facebook/react` `301 -> react/react`) in Stream R4.
- **Official Endpoint & Historical Constraints (`Verified through official documentation`)**:
  - `GET /repos/{owner}/{repo}` already includes `topics[]`, `license.{key, name, spdx_id}`, `archived`, `stargazers_count`, `forks_count`, and `subscribers_count` — making separate `/topics` and `/license` calls redundant.
  - `/stats/commit_activity` returns `202` on cold cache and fails with **`422` for repos `>= 10,000` commits**; `/contributors` maps only the first **500** author emails; `/stargazers` (`star+json`) caps at **~40,000 stars**; conditional **`304 Not Modified` is rate-limit-exempt only when authenticated with an `Authorization` header**.
- **48-Repository Budget (`Inferred from evidence` & `Recommended design decision`)**:
  - Unauthenticated local mode requires **48 req/day** (Tier 1 daily `/repos/{owner}/{repo}` in 1 hourly window) + **192 req/week** (Tier 2 `/languages`, `/releases`, `/contributors?per_page=10&anon=1`, `/commits?per_page=100&since=7d` across 4 hourly batches of `48 req/hr`) = `~538 req/week` (assuming `0%` unauth `304` quota savings).
  - Running scheduled collection in **GitHub Actions with ephemeral `GITHUB_TOKEN`** (`1,000 req/hr` per repo, zero personal tokens) completes all 240 requests in a single run and avoids shared-IP exhaustion.

## 5. deps.dev Findings

See [r2_deps_dev/r2_deps_dev_report.md](r2_deps_dev/r2_deps_dev_report.md) and [r2_deps_dev/deps_dev_endpoint_matrix.csv](r2_deps_dev/deps_dev_endpoint_matrix.csv).

- **Verified Endpoints & URL Rules (`Verified through official documentation` / `Verified through live API testing`)**:
  - `v3` REST uses colon-suffixed custom methods (`:requirements`, `:dependencies`, `:packageversions`), requires strict percent-encoding for scoped npm packages (`%40nestjs%2Fcore`; unencoded slashes return router `404`), and canonicalizes PyPI names per PEP 503 (`Scikit_Learn` -> `scikit-learn`).
- **Critical `:dependencies` Freshness Lag (`Verified through live API testing`)**:
  - `GetPackage`, `GetVersion`, and `:requirements` returned `200` for brand-new releases through `2026-12-04`, whereas `:dependencies` returned **`404 dependencies not found`** for every tested release published after `2026-11-10` (e.g., `fastapi@0.162.4` [2026-11-10] -> `200`; `0.162.5` [2026-11-11] through `0.165.1` [2026-12-03] -> `404`). Pipelines must fall back to `:requirements` or the latest prior resolved version rather than treating `404` as zero dependencies.
- **Declared vs. Resolved Semantics (`Verified through live API testing`)**:
  - **npm**: `:dependencies` includes `dependencies` + `optionalDependencies` (including cross-platform optional packages) and excludes `devDependencies` and `peerDependencies`; bundled packages appear with `bundled: true` and `>`-delimited paths.
  - **PyPI**: `:dependencies` evaluates PEP 508 markers for generic 64-bit Linux and excludes `extra == "..."` optional dependencies (e.g., `transformers@5.20.2`: `9` resolved direct vs `68` extra-gated requirements).
- **Performance, Scorecard Linkage & Licensing (`Verified through live API testing` / `Verified through official documentation`)**:
  - Measured latencies: `101–568 ms`; `:dependencies` gzipped wire size `132 B` (`zod@4.6.7`) to `6,899 B` (`jest@30.5.2`, 324 nodes / 643 edges).
  - OpenSSF Scorecard is **not** on `GetVersion` and requires joining `relatedProjects[]` to `GET /v3/projects/{id}` (where scorecards can still be missing or >100 days old).
  - Derived data is licensed **CC-BY 4.0**, caching is expressly permitted (`cache-control: public, max-age=3600`), and throttling is dynamic (`429`).

## 6. OSV Findings

See [r3_osv/r3_osv_report.md](r3_osv/r3_osv_report.md) and [r3_osv/osv_endpoint_matrix.csv](r3_osv/osv_endpoint_matrix.csv).

- **Verified Endpoints & Transport (`Verified through official documentation` / `Verified through live API testing`)**:
  - Zero-auth, zero-rate-limit public access across `POST /v1/query`, `POST /v1/querybatch` (up to `1,000` queries/request returning `{id, modified}` pairs), and `GET /v1/vulns/{id}` (HTTP/1.1 `32 MiB` cap; HTTP/2 unlimited).
  - Ecosystem strings are strictly case-sensitive (`"pypi"` -> HTTP `400 invalid ecosystem`); pagination verified on `Debian/linux` (`3,000`/page on `/v1/query`, `1,000`/page per item on `/v1/querybatch`). Withdrawn records are excluded from `/query` & `/querybatch` but returned by `GET /v1/vulns/{id}` with `withdrawn`.
- **Duplication & Severity Traps (`Verified through live API testing`)**:
  - **2.00x PyPI Duplication**: `PyPI/django` returned `324` raw records (`162 GHSA-*` + `162 PYSEC-*`) -> `162` unique alias clusters; `PyPI/requests` returned `16` -> `8`. Counting raw records inflates PyPI counts 2x.
  - **Missing Severity**: `39.2%` of `PyPI/django` and `31.3%` of `PyPI/requests` raw records omit both `severity[]` and `database_specific.severity` (mostly `PYSEC-*`), recoverable via `aliases` sibling `GHSA-*` records.
  - **Ecosystem Version Semantics**: `npm` relies primarily on `SEMVER` ranges (`3.6%` of `axios` enumerate `affected[].versions`), whereas `PyPI` uses `ECOSYSTEM` (PEP 440) with `affected[].versions` populated on `99.4%–100%` of tested records.
- **Explainable Methodology & Licensing (`Recommended design decision` / `Verified through official documentation`)**:
  - Separate **Dimension A (Version-Specific Active Exposure)** (alias-clustered, deterministic CVSS/severity resolution, `MAL-*` flag, minimum safe upgrade version) from **Dimension B (Historical Package Context)** so patched releases (e.g., `django@6.0.8`: 0 active) are never penalized for historical baggage.
  - Per-source attribution required (`CC-BY 4.0` GHSA/PYSEC/NVD, `Apache 2.0` OpenSSF `MAL-*`).

## 7. npm Findings

See [r4_package_registries/npm_feasibility_report.md](r4_package_registries/npm_feasibility_report.md) and [r4_package_registries/cross_ecosystem_comparison.md](r4_package_registries/cross_ecosystem_comparison.md).

- **Payload Sizes & Transport (`Verified through live API testing`)**: Across 26 npm candidates, full packuments (`GET /{pkg}`) totaled `194.78 MiB` uncompressed (median `2.21 MiB`, max `42.23 MiB` on `prisma` with `9,458` releases). `Accept-Encoding: gzip` cuts `prisma` to `5.44 MiB` (`87.1%`) and `next` to `2.30 MiB` (`92.4%`). `ETag` + `If-None-Match` returns `304 Not Modified` (`0` bytes).
- **Abbreviated Metadata Caveat (`Verified through live API testing`)**: `Accept: application/vnd.npm.install-v1+json` cuts total size `54.94%` (`87.78 MiB`), but **strips `time`, `maintainers`, `repository`, `license`, `keywords`, and `readme` (`0/26`)** while keeping `deprecated`. `GET /{pkg}/latest` (`120.4 KiB` total across 26 packages) preserves `repository`, `license`, `dependencies`, and `deprecated` without release history.
- **Downloads API (`Verified through official documentation` / `Verified through live API testing`)**: `api.npmjs.org` covers up to `18 months` (`1–3` day lag). Bulk comma-separated requests fail with **`HTTP 400`** if scoped packages (`@angular/core`, `@nestjs/core`) are included.

## 8. PyPI Findings

See [r4_package_registries/pypi_feasibility_report.md](r4_package_registries/pypi_feasibility_report.md) and [r4_package_registries/metadata_coverage_report.md](r4_package_registries/metadata_coverage_report.md).

- **Payload Sizes & Deprecations (`Verified through official documentation` / `Verified through live API testing`)**: `/pypi/{pkg}/json` totaled `34.55 MiB` across 25 candidates (max `5.96 MiB` on `ruff`, `1.05 MiB` gzipped), while `/pypi/{pkg}/{ver}/json` totaled `1.03 MiB` (`97.02%` smaller). PyPI `releases` in `/pypi/{pkg}/json` is officially deprecated in favor of PEP 691 `/simple/{pkg}/`, and `downloads` is **`-1` on 25/25 packages** (`pypistats.org/api/packages/{pkg}/recent` returned `200` on `25/25`, capped at `180 days`).
- **License & Yanked Fragmentation (`Verified through live API testing`)**: `15/25` use PEP 639 `license_expression` (`info.license == null`), `4/25` put full license text in `info.license`, `4/25` use short strings, `1/25` (`seaborn`) uses `classifiers` only, and `1/25` (`pytorch`) has none. `15/25` have yanked historical releases (`polars`: `67/435`).

## 9. Package Universe Validation

See [r4_package_registries/validated_package_universe.csv](r4_package_registries/validated_package_universe.csv) and [r4_package_registries/repository_mapping.csv](r4_package_registries/repository_mapping.csv).

- **Cohort Corrections (`Verified through live API testing` & `Recommended design decision`)**:
  1. `npm:angular` (EOL deprecated `1.8.3`, 10 OSV vulns) -> replaced with **`npm:@angular/core`** (`22.3.2`, `angular/angular`).
  2. `npm:nestjs` (abandoned 2015 `0.0.1` placeholder, missing repo) -> replaced with **`npm:@nestjs/core`** (`12.6.3`, `nestjs/nest`).
  3. `pypi:pytorch` (official placeholder `1.0.2`, missing repo/license, triggers `PYSEC-2026-1856`) -> replaced with **`pypi:torch`** (`2.15.0`, `pytorch/pytorch`).
- **Final Validated 48-Package Universe (`24 npm + 24 PyPI`)**: All 48 packages returned `HTTP 200` on registry + downloads APIs, have identifiable licenses, and resolved to unique `HEAD 200` GitHub `owner/repo` slugs (with parser rules for `next` bare shorthand `vercel/next.js`, `react` `facebook->react` `301`, `prisma` `8.0.0-rc.40` & `prisma-cli`/`orm`, `tensorflow` `Download` URL, and `10/24` npm monorepos).

## 10. Historical Data Strategy

See [r5_architecture/historical_data_methodology.md](r5_architecture/historical_data_methodology.md).

- **Four-Layer Separation** (`Recommended design decision`):
  1. **Source-Provided Historical Events**: `npm.time`, `PyPI` PEP 691/700 Simple JSON `upload-time` (legacy `/pypi/{pkg}/json` `releases` deprecated), `deps.dev` `publishedAt`, `OSV.dev` `published`/`modified`/`withdrawn`, and windowed download series (`~18 months` npm, `180 days` `pypistats.org`) (`Verified through live API testing` / `Verified through official documentation`).
  2. **Current-State Metadata**: GitHub `stargazers_count`/`forks_count`/`open_issues_count`/`archived`, npm `dist-tags`/`deprecated`, PyPI `yanked`, `deps.dev` `isDefault`/`isDeprecated`.
  3. **Forward-Only Snapshots (`T0` onward)**: Daily/weekly snapshots starting from the first approved ingestion run (`T0`).
  4. **Derived Historical Metrics**: Release cadence, exposure durations, and versioned composite risk trajectories.
- **No Pre-`T0` Fabrication**: Stars/forks/open issues, yank transition dates, and composite Radar Risk Scores are strictly forward-only.

## 11. Data Architecture

See [r5_architecture/conceptual_warehouse_design.md](r5_architecture/conceptual_warehouse_design.md) and [r5_architecture/duckdb_hardware_feasibility.md](r5_architecture/duckdb_hardware_feasibility.md).

- **Medallion Layout**: Immutable `.json.gz` Raw -> Bronze Parquet (with `source_url`, `fetched_at_utc`, `http_status`, `etag`, `payload_sha256`, `pipeline_run_id`) -> Silver Parquet (deduplicated, normalized) -> Gold ZSTD Parquet (`ecosystem={npm|pypi}/snapshot_date=YYYY-MM-DD/` for snapshots) -> stateless DuckDB views (`read_parquet(..., hive_partitioning=true, union_by_name=true)`).
- **8 GB Apple M3 Guardrails**: `DuckDB CLI v2.0.0` defaults to `6.3 GiB` RAM and `8` threads (`Verified through live API testing`). Enforce `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false`, `temp_directory` spill locally, `NODE_OPTIONS="--max-old-space-size=1024"`, streaming JSON extraction, and bounded dependency depth (`<= 2`). Spark, Kafka, and Kubernetes are explicitly rejected.
- **Python Compatibility**: Core libraries (`duckdb 2.0.1` `cp312-abi3`, `pyarrow 26.0.1`, `pydantic-core 2.50.5`, `fastapi`, `openpyxl`, `uvicorn`) resolve on `Python 3.14.3` via `uv` (`Verified through live API testing`), but pinning `Python 3.12`/`3.13` via `uv` is recommended for secondary extension and CI parity.

## 12. Excel Feasibility

See [r5_architecture/excel_feasibility_report.md](r5_architecture/excel_feasibility_report.md).

- **`openpyxl 3.1.5` Limitations (`Verified through official documentation`)**: Writes formulas as strings only and **does NOT evaluate/calculate formulas** (cached values remain `None` until recalculated in Excel/LibreOffice). Cannot build PivotTables/PivotCharts from scratch.
- **Compatibility & Sensitivity Pattern (`Recommended design decision`)**: Use `INDEX`/`MATCH` + `SUMIFS` (avoiding unprefixed `XLOOKUP`, which requires `_xlfn.` and LibreOffice `24.8+`). Build sensitivity modeling via an explicit formula-driven Scenario Matrix, embed precomputed KPI summary values alongside live simulator formulas, and run LibreOffice headless (`oDoc.calculateAll()`) validation in Ubuntu CI (`soffice`/`libreoffice` is not installed locally).

## 13. Public Deployment

See [r5_architecture/deployment_comparison.md](r5_architecture/deployment_comparison.md).

- **Recommended Primary Pattern (`Recommended design decision`)**: **Static-First** — scheduled **GitHub Actions** (public repo unlimited minutes, `GITHUB_TOKEN` `1,000 req/hr`, plus lightweight manifest commit to avoid the **60-day schedule auto-disable** rule) -> **Cloudflare Pages** (unlimited static bandwidth, `< 25 MiB` per file, `< 20,000` files) or **Vercel Hobby** (strictly non-commercial) + **GitHub Releases / Cloudflare R2** for Parquet/`.xlsx` downloads.
- **Thin Backend Trade-offs (`Verified through official documentation`)**: Render Free (`512 MB` RAM, `5 GB/mo` bandwidth, 15-min idle sleep with 30–60s cold start, ephemeral disk) and Railway (`0.5 GB` RAM, 5–10 min sleep) are optional only if dynamic server-side `.xlsx` filtering is later required.

## 14. Consolidated Source Matrix

*Pending Streams R1–R4.*

## 15. Risk Register

*Pending consolidation across Streams R1–R5.*

## 16. Architecture Constraints

See [r5_architecture/recommended_architecture_constraints.md](r5_architecture/recommended_architecture_constraints.md).

- Pin Python `3.12`/`3.13` via `uv`; bound local DuckDB (`1GB` RAM, `4` threads) and Node (`1024MB` heap); reject Spark/Kafka/Kubernetes.
- Initial approved seed universe is **48 packages** (bounded traversal depth `<= 2`, `<= 2,500` nodes/root).
- Static-first deployment on Cloudflare Pages (`< 25 MiB`/asset) + GitHub Actions (`GITHUB_TOKEN`, anti-60-day-disable manifest commit) + Releases/R2 for large artifacts; zero MacBook dependency.
- Excel workbooks use `INDEX`/`MATCH` + `SUMIFS`, explicit formula Scenario Matrices, precomputed summary values, and Ubuntu CI LibreOffice formula verification.

## 17. Final Feasibility Verdict

*Pending completion of Streams R1–R5.*

## 18. Phase 2 Recommendations

*Pending completion of Streams R1–R5.*

## 19. Outstanding Questions

*Pending completion of Streams R1–R5.*
