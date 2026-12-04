"""Hardware-bounded DuckDB connection factory for 8 GB Apple M3 and CI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb

from radar.config.settings import RadarSettings, get_settings

DEFAULT_PARQUET_COMPRESSION = "ZSTD"


def create_bounded_connection(
    database: str | Path = ":memory:",
    *,
    read_only: bool = False,
    settings: RadarSettings | None = None,
) -> duckdb.DuckDBPyConnection:
    """Create a DuckDB connection enforcing documented 1 GB RAM and thread caps."""
    cfg = settings or get_settings()
    conn = duckdb.connect(database=str(database), read_only=read_only)

    # Ensure spill directory exists if writable
    if cfg.duckdb_temp_directory:
        cfg.duckdb_temp_directory.mkdir(parents=True, exist_ok=True)
        temp_dir_sql = str(cfg.duckdb_temp_directory).replace("'", "''")
        conn.execute(f"SET temp_directory = '{temp_dir_sql}'")

    conn.execute(f"SET memory_limit = '{cfg.duckdb_memory_limit}'")
    conn.execute(f"SET threads = {cfg.duckdb_threads}")
    preserve_str = "true" if cfg.duckdb_preserve_insertion_order else "false"
    conn.execute(f"SET preserve_insertion_order = {preserve_str}")
    return conn


def get_duckdb_runtime_settings(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Read back active DuckDB memory and thread settings for verification."""
    rows = conn.execute(
        """
        SELECT name, value
        FROM duckdb_settings()
        WHERE name IN ('memory_limit', 'threads', 'preserve_insertion_order', 'temp_directory')
        """
    ).fetchall()
    return {str(name): value for name, value in rows}
