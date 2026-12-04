# OpenSource Radar — Phase 3.2 Execution Report

- **Phase:** 3.2 — Production Ingestion Engine & Raw/Bronze Data Pipeline
- **Status:** **COMPLETE** (All 5 connectors, Raw/Bronze layers, manifests/DQ gates, CLI, workflow, and tests verified; awaiting Phase 3.3 authorization)

## 1. Controlled Live Limited-Run Verification

Executed `osr-ingest run --mode limited --sources npm,pypi,deps_dev,osv --packages react,zod,fastapi,pydantic` into an isolated scratch data directory:
- **Run ID:** `0d525714-bd11-441a-b9d0-9cddb9f8a264`
- **Status:** `PUBLISHED` (`T0_BASELINE`, `snapshot_date=2026-12-04`)
- **Wall Runtime:** `8.105s`
- **Peak Memory (Apple M3 8 GB):** `181.94 MB`
- **Total API Requests:** `26` (`http_status_distribution`: `24` HTTP `200`, `2` HTTP `404` on `deps.dev :dependencies` for `fastapi@0.165.1` & `pydantic@2.14.4`, both cleanly recovered via `:requirements` `DECLARED_ONLY` fallback)
- **Records Collected:** `npm: 2`, `pypi: 2`, `deps_dev: 8`, `osv: 12` (`0` rejected)
- **Storage Volume & Compression:** Raw `.json.gz` (`24` files) = `2.5 MB`; Bronze ZSTD Parquet (`8` datasets) = `308 KB`
- **Checksum Validation (`osr-ingest validate`):** `mismatches: []` (all 8 SHA-256 checksums verified)

*(Full 48-package mocked end-to-end orchestration and Dry-Run `194`-request plan verified in `tests/integration/test_ingest_pipeline.py` and `osr-ingest dry-run`; live GitHub Actions `ingest.yml` `workflow_dispatch` is ready for manual trigger.)*

## 2. Test & Quality Verification

- `uv run ruff format --check src tests scripts` — passed (`54` files formatted)
- `uv run ruff check src tests scripts` — passed
- `uv run mypy src` — passed (`41` source files, `0` errors)
- `uv run pytest -v` — `28 passed` in `1.06s`
- `uv run pip-audit` — passed
- `python3 scripts/check_secrets.py` — `0` matches
