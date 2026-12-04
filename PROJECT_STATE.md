# OpenSource Radar — Project State

- **Last Updated**: 2026-12-04T16:33:00+05:30
- **Current Phase**: Phase 1 — Data Feasibility Research
- **Target Branch**: `main`
- **Remote Repository**: `https://github.com/sushantydv01/OpenSource_Radar.git`

## Remote Repository Verification

- Remote exists: Yes (`git ls-remote` exited 0)
- Visibility: Public (`HTTP/2 200` on `https://github.com/sushantydv01/OpenSource_Radar`)
- Initial remote state: Empty (0 refs, 0 commits, no initial `README.md`)
- Local repository initialized on `main` and linked to `origin`.

## Research Stream Status

| Stream | Scope | Status | Commit Hash |
| :--- | :--- | :--- | :--- |
| Setup | Remote verification & Phase 1 research structure | Complete | `2e513dd` |
| R1 | GitHub REST API feasibility | Complete (live `403` & `/rate_limit` verified; live `200`/`304` repo payloads `Not verified` due to shared IP `0/60` quota until `11:20:12Z`) | Included in R1 commit |
| R2 | deps.dev API v3 feasibility | Complete | `89df325` |
| R3 | OSV.dev security vulnerability API feasibility | Complete | `e234e55` |
| R4 | npm & PyPI registry metadata + 48-package universe | Complete | `900437b` |
| R5 | Historical data, storage, DuckDB/M3 8GB, Excel & deployment | Complete | `a334b95` |
| Consolidation | Consolidated source matrix & `PHASE1_FINAL_REPORT.md` | Pending | Pending |

## Data Source Decisions

- *Pending completion of Streams R1–R5.*

## Outstanding Risks

1. Unauthenticated GitHub REST API core quota (`60/hr` per IP) was observed already exhausted (`0/60` remaining until `2026-12-04T11:20:12Z` / `16:50:12 IST`).
2. Local host Python is `3.14.3`; wheel compatibility for data/backend stack remains to be verified in R5.
3. Hardware constraint: Apple M3 with 8 GB unified memory requires bounded, streaming ingestion and disciplined memory limits.

## Key Findings Summary (Updated Incrementally)

- **R1 (GitHub REST API)**:
  - **Accept with Restrictions**: Live unauthenticated testing confirmed `GET /rate_limit` (`200 OK`, `core: 0/60`, `graphql.limit: 0`, `search: 10/10`) and `HTTP 403` primary rate-limit exhaustion on `/repos/*` (`Varnish`, `x-ratelimit-remaining: 0`, no `Retry-After`). Live `200`/`304`/`404` repository payloads remain `Not verified` in Phase 1 because the shared IP quota resets at `11:20:12Z`; `run_github_experiments.py` is staged in external evidence for post-reset execution.
  - **48-Repo Budget (`Inferred from evidence` & `Recommended design decision`)**: Daily core `GET /repos/{owner}/{repo}` (`48 req/day` in 1 hourly window) + weekly enrichment (`192 req/week` across 4 staggered hourly batches of `48 req/hr`) fits inside `60/hr` unauthenticated, while **optional GitHub Actions `GITHUB_TOKEN`** (`1,000 req/hr` per repo, zero personal tokens) eliminates shared-IP exhaustion and enables `304` quota exemption.
- **R2 (deps.dev API v3)**:
  - **Accept with Restrictions**: Free unauthenticated access, `CC-BY 4.0` derived graph/association data, express caching permission (`cache-control: public, max-age=3600`, `access-control-allow-origin: *`).
  - **Critical Freshness Caveat**: `:dependencies` returned HTTP `404` for every tested release published after `2026-11-10` (~3+ week lag as of `2026-12-04`), whereas `GetPackage`, `GetVersion`, and `:requirements` were fresh up to `2026-12-04` (`Verified through live API testing`). Must pair `:dependencies` with `:requirements` fallback.
  - **URL & Resolution Semantics**: Scoped npm names require full percent-encoding (`%40nestjs%2Fcore`); `:dependencies` excludes npm `devDependencies`/`peerDependencies` and PyPI `extra ==` optional dependencies, and encodes bundled npm nodes with `>` paths.
