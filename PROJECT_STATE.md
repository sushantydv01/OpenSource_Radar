# OpenSource Radar — Project State

- **Last Updated**: 2026-12-04T17:09:00+05:30
- **Current Phase**: Phase 2 — Architecture Design & Technical Contracts (**In Progress**)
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
| R1 | GitHub REST API feasibility | Complete (live `/rate_limit` `200` & `/repos/*` `403` verified; live `200`/`304` repo payloads `Not verified` due to shared IP `0/60` quota until `11:20:12Z`) | `9512867` |
| R2 | deps.dev API v3 feasibility | Complete | `89df325` |
| R3 | OSV.dev security vulnerability API feasibility | Complete | `e234e55` |
| R4 | npm & PyPI registry metadata + 48-package universe | Complete | `900437b` |
| R5 | Historical data, storage, DuckDB/M3 8GB, Excel & deployment | Complete | `a334b95` |
| Consolidation | Consolidated `data_source_matrix.csv` & `PHASE1_FINAL_REPORT.md` | Complete | `28cbae9` |

## Phase 2 Architecture Stream Status

| Stream | Deliverable(s) | Status | Commit Hash |
| :--- | :--- | :--- | :--- |
| A1 | `SYSTEM_ARCHITECTURE.md` | Complete | `3b5127b` |
| A2 | `CANONICAL_DATA_MODEL.md`, `DATA_CONTRACTS.md` | Complete | `aca80cd` |
| A3 | `INGESTION_ARCHITECTURE.md` | Complete | `dc94bbf` |
| A4 | `ANALYTICAL_METHODOLOGY.md` | Complete | `5625f39` |
| A5 | `SQL_AND_EDA_SPECIFICATION.md`, `EXCEL_ANALYTICS_SPECIFICATION.md` | Complete | `6364645` |
| A6 (API & UI) | `API_AND_FRONTEND_CONTRACTS.md` | Complete | `5fd425f` |
| A6 (Deploy & CI/CD) | `DEPLOYMENT_AND_CICD.md` | Complete | `ab81f64` |
| A7 (QA & Security) | `TESTING_AND_ACCEPTANCE_STRATEGY.md` | Complete | `524978e` |
| A7 (ADRs) | `PHASE2_ARCHITECTURE_DECISIONS.md` | Complete | Included in A7b commit |
| Consolidation | `PHASE2_FINAL_REPORT.md`, final `PROJECT_STATE.md` | Pending | Pending |

## Data Source Decisions

### Accepted (with Restrictions)
- **GitHub REST API (Core/Enrichment)** — `ACCEPT WITH RESTRICTIONS` (use `GITHUB_TOKEN` in Actions CI `1,000/hr` or staggered `48 req/hr` unauthenticated; skip `/topics` & `/license`; avoid `/stats/*` & `/stargazers`).
- **deps.dev API v3** — `ACCEPT WITH RESTRICTIONS` (pair `:dependencies` with `:requirements` fallback due to `404` on post-`2026-11-10` releases; `CC-BY 4.0` attribution).
- **OSV.dev API v1 (+ GCS Bulk Dumps)** — `ACCEPT WITH RESTRICTIONS` (deduplicate PyPI 2.00x `GHSA-*`/`PYSEC-*` inflation via `aliases`; recover missing `PYSEC-*` severity via sibling `GHSA-*`; per-source attribution).
- **npm Registry & Downloads API (`registry.npmjs.org`, `api.npmjs.org`)** — `ACCEPT WITH RESTRICTIONS` (use `gzip` + `ETag` + `/{pkg}/latest`; avoid `install-v1+json` for metadata; query scoped downloads individually; 18-mo window).
- **PyPI JSON & PEP 691 Simple API (`pypi.org`)** — `ACCEPT WITH RESTRICTIONS` (prefer PEP 691 `/simple/` over deprecated `releases`; use 3-tier license extraction cascade).
- **pypistats.org Recent Downloads** — `ACCEPT WITH RESTRICTIONS` (180-day rolling window; third-party service over PyPI Linehaul).

