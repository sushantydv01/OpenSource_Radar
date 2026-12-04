# OpenSource Radar — Project State

- **Last Updated**: 2026-12-04T19:00:00+05:30
- **Current Phase**: Phase 3.2 Complete (Production Ingestion Engine & Raw/Bronze Pipeline; Awaiting Phase 3.3 Authorization)
- **Target Branch**: `main`
- **Remote Repository**: `https://github.com/sushantydv01/OpenSource_Radar.git`

## Remote Repository Verification

- Remote exists: Yes (`git ls-remote` exited 0)
- Visibility: Public (`HTTP/2 200` on `https://github.com/sushantydv01/OpenSource_Radar`)
- Initial remote state: Empty (0 refs, 0 commits, no initial `README.md`)
- Local repository initialized on `main` and linked to `origin`.

## Phase 1 Research Stream Status (Baseline `28cbae9`)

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
| A7 (ADRs) | `PHASE2_ARCHITECTURE_DECISIONS.md` | Complete | `bc04a8e` |
| Consolidation | `PHASE2_FINAL_REPORT.md`, final `PROJECT_STATE.md`, `README.md` | Complete | `c1c2381` |
| Reconciliation | `PHASE2_FINAL_RECONCILIATION.md` (table-count & cross-contract audit) | Complete | `cb97dff` |

## Key Phase 2 Architectural Decisions (`ADR-001`–`ADR-014`)

- **Static-First Public Topology (`ADR-007`, `ADR-008`):** GitHub Actions runs scheduled ingestion/ETL/Excel validation and exports 153 static JSON marts (`< 1 MiB` each) to **Cloudflare Pages** (unlimited bandwidth, zero cold starts), with **Cloudflare R2** + **GitHub Releases** for Parquet/`radar.duckdb`/`.xlsx` artifacts and an optional read-only FastAPI parity server (`/api/v1/*`).
- **23-Table Medallion Warehouse (`ADR-001`, `ADR-006`):** Immutable Raw `.json.gz` -> Bronze -> Silver -> Gold ZSTD Parquet + stateless DuckDB views, strictly separating Category 1–4 temporal lineage and enforcing `>= 7` / `>= 30` forward-only snapshot thresholds for Category 3 trends.
- **Data Quality & Upstream Caveat Controls (`ADR-003`–`ADR-005`, `ADR-011`, `ADR-013`, `ADR-014`):** 48 validated packages (`@angular/core`, `@nestjs/core`, `torch`), ephemeral `GITHUB_TOKEN` (`1,000 req/hr`, zero personal PATs), `deps.dev` `depth <= 2` (`<= 2,500` nodes) + `:requirements` lag fallback, OSV connected-component clustering + `UNKNOWN` floor (`>= 35.0`), PyPI `info.downloads = -1` rejection, and atomic `latest_valid.json` promotion gating.
- **Deterministic Analytics, Excel & M3 Guardrails (`ADR-009`, `ADR-010`, `ADR-012`):** 5 deterministic non-AI engines + 44 DuckDB SQL queries; 7-sheet `openpyxl` workbook (`INDEX`/`MATCH` + `SUMIFS`, zero PivotTables, Ubuntu CI LibreOffice UNO `calculateAll()` + `<= 1e-6` reconciliation); Python `3.12`/`3.13` via `uv`, DuckDB `memory_limit='1GB'`, `threads=4`, `NODE_OPTIONS="--max-old-space-size=1024"`, and zero Spark/Kafka/K8s.

## Phase 3.0 Scaffold & Local Validation Status

- **Python Environment & Packages:** Python `3.12.16` managed via `uv` (`62` packages installed in `.venv` via `uv sync --python 3.12`, `uv.lock` committed).
- **Package Boundaries (`src/radar/`):** `config`, `contracts`, `warehouse`, `api` implemented as Phase 3.0 foundation; `ingest`, `scoring`, `excel`, `static_export` stubbed as clean module boundaries for Phase 3.1+.
- **Shared Contracts (`packages/contracts/`):** TypeScript mirror of canonical enums, `API_VERSION = "1.0.0"`, `SCHEMA_VERSION = "1.0.0"`, `SCORING_MODEL_VERSION = "1.0.0"`, and `ApiResponse<T>` / `HealthPayload` envelopes.
- **Frontend (`apps/web/`):** Next.js `15.5.29` static export (`output: "export"`) with 7 structural placeholder routes (`/`, `/repositories`, `/ecosystems`, `/dependencies`, `/benchmarks`, `/selection-lab`, `/research`), zero fabricated metrics, and `466` npm packages (`package-lock.json` committed).
- **CI/CD & Tooling:** `.github/workflows/pr-ci.yml`, `Makefile`, `scripts/check_secrets.py`, `data/README.md`, `docs/development/GETTING_STARTED.md`.
- **Local M3 (8 GB RAM) Sequential Validation Results:**
  - `uv run ruff format --check src tests scripts` — passed (`19` files formatted)
  - `uv run ruff check src tests scripts` — passed
  - `uv run mypy src` — passed (`14` source files, `0` errors)
  - `uv run pytest -v` — `10 passed` in `1.31s` (`2.209s` wall)
  - `uv run pip-audit` — passed (`No known vulnerabilities found`)
  - `cd apps/web && npm run lint && npm run typecheck` — passed (`0` errors)
  - `cd apps/web && npm test` — `2` test files, `4 passed` in `1.02s` (`1.584s` wall)
  - `NODE_OPTIONS="--max-old-space-size=1024" NEXT_PUBLIC_API_MODE=static npm run build` — passed in `11.325s` wall (`2.5s` compile, `10/10` static pages, all 7 routes in `apps/web/out/`, all files `< 25 MiB`)

## Phase 3.1 Live GitHub Verification Status