- **R3 (OSV.dev Security Data)**:
  - **Accept with Restrictions**: Zero-auth, zero-rate-limit public API (`POST /v1/query`, `POST /v1/querybatch`, `GET /v1/vulns/{id}`) plus GCS bulk dumps (`gs://osv-vulnerabilities/{ECOSYSTEM}/all.zip` + `modified_id.csv`); per-source licensing (`CC-BY 4.0` GHSA/PYSEC/NVD, `Apache 2.0` `MAL-*`).
  - **2.00x PyPI Duplication & Missing Severity Traps (`Verified through live API testing`)**: Package queries return both `GHSA-*` and `PYSEC-*` for the same CVE (`PyPI/django`: 324 raw -> 162 alias clusters); `39.2%` of `PyPI/django` raw records omit all severity fields (mostly `PYSEC-*`), recoverable via `aliases` sibling `GHSA-*` records.
  - **Two-Dimension Exposure Model (`Recommended design decision`)**: Separate Version-Specific Active Exposure (alias-deduped, CVSS/severity resolved, `MAL-*` flagged, deterministic safe-upgrade version) from Package Historical Advisory Profile (context only, never a penalty score).
- **R4 (npm & PyPI Registries + 48-Package Universe)**:
  - **Accept with Restrictions**: `registry.npmjs.org`, `pypi.org`, `api.npmjs.org` (scoped packages fail bulk `HTTP 400`, query individually), and `pypistats.org` (`180-day` window; **PyPI JSON `downloads: -1` rejected**). Both registries support `Accept-Encoding: gzip` (`82–92%` reduction) and `ETag` / `304 Not Modified`.
  - **npm `install-v1+json` Trap (`Verified through live API testing`)**: Strips `time`, `maintainers`, `repository`, `license`, `keywords`, and `readme` (`0/26`) while still reaching `24.61 MiB` (`next`). Use `GET /{pkg}/latest` (`1–16 KiB`) for daily checks + gzipped full packument with `ETag` when release history is needed.
  - **Cohort Corrections (`Verified through live API testing` & `Recommended design decision`)**: Replaced 3 invalid/placeholder packages: `npm:angular` (EOL deprecated 1.8.3) -> `npm:@angular/core`; `npm:nestjs` (abandoned 2015 `0.0.1` placeholder) -> `npm:@nestjs/core`; `pypi:pytorch` (official placeholder `1.0.2`) -> `pypi:torch`. All **48 validated packages** (`24 npm + 24 PyPI`) verified `HTTP 200` with live-verified (`HEAD 200`) GitHub `owner/repo` mappings (handling `react` `facebook->react` move, `next` bare shorthand, `prisma` RC-as-latest & `prisma-cli`/`orm` redirect, and `tensorflow` `Download` URL extraction).
- **R5 (Data Architecture, Hardware, Excel & Deployment)**:
  - **Historical Data**: Native historical events exist in npm `time`, PyPI PEP 691/700 Simple JSON `upload-time` (legacy `/pypi/{pkg}/json` `releases` deprecated), `deps.dev` `publishedAt`, and `OSV.dev` `published`/`modified`. Downloads are windowed (`~18 months` npm, `180 days` `pypistats.org`). GitHub stars/forks/issues and composite risk scores cannot be backfilled and must be collected forward-only from `T0`.
  - **DuckDB / 8 GB M3**: `DuckDB CLI v2.0.0` defaults to `6.3 GiB` RAM and `8` threads (`Verified through live API testing`); Phase 2+ must cap DuckDB at `memory_limit='1GB'`, `threads=4`, `preserve_insertion_order=false` locally (and `<= 256MB` in 512 MB containers). Recommend pinning Python `3.12`/`3.13` via `uv` even though core wheels resolve on `3.14.3`. Explicitly reject Spark, Kafka, and Kubernetes.
  - **Excel (`openpyxl 3.1.5`)**: Does **not** evaluate formulas or create PivotTables/PivotCharts from scratch; use `INDEX`/`MATCH` + `SUMIFS`, explicit formula-driven Scenario Matrices, precomputed KPIs alongside live formula tabs, and LibreOffice headless recalculation validation in Ubuntu CI (`soffice` is absent locally).
  - **Public Deployment**: Static-first architecture recommended (GitHub Actions scheduled ETL + anti-60-day-disable manifest commit -> Cloudflare Pages `< 25 MiB`/file + GitHub Releases/R2 for large Parquet/`.xlsx` downloads; Render/Railway 512 MB free containers optional only for dynamic filtering/exports).

## Commit & Push Log

- `2e513dd` — `chore: establish phase 1 research structure` (pushed & verified on `origin/main`)
- `a334b95` — `research: evaluate historical data and deployment architecture` (pushed & verified on `origin/main`)
- `89df325` — `research: validate deps.dev package and dependency endpoints` (pushed & verified on `origin/main`)
- `e234e55` — `research: assess osv vulnerability data coverage` (pushed & verified on `origin/main`)
- `900437b` — `research: validate npm and pypi registry metadata` (pushed & verified on `origin/main`)

## Next Task

Commit and push Stream R1 deliverables, then complete final Phase 1 consolidation (`data_source_matrix.csv`, `PHASE1_FINAL_REPORT.md`, `PROJECT_STATE.md`).
