# Developer Getting Started Guide

This guide covers setting up and verifying **OpenSource Radar** locally on macOS (Apple Silicon, 8 GB RAM baseline) or Linux without requiring any paid services or personal API keys.

## Prerequisites

- **Python `3.12`** + **`uv`** (`0.11+`)
- **Node.js `20.x`** + **`npm`**
- **Git `2.40+`**

## 1. Clone & Environment Setup

```bash
git clone https://github.com/sushantydv01/OpenSource_Radar.git
cd OpenSource_Radar
cp .env.example .env
```

> `.env` is gitignored and contains **zero secrets or tokens**. Never add personal API keys or GitHub PATs.

## 2. Python Foundation (`3.12` via `uv`)

```bash
uv sync --python 3.12
uv run ruff check src tests scripts
uv run mypy src
uv run pytest
```

### Hardware Guardrails (8 GB Apple M3)
- DuckDB connections created via `radar.warehouse.create_bounded_connection` automatically enforce `memory_limit='1GB'`, `threads=4`, and `preserve_insertion_order=false` (overriding DuckDB's `6.3 GiB` default).
- Avoid running heavy Python/DuckDB jobs concurrently with `next build`.

## 3. Frontend Foundation (`apps/web`)

```bash
cd apps/web
npm ci
npm run lint
npm run typecheck
npm test
NODE_OPTIONS="--max-old-space-size=1024" NEXT_PUBLIC_API_MODE=static npm run build
```

The static export builds into `apps/web/out/` with all 7 structural routes (`/`, `/repositories`, `/ecosystems`, `/dependencies`, `/benchmarks`, `/selection-lab`, `/research`).

## 4. Full Local Verification

From the repository root:

```bash
make check
make build-web
```