- **Workflow Run:** `GitHub Source Smoke Verification #1` — Run ID [`47338137356`](https://github.com/sushantydv01/OpenSource_Radar/actions/runs/47338137356) (**Succeeded**).
- **Verified Live Endpoints (`GITHUB_TOKEN`):** `GET /rate_limit` (`200`, `remaining: 4,995`), 5 representative repositories (`react/react`, `vitejs/vite`, `colinhacks/zod`, `fastapi/fastapi`, `pydantic/pydantic` -> `200`), 2 conditional ETag requests (`vitejs/vite`, `fastapi/fastapi` -> `304`), and 1 negative probe (`404`).
- **Sanitized Artifact & Fixtures:** `github-smoke-evidence` (`2,345` bytes) uploaded with zero token leakage; offline contract suite (`19` tests) separates `tests/fixtures/github/real/` and `tests/fixtures/github/synthetic/` via `tests/fixtures/manifest.json`.
- **Report:** [`docs/research/phase-3/PHASE3_1_GITHUB_LIVE_VERIFICATION.md`](docs/research/phase-3/PHASE3_1_GITHUB_LIVE_VERIFICATION.md).

## Phase 3.2 Ingestion Engine & Raw/Bronze Status

- **Five Source Connectors (`src/radar/ingest/sources/`):** `github`, `npm`, `pypi`, `deps_dev`, and `osv` implemented on a shared bounded HTTP client (`http_client.py`, `retry.py`, `rate_limiter.py`, `cache.py`, `provenance.py`).
- **Immutable Raw & Bronze Parquet (`src/radar/ingest/{raw,bronze}/`):** Append-only gzipped JSON + `.meta.json` sidecars and 8 ZSTD Parquet datasets (`bronze_repository`, `bronze_package`, `bronze_package_release`, `bronze_dependency_declaration`, `bronze_dependency_edge`, `bronze_vulnerability_advisory`, `bronze_source_observation`, `bronze_ingestion_error`).
- **Orchestration, Quality Gates & CLI (`runner.py`, `manifest.py`, `validation.py`, `cli.py`):** Supports `dry_run` (`194`-request plan), `limited`, and `full` modes with staged atomic promotion (`latest_valid.json`) and `osr-ingest` CLI.
- **Controlled Live Limited-Run (`0d525714-bd11-441a-b9d0-9cddb9f8a264`):** `PUBLISHED` (`T0_BASELINE`, `4` packages across `npm,pypi,deps_dev,osv`, `26` requests -> `24` HTTP `200` + `2` HTTP `404` `:requirements` fallbacks, `8.105s` wall, `181.94 MB` peak RSS, Raw `2.5 MB`, Bronze `308 KB`, `0` checksum mismatches).
- **Workflow & Storage Decision:** [`.github/workflows/ingest.yml`](.github/workflows/ingest.yml) (`workflow_dispatch`, schedule commented out pending review) and [`docs/architecture/phase-3/INGESTION_STORAGE_DECISION.md`](docs/architecture/phase-3/INGESTION_STORAGE_DECISION.md) (GitHub Releases primary archive, R2 optional).

## Outstanding Risks & Unresolved Items

1. Phase 3.1 live-verified 5 representative GitHub repositories; full 48-repository ingestion coverage is verified in Phase 3.2.
2. `deps.dev :dependencies` ~3+ week lag (`404` on recent releases) and `pypistats.org` 180-day window / third-party reliability require graceful degradation & explicit UI badges.
3. Optional Cloudflare R2 setup vs. GitHub-Releases-only binary distribution to be confirmed at Phase 3 start.

## Commit & Push Log

- `2e513dd` — `chore: establish phase 1 research structure`
- `a334b95` — `research: evaluate historical data and deployment architecture`
- `89df325` — `research: validate deps.dev package and dependency endpoints`
- `e234e55` — `research: assess osv vulnerability data coverage`
- `900437b` — `research: validate npm and pypi registry metadata`
- `9512867` — `research: document github rest api feasibility`
- `28cbae9` — `docs: consolidate phase 1 feasibility findings`
- `3b5127b` — `docs: define system architecture and data flows`
- `aca80cd` — `docs: specify canonical data model and warehouse contracts`
- `dc94bbf` — `docs: design source ingestion and orchestration`
- `5625f39` — `docs: define deterministic analytical methodology`
- `6364645` — `docs: specify SQL EDA and Excel architecture`
- `5fd425f` — `docs: define frontend and API contracts`
- `ab81f64` — `docs: design deployment and CI CD architecture`
- `524978e` — `test: define quality and acceptance strategy`
- `bc04a8e` — `docs: record phase 2 architecture decisions`
- `c1c2381` — `docs: consolidate phase 2 architecture blueprint`
- `cb97dff` — `docs: complete phase 2 reconciliation audit`
- `2cb5ca6` — `chore: establish phase 3 project scaffold`
- `795ac5a` — `test: add github smoke workflow and 48-package validator`
- `d6111be` — `test: add sanitized github source contract fixtures`
- `0e1d188` — `docs: finalize phase 3.1 github live verification`
- `51d2495` — `feat: implement shared ingestion http infrastructure`
- `2a1bb27` — `feat: add github and package registry connectors`
- `fe37a34` — `feat: integrate dependency and vulnerability sources`
- `b0c910a` — `feat: implement immutable raw data storage`
- `848fa5f` — `feat: implement bronze parquet normalization`
- `af6657d` — `feat: add ingestion manifests and quality gates`
- `3f29ea8` — `test: add ingestion cli and end to end pipeline tests`

## Next Task

Await independent review and authorization to begin **Phase 3.3** (Silver normalization, Gold analytical marts, deterministic scoring, and SQL/Excel analytics).
