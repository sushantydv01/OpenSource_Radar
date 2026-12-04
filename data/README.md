# Data Directory Layout

This directory is reserved for local Medallion data zones during later implementation milestones (`Phase 3.2+`). **No raw datasets, Parquet files, or DuckDB databases are committed to Git.**

- `raw/` — Immutable gzipped HTTP payloads (`.json.gz`) + `.meta.json` sidecars (gitignored)
- `bronze/` — Typed HTTP envelope Parquet partitions (gitignored)
- `silver/` — Normalized, deduplicated entity/event/graph Parquet partitions (gitignored)
- `gold/` — Analytical Gold marts + `radar.duckdb` views (gitignored)
- `manifests/` — Lightweight atomic `latest_valid.json` promotion pointers (Phase 3.6)
