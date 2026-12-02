"""Approved Historical Backfill Engine for >7-day Late-Arriving Silver Events."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from pipeline.aggregation.build_gold import (
    DEFAULT_CLEAN_DIR,
    DEFAULT_GOLD_DIR,
    DEFAULT_REF_DIR,
    refresh_gold_for_dates,
)
from pipeline.duckdb_config import open_duckdb, write_parquet_atomic
from pipeline.ingestion.partition_lock import acquire_partition_locks

DEFAULT_MANIFEST_DIR = Path(__file__).resolve().parents[2] / "data" / "clean" / "_manifests"


def list_pending_backfill(
    *,
    clean_dir: Path = DEFAULT_CLEAN_DIR,
    max_memory: str = "8GB",
) -> dict[str, Any]:
    """List Silver partitions and event counts still waiting for approved backfill (`requires_backfill=TRUE`)."""
    parquet_files = list(clean_dir.glob("**/part-*.parquet")) if clean_dir.exists() else []
    if not parquet_files:
        return {"total_pending_events": 0, "dates": []}

    silver_glob = (clean_dir / "**" / "part-*.parquet").as_posix().replace("'", "''")
    con = open_duckdb(":memory:", temp_fallback=clean_dir.parent, max_memory=max_memory)
    try:
        rows = con.execute(
            f"""
            SELECT strftime(CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE), '%Y-%m-%d') AS event_date,
                   COUNT(*)::BIGINT AS pending_count,
                   MIN(lag_days)::INTEGER AS min_lag_days,
                   MAX(lag_days)::INTEGER AS max_lag_days
            FROM read_parquet('{silver_glob}', hive_partitioning=true)
            WHERE requires_backfill = TRUE
            GROUP BY 1
            ORDER BY 1;
            """
        ).fetchall()
    finally:
        con.close()

    dates = [
        {
            "event_date": r[0],
            "pending_events": int(r[1]),
            "min_lag_days": int(r[2]),
            "max_lag_days": int(r[3]),
        }
        for r in rows
    ]
    return {
        "total_pending_events": sum(d["pending_events"] for d in dates),
        "dates": dates,
    }


def _promote_partition_files(part_dir: Path) -> int:
    """Flip `requires_backfill=True` -> `False` inside all Parquet files of one locked partition."""
    promoted = 0
    for pq_file in sorted(part_dir.glob("part-*.parquet")):
        tbl = pq.read_table(pq_file)
        if "requires_backfill" not in tbl.column_names:
            continue
        rb_col = tbl["requires_backfill"]
        pending_cnt = int(pc.sum(pc.cast(rb_col, pa.int64())).as_py() or 0)
        if pending_cnt == 0:
            continue

        idx = tbl.schema.get_field_index("requires_backfill")
        false_arr = pa.array([False] * tbl.num_rows, type=pa.bool_())
        new_tbl = tbl.set_column(idx, "requires_backfill", false_arr)
        sort_keys = [
            (col, "ascending")
            for col in ("course_id", "event_date", "student_id")
            if col in new_tbl.column_names
        ]
        if sort_keys:
            new_tbl = new_tbl.sort_by(sort_keys)
        write_parquet_atomic(new_tbl, pq_file)
        promoted += pending_cnt
    return promoted


def run_approved_backfill(
    *,
    target_dates: list[str] | None = None,
    approved: bool = False,
    approved_by: str = "",
    ref_dir: Path = DEFAULT_REF_DIR,
    clean_dir: Path = DEFAULT_CLEAN_DIR,
    gold_dir: Path = DEFAULT_GOLD_DIR,
    lock_dir: Path | None = None,
    manifest_dir: Path | None = None,
    report_date_local: str | None = None,
    max_memory: str = "8GB",
) -> dict[str, Any]:
    """Promote >7-day pending Silver events to active after explicit governance approval and rebuild Gold."""
    if not approved or not approved_by.strip():
        raise PermissionError(
            "Backfill >7 ngay bat buoc phai co approved=True va danh tinh nguoi phe duyet (approved_by)."
        )

    eff_lock_dir = lock_dir or (clean_dir.parent / "locks")
    eff_manifest_dir = manifest_dir or (clean_dir.parent / "_manifests")
    eff_manifest_dir.mkdir(parents=True, exist_ok=True)

    pending_info = list_pending_backfill(clean_dir=clean_dir, max_memory=max_memory)
    available_dates = [d["event_date"] for d in pending_info["dates"]]
    selected_dates = (
        sorted({d for d in target_dates if d in available_dates})
        if target_dates is not None
        else available_dates
    )

    if not selected_dates:
        return {
            "status": "NOOP",
            "approved_by": approved_by.strip(),
            "target_dates": [],
            "promoted_events": 0,
        }

    promoted_total = 0
    promoted_dates: list[str] = []
    with acquire_partition_locks(eff_lock_dir, selected_dates):
        for date_str in selected_dates:
            part_dir = clean_dir / f"event_date={date_str}"
            if part_dir.exists():
                cnt = _promote_partition_files(part_dir)
                if cnt > 0:
                    promoted_total += cnt
                    promoted_dates.append(date_str)

    if promoted_dates:
        refresh_gold_for_dates(
            affected_dates=promoted_dates,
            ref_dir=ref_dir,
            clean_dir=clean_dir,
            gold_dir=gold_dir,
            lock_dir=eff_lock_dir,
            report_date_local=report_date_local,
            max_memory=max_memory,
        )

    audit_entry = {
        "backfill_id": f"bf-{uuid.uuid4().hex[:12]}",
        "status": "COMPLETED",
        "approved": True,
        "approved_by": approved_by.strip(),
        "approved_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_dates": promoted_dates,
        "promoted_events": promoted_total,
    }
    audit_path = eff_manifest_dir / "backfill_audit.jsonl"
    with audit_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")

    return audit_entry


def main() -> None:
    parser = argparse.ArgumentParser(description="Approved Backfill CLI for >7d late Silver events.")
    parser.add_argument("--ref-dir", type=Path, default=DEFAULT_REF_DIR)
    parser.add_argument("--clean-dir", type=Path, default=DEFAULT_CLEAN_DIR)
    parser.add_argument("--gold-dir", type=Path, default=DEFAULT_GOLD_DIR)
    parser.add_argument("--lock-dir", type=Path, default=None)
    parser.add_argument("--manifest-dir", type=Path, default=None)
    parser.add_argument("--report-date", type=str, default=None)
    parser.add_argument("--list-pending", action="store_true")
    parser.add_argument("--dates", nargs="*", default=None, help="Target event_date YYYY-MM-DD list")
    parser.add_argument("--approved", action="store_true")
    parser.add_argument("--approved-by", type=str, default="")
    args = parser.parse_args()

    if args.list_pending:
        print(json.dumps(list_pending_backfill(clean_dir=args.clean_dir), indent=2, ensure_ascii=False))
        return

    res = run_approved_backfill(
        target_dates=args.dates,
        approved=args.approved,
        approved_by=args.approved_by,
        ref_dir=args.ref_dir,
        clean_dir=args.clean_dir,
        gold_dir=args.gold_dir,
        lock_dir=args.lock_dir,
        manifest_dir=args.manifest_dir,
        report_date_local=args.report_date,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
