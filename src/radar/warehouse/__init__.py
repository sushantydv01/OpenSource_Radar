"""Bounded DuckDB and Parquet foundation (no production tables created in Phase 3.0)."""

from radar.warehouse.duckdb_config import (
    DEFAULT_PARQUET_COMPRESSION,
    create_bounded_connection,
    get_duckdb_runtime_settings,
)

__all__ = [
    "DEFAULT_PARQUET_COMPRESSION",
    "create_bounded_connection",
    "get_duckdb_runtime_settings",
]
