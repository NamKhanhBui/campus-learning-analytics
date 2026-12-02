"""Centralized DuckDB memory/spillover configuration and tuned ZSTD Parquet writer."""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

PARQUET_ROW_GROUP_SIZE = 100_000


def resolve_duckdb_temp_dir(fallback_parent: Path) -> Path:
    """Resolve and ensure an absolute temp_directory path for DuckDB out-of-core spillover."""
    env_dir = os.getenv("DUCKDB_TEMP_DIR")
    target = Path(env_dir) if env_dir else (fallback_parent / "_tmp_duckdb")
    abs_path = target.resolve()
    abs_path.mkdir(parents=True, exist_ok=True)
    return abs_path


def open_duckdb(
    db_path: str | Path = ":memory:",
    *,
    temp_fallback: Path,
    max_memory: str = "8GB",
    set_utc: bool = True,
) -> duckdb.DuckDBPyConnection:
    """Open DuckDB enforcing SET max_memory = '8GB' and absolute DUCKDB_TEMP_DIR spillover."""
    target = str(db_path)
    if target != ":memory:":
        Path(target).parent.mkdir(parents=True, exist_ok=True)

    temp_dir = resolve_duckdb_temp_dir(temp_fallback)
    con = duckdb.connect(target)
    con.execute(f"SET max_memory = '{max_memory}';")
    if set_utc:
        con.execute("SET TimeZone = 'UTC';")
    temp_sql = temp_dir.as_posix().replace("'", "''")
    con.execute(f"SET temp_directory = '{temp_sql}';")
    return con


def write_parquet_atomic(
    table: pa.Table,
    target_path: Path,
    *,
    row_group_size: int = PARQUET_ROW_GROUP_SIZE,
) -> None:
    """Atomically write ZSTD-compressed Parquet with tuned row groups and zone-map statistics."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".parquet.tmp")
    eff_rg = max(1, min(row_group_size, table.num_rows)) if table.num_rows > 0 else row_group_size
    pq.write_table(
        table,
        tmp_path,
        compression="zstd",
        row_group_size=eff_rg,
        use_dictionary=True,
        write_statistics=True,
    )
    os.replace(tmp_path, target_path)