### Rejected
- **GitHub GraphQL API** — `REJECT` (`graphql.limit = 0` unauthenticated).
- **GitHub `/stats/commit_activity`, `/stats/contributors`, `/stargazers`** — `REJECT` (`202`/`422` `>= 10k` commits; `40k` star pagination cap).
- **PyPI JSON `info.downloads`** — `REJECT` (hardcoded `-1` on 25/25 packages).

## Validated Package Universe (48 Packages: 24 npm + 24 PyPI)

- Replaced `npm:angular` -> `npm:@angular/core`, `npm:nestjs` -> `npm:@nestjs/core`, and `pypi:pytorch` -> `pypi:torch`.
- Full validated inventory and verified GitHub `owner/repo` mappings recorded in [docs/research/phase-1/r4_package_registries/validated_package_universe.csv](docs/research/phase-1/r4_package_registries/validated_package_universe.csv) and [docs/research/phase-1/r4_package_registries/repository_mapping.csv](docs/research/phase-1/r4_package_registries/repository_mapping.csv).

## Outstanding Risks

1. Unauthenticated GitHub IP rate-limit exhaustion (`0/60` observed until `11:20:12Z`); live `200`/`304` repo payloads remain unverified until post-reset run.
2. `deps.dev` `:dependencies` ~3+ week lag (`404` on recent releases).
3. 8 GB Apple M3 unified memory ceiling (`DuckDB v2.0.0` `6.3 GiB` default must be capped at `1GB`).
4. OSV.dev 2.00x PyPI duplication and `31–39%` missing severity on `PYSEC-*` records.
5. Free-tier backend 512 MB RAM & cold starts (mitigated by Static-First Cloudflare Pages + GitHub Actions CI).
6. GitHub Actions 60-day schedule auto-disable (mitigated by manifest auto-commits).
7. `openpyxl` unevaluated formula cache (`None` without Excel/LibreOffice recalculation).

## Commit & Push Log

- `2e513dd` — `chore: establish phase 1 research structure` (pushed & verified on `origin/main`)
- `a334b95` — `research: evaluate historical data and deployment architecture` (pushed & verified on `origin/main`)
- `89df325` — `research: validate deps.dev package and dependency endpoints` (pushed & verified on `origin/main`)
- `e234e55` — `research: assess osv vulnerability data coverage` (pushed & verified on `origin/main`)
- `900437b` — `research: validate npm and pypi registry metadata` (pushed & verified on `origin/main`)
- `9512867` — `research: document github rest api feasibility` (pushed & verified on `origin/main`)
- `28cbae9` — `docs: consolidate phase 1 feasibility findings` (pushed & verified on `origin/main`)
- `3b5127b` — `docs: define system architecture and data flows` (pushed & verified on `origin/main`)
- `aca80cd` — `docs: specify canonical data model and warehouse contracts` (pushed & verified on `origin/main`)
- `dc94bbf` — `docs: design source ingestion and orchestration` (pushed & verified on `origin/main`)
- `5625f39` — `docs: define deterministic analytical methodology` (pushed & verified on `origin/main`)
- `6364645` — `docs: specify SQL EDA and Excel architecture` (pushed & verified on `origin/main`)
- `5fd425f` — `docs: define frontend and API contracts` (pushed & verified on `origin/main`)
- `ab81f64` — `docs: design deployment and CI CD architecture` (pushed & verified on `origin/main`)
- `524978e` — `test: define quality and acceptance strategy` (pushed & verified on `origin/main`)

## Next Task

Commit and push `PHASE2_ARCHITECTURE_DECISIONS.md`, then complete final Phase 2 consolidation (`PHASE2_FINAL_REPORT.md` + `PROJECT_STATE.md`).
