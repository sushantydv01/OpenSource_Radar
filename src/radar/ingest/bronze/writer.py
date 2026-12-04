"""Bronze ZSTD Parquet writer with DuckDB readability & row-count verification."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from radar.ingest.bronze.schemas import BRONZE_SCHEMAS
from radar.warehouse.duckdb_config import create_bounded_connection


@dataclass(frozen=True)
class BronzeWriteArtifact:
    """Metadata for one written Bronze Parquet partition."""

    dataset: str
    file_path: Path
    row_count: int
    file_bytes: int


def write_bronze_tables(
    *,
    bronze_root: Path,
    snapshot_date: str,
    tables: dict[str, list[dict[str, Any]]],
) -> list[BronzeWriteArtifact]:
    """Write all eight Bronze datasets as ZSTD Parquet and verify with DuckDB."""
    artifacts: list[BronzeWriteArtifact] = []
    conn = create_bounded_connection()
    try:
        for dataset, schema in BRONZE_SCHEMAS.items():
            rows = tables.get(dataset, [])
            part_dir = bronze_root / dataset / f"snapshot_date={snapshot_date}"
            part_dir.mkdir(parents=True, exist_ok=True)
            out_file = part_dir / "part-000.parquet"
            tmp_file = part_dir / "part-000.parquet.tmp"

            arrow_table = pa.Table.from_pylist(rows, schema=schema)
            pq.write_table(
                arrow_table,
                tmp_file,
                compression="ZSTD",
                compression_level=3,
                use_dictionary=True,
            )
            tmp_file.replace(out_file)

            # DuckDB readability & row-count check (1 GB memory limit enforced)
            res = conn.execute(
                "SELECT COUNT(*) FROM read_parquet(?)",
                [out_file.as_posix()],
            ).fetchone()
            duck_count = int(res[0]) if res else -1
            if duck_count != len(rows):
                raise RuntimeError(
                    f"Bronze DuckDB row-count mismatch for {dataset}: "
                    f"expected={len(rows)}, duckdb={duck_count}"
                )

            artifacts.append(
                BronzeWriteArtifact(
                    dataset=dataset,
                    file_path=out_file,
                    row_count=len(rows),
                    file_bytes=out_file.stat().st_size,
                )
            )
    finally:
        conn.close()

    return artifacts
