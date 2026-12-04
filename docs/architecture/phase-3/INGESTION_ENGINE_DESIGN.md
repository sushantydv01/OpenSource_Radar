# OpenSource Radar — Ingestion Engine Design (Phase 3.2)

## 1. Architecture Overview

The Phase 3.2 ingestion engine lives under [`src/radar/ingest/`](../../../src/radar/ingest/__init__.py) and separates:
1. **Configuration & Universe Planning** ([`config.py`](../../../src/radar/ingest/config.py), [`registry.py`](../../../src/radar/ingest/registry.py), [`universe_validator.py`](../../../src/radar/ingest/universe_validator.py))
2. **Bounded HTTP Transport** ([`http_client.py`](../../../src/radar/ingest/http_client.py), [`retry.py`](../../../src/radar/ingest/retry.py), [`rate_limiter.py`](../../../src/radar/ingest/rate_limiter.py), [`cache.py`](../../../src/radar/ingest/cache.py), [`provenance.py`](../../../src/radar/ingest/provenance.py))
3. **Source Connectors** ([`sources/`](../../../src/radar/ingest/sources/__init__.py): `github.py`, `npm.py`, `pypi.py`, `deps_dev.py`, `osv.py`)
4. **Immutable Raw Storage** ([`raw/`](../../../src/radar/ingest/raw/__init__.py))
5. **Bronze Parquet Normalization** ([`bronze/`](../../../src/radar/ingest/bronze/__init__.py))
6. **Manifests, Quality Gates & Atomic Promotion** ([`manifest.py`](../../../src/radar/ingest/manifest.py), [`validation.py`](../../../src/radar/ingest/validation.py), [`runner.py`](../../../src/radar/ingest/runner.py), [`cli.py`](../../../src/radar/ingest/cli.py))

## 2. Execution Modes

- `dry_run` *(default)*: Validates the 48-package universe, builds the `CollectionPlan`, estimates API requests (`194` for 48 packages), and performs **zero** network requests or disk writes.
- `limited`: Collects a configurable subset (`--limited-count` or `--packages`) into staged Raw/Bronze partitions for smoke/development validation.
- `full`: Collects all `48` approved packages (`24` npm, `24` PyPI) across all selected sources and enforces full-universe quality gates before atomic promotion.

## 3. Atomic Staging & Failure Recovery

Runs write to `data/staging/{run_id}/raw/` and `data/staging/{run_id}/bronze/` first. Only after `run_bronze_quality_gates()` passes all `CRITICAL` checks does `runner.py` promote files into `data/raw/` and `data/bronze/` and atomically swap `data/manifests/latest_valid.json`. Failed runs remain in `data/staging/{run_id}/` with `status: FAILED` in `data/manifests/runs/{run_id}.json`, leaving the previous `latest_valid.json` untouched. To recover, inspect the failed manifest (`uv run osr-ingest inspect --run-id <RUN_ID>`), fix the upstream/network condition, and re-run `osr-ingest run`.
