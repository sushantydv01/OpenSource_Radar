# DuckDB & Local Hardware Feasibility Report

**Stream:** R5 — Senior Data Architect & Deployment Strategist  
**Date (UTC):** 2026-12-04  
**Host Baseline:** Apple M3 (`arm64`), 8 GB unified memory (`8,589,934,592` bytes), 8 CPU cores (4 performance + 4 efficiency), macOS 27.0 (Build 26A428), `DuckDB CLI v2.0.0`, `Python 3.14.3`, `uv 0.11.8`, `Node v20.20.2`.

---

## 1. Evidence Classification Legend

- `Verified through live API testing`
- `Verified through official documentation`
- `Inferred from evidence`
- `Recommended design decision`
- `Not verified`

---

## 2. Live DuckDB CLI Inspection & Benchmark

Executed read-only via `/opt/homebrew/bin/duckdb -dark-mode`:

1. **Observed Default Configuration (`DuckDB v2.0.0`):** (`Verified through live API testing` — local CLI execution)
   - `memory_limit` / `max_memory`: **`6.3 GiB`** (DuckDB defaults to ~80% of system RAM, which is **too aggressive** when macOS + IDE + Next.js + FastAPI share 8 GB unified memory).
   - `threads` / `worker_threads`: **`8`**.
   - `temp_directory`: **`.tmp`** (enables automatic out-of-core spill-to-disk when set to a writable path).
   - `max_temp_directory_size`: **`90% of available disk space`**.
   - `preserve_insertion_order`: **`true`** (retaining order buffers intermediate hash/sort results in RAM).
2. **Bounded Synthetic Query & ZSTD Parquet Roundtrip:** (`Verified through live API testing` — local CLI execution)
   - With `SET memory_limit='1GB'; SET threads=4; SET preserve_insertion_order=false;`:
     - `100,000`-row synthetic aggregation (`GROUP BY ecosystem`) completed cleanly (`configured_memory_limit = 953.6 MiB`, `configured_threads = 4`).
     - `10,000`-row `COPY ... TO ... (FORMAT PARQUET, COMPRESSION ZSTD)` produced a **`20 KB`** file on disk and passed `read_parquet` aggregation (`sum_score = 247500.0`).

---

## 3. Python 3.14.3 vs. Pinning Python 3.12 / 3.13 (`uv`)

Live PyPI JSON API inspection (`pypi_wheel_check_sample.json`, collected `2026-12-04T10:40:48Z`) and `uv pip compile --python-version 3.14 --python-platform aarch64-apple-darwin` tested on this host revealed a critical distinction:

| Package | Latest Version | `requires_python` | Python 3.14 macOS `arm64` Wheel Status | Classification |
| :--- | :--- | :--- | :--- | :--- |
| **`duckdb`** | `2.0.1` | `>=3.11.0` | **No `cp314` wheel**, BUT ships **`duckdb-2.0.1-cp312-abi3-macosx_11_0_arm64.whl`** (PEP 384 Limited API `abi3` wheel valid for CPython 3.12, 3.13, and 3.14). | `Verified through live API testing` |
| **`pyarrow`** | `26.0.1` | `>=3.11` | Explicit **`pyarrow-26.0.1-cp314-cp314-macosx_12_0_arm64.whl`** (and `cp314t`) published. | `Verified through live API testing` |
| **`pydantic-core`** | `2.50.5` | `>=3.10` | Explicit **`pydantic_core-2.50.5-cp314-cp314-macosx_11_0_arm64.whl`** published. | `Verified through live API testing` |
| **`fastapi`** | `0.165.1` | `>=3.11` | Pure Python (`fastapi-0.165.1-py3-none-any.whl`). | `Verified through live API testing` |
| **`openpyxl`** | `3.1.5` | `>=3.8` | Pure Python (`openpyxl-3.1.5-py2.py3-none-any.whl`). | `Verified through live API testing` |
| **`uvicorn`** | `0.55.0` | `>=3.11` | Pure Python (`uvicorn-0.55.0-py3-none-any.whl`). | `Verified through live API testing` |

