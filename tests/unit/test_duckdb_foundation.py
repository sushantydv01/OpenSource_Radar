"""Tests for bounded DuckDB configuration and ZSTD Parquet support."""

from __future__ import annotations

from pathlib import Path

from radar.config import RadarSettings
from radar.warehouse import (
    DEFAULT_PARQUET_COMPRESSION,
    create_bounded_connection,
    get_duckdb_runtime_settings,
)


def test_duckdb_enforces_1gb_memory_and_4_threads(tmp_path: Path) -> None:
    settings = RadarSettings(duckdb_temp_directory=tmp_path / "spill")
    conn = create_bounded_connection(":memory:", settings=settings)
    try:
        active = get_duckdb_runtime_settings(conn)
        # DuckDB formats 1GB as 953.6 MiB (1,000,000,000 bytes)
        assert active["memory_limit"] in {"953.6 MiB", "1.0 GiB", "1GB"}
        assert str(active["threads"]) == "4"
        assert str(active["preserve_insertion_order"]).lower() == "false"
    finally:
        conn.close()


def test_parquet_zstd_roundtrip(tmp_path: Path) -> None:
    assert DEFAULT_PARQUET_COMPRESSION == "ZSTD"
    out_file = tmp_path / "sample.parquet"
    settings = RadarSettings(duckdb_temp_directory=tmp_path / "spill")
    conn = create_bounded_connection(":memory:", settings=settings)
    try:
        conn.execute(
            f"""
            COPY (SELECT 1 AS id, 'npm' AS ecosystem, NULL::DOUBLE AS missing_score)
            TO '{out_file.as_posix()}'
            (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
        row = conn.execute(
            "SELECT id, ecosystem, missing_score FROM read_parquet(?)",
            [out_file.as_posix()],
        ).fetchone()
        assert row == (1, "npm", None)
    finally:
        conn.close()
