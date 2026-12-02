"""DuckDB query helper enforcing max_memory='8GB' and absolute DUCKDB_TEMP_DIR."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import duckdb

from app.core.config import settings


def get_data_paths() -> dict[str, Path]:
    base = Path(settings.data_dir)
    return {
        "reference": base / "reference",
        "raw": base / "raw",
        "clean": base / "clean" / "events",
        "manifests": base / "clean" / "_manifests",
        "aggregated": base / "aggregated",
        "quarantine": base / "quarantine",
    }


@contextmanager
def duckdb_connection() -> Iterator[duckdb.DuckDBPyConnection]:
    env_tmp = os.getenv("DUCKDB_TEMP_DIR")
    temp_dir = Path(env_tmp or settings.duckdb_temp_dir).resolve()
    temp_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")
    try:
        con.execute(f"SET max_memory = '{settings.duckdb_max_memory}';")
        con.execute("SET TimeZone = 'UTC';")
        temp_sql = temp_dir.as_posix().replace("'", "''")
        con.execute(f"SET temp_directory = '{temp_sql}';")
        yield con
    finally:
        con.close()


def pq_sql(path: Path) -> str:
    return path.resolve().as_posix().replace("'", "''")


def read_watermark_metadata() -> dict[str, Any]:
    gold_dir = get_data_paths()["aggregated"]
    meta_file = gold_dir / "gold_metadata.json"
    if meta_file.exists():
        data = json.loads(meta_file.read_text(encoding="utf-8"))
        data.setdefault("pending_backfill_events", 0)
        data.setdefault("pending_backfill_dates", [])
        return data
    return {
        "report_date_local": None,
        "timezone": "Asia/Ho_Chi_Minh",
        "watermark_safe_date": None,
        "reconciliation_window": {"start_date": None, "end_date": None, "window_days": 7},
        "pending_backfill_events": 0,
        "pending_backfill_dates": [],
        "built_at_utc": None,
    }