- **Dependency Resolution Check:** `uv pip compile --python-version 3.14 --python-platform aarch64-apple-darwin` resolved all 18 transitive packages in `283ms` without fallback to source builds. (`Verified through live API testing`)
- **Recommendation — Pin Python `3.12` or `3.13` via `uv` (`.python-version`):** Although Python `3.14.3` resolves the core 6 libraries today thanks to `duckdb`'s `cp312-abi3` wheel and `pyarrow`/`pydantic-core` `cp314` wheels, pinning **Python 3.12 or 3.13** via `uv` is still strongly recommended because:
  1. Secondary C/Rust extensions added later (e.g., `orjson`, `numpy`, `scipy`, `uvloop`, or `httptools`) frequently lag on `cp314` wheels or trigger local C++ compilation on 8 GB Macs. (`Inferred from evidence`)
  2. Experimental free-threaded `3.14t` builds have extension caveats in DuckDB (`Verified through official documentation`). (`Recommended design decision`)
  3. GitHub Actions Linux `x86_64` runners and Render/Railway Python buildpacks standardize faster on `3.12`/`3.13`. (`Recommended design decision`)

---

## 4. 8 GB Unified Memory Budget Allocation

On an **8 GB Apple M3**, CPU and GPU share the same `8,589,934,592` bytes (`8.0 GiB`). Exceeding ~7 GB active working set triggers macOS swap thrashing and OOM kills.

| Component | Recommended Cap | Concrete Configuration | Classification |
| :--- | :--- | :--- | :--- |
| **macOS OS + WindowServer + GPU buffers** | `~2.5 – 3.0 GB` | OS baseline (uncontrollable). | `Inferred from evidence` |
| **IDE + Browser (dev preview)** | `~1.5 – 2.0 GB` | Avoid running multiple heavy browsers/Docker Desktop concurrently. | `Recommended design decision` |
| **Next.js (dev or `next build`)** | `<= 1.0 GB` | `NODE_OPTIONS="--max-old-space-size=1024"` | `Recommended design decision` |
| **FastAPI + Uvicorn API** | `<= 250 MB` | Single worker (`uvicorn app:app --workers 1`); read-only DuckDB connections per query or pooled read-only handle. | `Recommended design decision` |
| **DuckDB Analytics / ETL Engine** | **`<= 1.0 GB`** | `PRAGMA memory_limit='1GB'; PRAGMA threads=4; PRAGMA preserve_insertion_order=false; PRAGMA temp_directory='/tmp/osr_duckdb_spill';` (lower to `'256MB'` when deployed on 512 MB cloud tiers). | `Verified through live API testing` / `Recommended design decision` |
| **OS Headroom / Burst Buffer** | `~1.0 – 1.5 GB` | Prevents memory pressure compression stalls. | `Recommended design decision` |

---

## 5. Memory-Safe Ingestion & Graph Traversal Rules

1. **Streaming JSON Ingestion (No Full-Corpus RAM Buffering):**
   - Upstream npm packuments can exceed `247 KB` to several MB per package (`Verified through live API testing` on `lodash`). Never load hundreds of packuments into a Python dict list simultaneously.
   - Stream/process one package or batch of 50–100 packages at a time, extract only needed fields into a bounded Arrow/DuckDB buffer, flush to a Bronze/Silver Parquet chunk, and release references (`gc.collect()` between batches if needed). (`Recommended design decision`)
2. **Bounded Dependency Graph Traversal:**
   - Unbounded transitive graph expansion in npm can explode combinatorially across thousands of versions.
   - Enforce hard bounds: **max traversal depth `<= 2`** (or `<= 3` for single-package inspection), **max unique nodes `<= 2,500` per root package**, strict **`visited` cycle detection**, and rely on `deps.dev :dependencies` pre-resolved graphs rather than running live SAT semver solvers locally. (`Recommended design decision`)

---

## 6. Explicit Technology Rejections

The following distributed/container orchestration stacks are **explicitly rejected** for OpenSource Radar on both the 8 GB M3 MacBook and free-tier public hosting:
1. **Apache Spark / PySpark:** Rejected. JVM driver + executor overhead alone consumes `1.5–4+ GB` RAM, requires Java runtime management, and adds massive serialization latency for datasets that fit comfortably in `< 100 MB` of ZSTD Parquet queried in milliseconds by DuckDB. (`Recommended design decision`)
2. **Apache Kafka / Redpanda Brokers:** Rejected. Continuous broker + coordinator JVMs/containers consume dedicated memory and persistent disk state, incompatible with ephemeral free-tier hosting and unnecessary for scheduled batch API polling. (`Recommended design decision`)
3. **Kubernetes (k3s / kind / minikube / EKS):** Rejected. Local Kubernetes control planes + container runtime (`Docker Desktop`) consume `2–4 GB` RAM idle on an 8 GB MacBook, and managed clusters violate zero-cost public deployment constraints. (`Recommended design decision`)
