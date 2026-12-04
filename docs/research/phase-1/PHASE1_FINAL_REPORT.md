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

*Pending Stream R1.*

## 5. deps.dev Findings

*Pending Stream R2.*

## 6. OSV Findings

*Pending Stream R3.*

## 7. npm Findings

*Pending Stream R4.*

## 8. PyPI Findings

*Pending Stream R4.*

## 9. Package Universe Validation

*Pending Stream R4.*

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
