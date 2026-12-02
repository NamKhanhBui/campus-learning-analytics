"""Streaming Bronze-to-Silver ingestion runner (chunked 50k-100k rows, ZSTD Parquet atomic writes)."""

from __future__ import annotations

import argparse
import json
import logging
import os
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import orjson
import pyarrow as pa
import pyarrow.parquet as pq

from pipeline.duckdb_config import PARQUET_ROW_GROUP_SIZE
from pipeline.ingestion.checkpoint import (
    BatchCheckpointStore,
    cleanup_uncommitted_chunk_artifacts,
    compute_file_sha256,
)
from pipeline.ingestion.deduplicate import GlobalDeduplicator
from pipeline.ingestion.partition_lock import acquire_partition_locks, acquire_resource_lock
from pipeline.ingestion.validate import (
    QuarantineRecord,
    ReferenceStore,
    ValidatedEvent,
    validate_chunk,
)

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_REF_DIR = ROOT_DIR / "data" / "reference"
DEFAULT_CLEAN_DIR = ROOT_DIR / "data" / "clean" / "events"
DEFAULT_QUARANTINE_DIR = ROOT_DIR / "data" / "quarantine"
DEFAULT_DEDUP_DB = ROOT_DIR / "data" / "clean" / "dedup_index.duckdb"
DEFAULT_MANIFEST_DIR = ROOT_DIR / "data" / "clean" / "_manifests"

logger = logging.getLogger("pipeline.ingest")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

SILVER_SCHEMA = pa.schema([
    ("event_id", pa.string()),
    ("schema_version", pa.string()),
    ("enrollment_id", pa.string()),
    ("student_id", pa.string()),
    ("course_id", pa.string()),
    ("version_id", pa.string()),
    ("lesson_id", pa.string()),
    ("event_type", pa.string()),
    ("event_time", pa.timestamp("us", tz="UTC")),
    ("received_at", pa.timestamp("us", tz="UTC")),
    ("event_date", pa.date32()),
    ("lag_days", pa.int32()),
    ("requires_backfill", pa.bool_()),
    ("payload_json", pa.string()),
    ("payload_sha256", pa.string()),
    ("batch_id", pa.string()),
])


def _write_silver_chunk_atomic(
    events: list[ValidatedEvent],
    clean_dir: Path,
    batch_id: str,
    chunk_idx: int,
) -> dict[str, int]:
    """Partition clean events by event_date (Asia/Ho_Chi_Minh) and write ZSTD Parquet atomically."""
    if not events:
        return {}

    by_date: dict[str, list[ValidatedEvent]] = defaultdict(list)
    for ev in events:
        by_date[ev.event_date.isoformat()].append(ev)

    written_by_date: dict[str, int] = {}
    for date_str, rows in by_date.items():
        # Cluster Parquet row groups by (course_id, event_date, student_id) for statistics pruning
        rows.sort(key=lambda r: (r.course_id, r.event_date, r.student_id, r.event_time_utc, r.event_id))
        part_dir = clean_dir / f"event_date={date_str}"
        part_dir.mkdir(parents=True, exist_ok=True)
        target_file = part_dir / f"part-{batch_id}-{chunk_idx:05d}.parquet"
        tmp_file = part_dir / f".tmp-part-{batch_id}-{chunk_idx:05d}.parquet"

        table = pa.table(
            {
                "event_id": pa.array([r.event_id for r in rows], type=pa.string()),
                "schema_version": pa.array([r.schema_version for r in rows], type=pa.string()),
                "enrollment_id": pa.array([r.enrollment_id for r in rows], type=pa.string()),
                "student_id": pa.array([r.student_id for r in rows], type=pa.string()),
                "course_id": pa.array([r.course_id for r in rows], type=pa.string()),
                "version_id": pa.array([r.version_id for r in rows], type=pa.string()),
                "lesson_id": pa.array([r.lesson_id for r in rows], type=pa.string()),
                "event_type": pa.array([r.event_type for r in rows], type=pa.string()),
                "event_time": pa.array([r.event_time_utc for r in rows], type=pa.timestamp("us", tz="UTC")),
                "received_at": pa.array([r.received_at_utc for r in rows], type=pa.timestamp("us", tz="UTC")),
                "event_date": pa.array([r.event_date for r in rows], type=pa.date32()),
                "lag_days": pa.array([r.lag_days for r in rows], type=pa.int32()),
                "requires_backfill": pa.array([r.requires_backfill for r in rows], type=pa.bool_()),
                "payload_json": pa.array([r.payload_json for r in rows], type=pa.string()),
                "payload_sha256": pa.array([r.payload_sha256 for r in rows], type=pa.string()),
                "batch_id": pa.array([batch_id] * len(rows), type=pa.string()),
            },
            schema=SILVER_SCHEMA,
        )
        eff_rg = max(1, min(PARQUET_ROW_GROUP_SIZE, len(rows)))
        pq.write_table(
            table,
            tmp_file,
            compression="zstd",
            row_group_size=eff_rg,
            use_dictionary=True,
            write_statistics=True,
        )
        os.replace(tmp_file, target_file)
        written_by_date[date_str] = len(rows)

    return written_by_date


def _append_quarantine_records(
    fh: Any,
    records: list[QuarantineRecord],
) -> None:
    if not records:
        return
    lines = [
        orjson.dumps(
            {
                "batch_id": r.batch_id,
                "row_number": r.row_number,
                "event_id": r.event_id,
                "error_code": r.error_code,
                "error_detail": r.error_detail,
                "raw_payload": r.raw_payload,
            }
        )
        + b"\n"
        for r in records
    ]
    fh.write(b"".join(lines))


def _read_chunk_lines(src_fh: Any, chunk_size: int) -> list[bytes]:
    raw_lines: list[bytes] = []
    while len(raw_lines) < chunk_size:
        line = src_fh.readline()
        if not line:
            break
        if line.strip():
            raw_lines.append(line)
    return raw_lines


def ingest_batch(
    *,
    batch_dir: Path,
    ref_dir: Path = DEFAULT_REF_DIR,
    clean_dir: Path = DEFAULT_CLEAN_DIR,
    quarantine_dir: Path = DEFAULT_QUARANTINE_DIR,
    dedup_db_path: Path = DEFAULT_DEDUP_DB,
    manifest_dir: Path | None = None,
    lock_dir: Path | None = None,
    gold_dir: Path | None = None,
    report_date_local: str | None = None,
    chunk_size: int = 50_000,
    max_memory: str = "8GB",
    _on_before_chunk_commit: Callable[[str, int, Path], None] | None = None,
) -> dict[str, Any]:
    """Stream-ingest a Bronze batch with SHA-256 checkpointing, FileLock partitioning, and Gold sync."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_size > 100_000:
        logger.warning("chunk_size=%d exceeds recommended 50,000-100,000 range", chunk_size)

    events_file = batch_dir / "events.jsonl"
    if not events_file.exists():
        raise FileNotFoundError(f"Missing events.jsonl in {batch_dir}")

    bronze_manifest_path = batch_dir / "manifest.json"
    bronze_manifest = (
        json.loads(bronze_manifest_path.read_text(encoding="utf-8"))
        if bronze_manifest_path.exists()
        else {}
    )
    batch_id = bronze_manifest.get("batchId") or batch_dir.name.removeprefix("batch_")
    actual_sha256 = compute_file_sha256(events_file)
    declared_checksum = bronze_manifest.get("checksum")
    if declared_checksum and declared_checksum != actual_sha256:
        raise ValueError(
            f"Bronze manifest checksum mismatch for batch '{batch_id}': "
            f"declared={declared_checksum}, actual={actual_sha256}"
        )
    checksum = declared_checksum or actual_sha256

    eff_manifest_dir = manifest_dir or (clean_dir.parent / "_manifests")
    eff_manifest_dir.mkdir(parents=True, exist_ok=True)
    eff_lock_dir = lock_dir or (clean_dir.parent / "locks")
    eff_lock_dir.mkdir(parents=True, exist_ok=True)
    quarantine_dir.mkdir(parents=True, exist_ok=True)

    ckpt_store = BatchCheckpointStore(eff_manifest_dir)
    ckpt = ckpt_store.init_or_load(
        batch_id=batch_id,
        checksum_sha256=checksum,
        chunk_size=chunk_size,
    )

    manifest_out = eff_manifest_dir / f"batch_{batch_id}.json"
    if ckpt.status == "COMPLETED":
        cleanup_uncommitted_chunk_artifacts(
            batch_id=batch_id,
            clean_dir=clean_dir,
            quarantine_dir=quarantine_dir,
            ckpt=ckpt,
        )
        if manifest_out.exists():
            return json.loads(manifest_out.read_text(encoding="utf-8"))
        return {
            "batch_id": batch_id,
            "status": "COMPLETED",
            "checksum": ckpt.checksum_sha256,
            "last_completed_chunk": ckpt.last_completed_chunk,
            "total_received": ckpt.total_received,
            "valid_clean": ckpt.valid_clean,
            "duplicate_ignored": ckpt.duplicate_ignored,
            "conflict_quarantined": ckpt.conflict_quarantined,
            "invalid_quarantined": ckpt.invalid_quarantined,
            "partitions_touched": sorted(ckpt.partitions_touched),
            "active_partitions_touched": sorted(ckpt.active_partitions_touched),
            "backfill_events_count": ckpt.backfill_events_count,
            "reconciliation_equation": (
                f"{ckpt.total_received} == {ckpt.valid_clean} + "
                f"{ckpt.duplicate_ignored} + {ckpt.conflict_quarantined} + "
                f"{ckpt.invalid_quarantined}"
            ),
        }

    cleanup_uncommitted_chunk_artifacts(
        batch_id=batch_id,
        clean_dir=clean_dir,
        quarantine_dir=quarantine_dir,
        ckpt=ckpt,
    )

    refs = ReferenceStore.from_parquet_dir(ref_dir)
    q_tmp_path = quarantine_dir / f".tmp-batch_{batch_id}.jsonl"
    q_final_path = quarantine_dir / f"batch_{batch_id}.jsonl"

    counts = {
        "total_received": ckpt.total_received,
        "valid_clean": ckpt.valid_clean,
        "duplicate_ignored": ckpt.duplicate_ignored,
        "conflict_quarantined": ckpt.conflict_quarantined,
        "invalid_quarantined": ckpt.invalid_quarantined,
    }
    partitions_touched: set[str] = set(ckpt.partitions_touched)
    active_partitions_touched: set[str] = set(ckpt.active_partitions_touched)
    backfill_events_count = ckpt.backfill_events_count
    ts_cache: dict[str, datetime] = {}

    ckpt.status = "PROCESSING"
    ckpt_store.save(ckpt)

    with acquire_resource_lock(eff_lock_dir, "dedup_index"):
        dedup = GlobalDeduplicator(dedup_db_path, max_memory=max_memory)
        dedup.upsert_batch_manifest(
            batch_id=batch_id,
            status="PROCESSING",
            checksum=checksum,
            **counts,
        )

        try:
            q_mode = "ab" if ckpt.last_completed_chunk > 0 and q_tmp_path.exists() else "wb"
            with events_file.open("rb") as src_fh, q_tmp_path.open(q_mode) as q_fh:
                chunk_idx = 0
                row_cursor = 1

                # Fast-skip chunks already committed in previous run before crash
                while chunk_idx < ckpt.last_completed_chunk:
                    skipped = _read_chunk_lines(src_fh, chunk_size)
                    if not skipped:
                        break
                    row_cursor += len(skipped)
                    chunk_idx += 1

                while True:
                    raw_lines = _read_chunk_lines(src_fh, chunk_size)
                    if not raw_lines:
                        break

                    if _on_before_chunk_commit is not None:
                        _on_before_chunk_commit(batch_id, chunk_idx, clean_dir)

                    valid_list, invalid_list = validate_chunk(
                        raw_lines=raw_lines,
                        start_row_number=row_cursor,
                        batch_id=batch_id,
                        refs=refs,
                        ts_cache=ts_cache,
                    )
                    dedup_res = dedup.stage_chunk(valid_list, batch_id=batch_id)

                    chunk_dates = sorted({ev.event_date.isoformat() for ev in dedup_res.clean_events})
                    with acquire_partition_locks(eff_lock_dir, chunk_dates):
                        written = _write_silver_chunk_atomic(
                            dedup_res.clean_events,
                            clean_dir=clean_dir,
                            batch_id=batch_id,
                            chunk_idx=chunk_idx,
                        )
                        dedup.commit_staged_chunk(dedup_res)

                    _append_quarantine_records(q_fh, invalid_list)
                    _append_quarantine_records(q_fh, dedup_res.conflict_records)
                    q_fh.flush()

                    row_cursor += len(raw_lines)
                    counts["total_received"] += len(raw_lines)
                    counts["invalid_quarantined"] += len(invalid_list)
                    counts["valid_clean"] += len(dedup_res.clean_events)
                    counts["duplicate_ignored"] += dedup_res.duplicate_count
                    counts["conflict_quarantined"] += len(dedup_res.conflict_records)

                    partitions_touched.update(written.keys())
                    for ev in dedup_res.clean_events:
                        if ev.requires_backfill:
                            backfill_events_count += 1
                        else:
                            active_partitions_touched.add(ev.event_date.isoformat())

                    chunk_idx += 1
                    ckpt.last_completed_chunk = chunk_idx
                    ckpt.total_received = counts["total_received"]
                    ckpt.valid_clean = counts["valid_clean"]
                    ckpt.duplicate_ignored = counts["duplicate_ignored"]
                    ckpt.conflict_quarantined = counts["conflict_quarantined"]
                    ckpt.invalid_quarantined = counts["invalid_quarantined"]
                    ckpt.quarantine_offset = q_tmp_path.stat().st_size if q_tmp_path.exists() else 0
                    ckpt.partitions_touched = sorted(partitions_touched)
                    ckpt.active_partitions_touched = sorted(active_partitions_touched)
                    ckpt.backfill_events_count = backfill_events_count
                    ckpt_store.save(ckpt)
                    dedup.upsert_batch_manifest(
                        batch_id=batch_id,
                        status="PROCESSING",
                        checksum=checksum,
                        **counts,
                    )

            if counts["invalid_quarantined"] + counts["conflict_quarantined"] > 0:
                os.replace(q_tmp_path, q_final_path)
            else:
                q_tmp_path.unlink(missing_ok=True)
                if q_final_path.exists():
                    q_final_path.unlink()

            reconciled = (
                counts["valid_clean"]
                + counts["duplicate_ignored"]
                + counts["conflict_quarantined"]
                + counts["invalid_quarantined"]
            )
            assert counts["total_received"] == reconciled, (
                f"Reconciliation mismatch for batch {batch_id}: "
                f"{counts['total_received']} != {reconciled} ({counts})"
            )

            ckpt.status = "COMPLETED"
            ckpt_store.save(ckpt)
            dedup.upsert_batch_manifest(
                batch_id=batch_id,
                status="COMPLETED",
                checksum=checksum,
                **counts,
            )
        except Exception:
            ckpt.status = "FAILED"
            ckpt_store.save(ckpt)
            dedup.upsert_batch_manifest(
                batch_id=batch_id,
                status="FAILED",
                checksum=checksum,
                **counts,
            )
            dedup.close()
            raise

        dedup.close()

    # Incremental Gold refresh ONLY for active events inside the 7-day late window (requires_backfill=False)
    if gold_dir is not None:
        if active_partitions_touched:
            from pipeline.aggregation.build_gold import refresh_gold_for_dates

            refresh_gold_for_dates(
                affected_dates=sorted(active_partitions_touched),
                ref_dir=ref_dir,
                clean_dir=clean_dir,
                gold_dir=gold_dir,
                lock_dir=eff_lock_dir,
                report_date_local=report_date_local,
                max_memory=max_memory,
            )
        elif backfill_events_count > 0:
            from pipeline.aggregation.build_gold import refresh_pending_backfill_metadata

            refresh_pending_backfill_metadata(
                clean_dir=clean_dir,
                gold_dir=gold_dir,
                lock_dir=eff_lock_dir,
                max_memory=max_memory,
            )

    summary = {
        "batch_id": batch_id,
        "status": "COMPLETED",
        "checksum": checksum,
        "last_completed_chunk": ckpt.last_completed_chunk,
        "reconciliation_equation": (
            f"{counts['total_received']} == {counts['valid_clean']} + "
            f"{counts['duplicate_ignored']} + {counts['conflict_quarantined']} + "
            f"{counts['invalid_quarantined']}"
        ),
        "partitions_touched": sorted(partitions_touched),
        "active_partitions_touched": sorted(active_partitions_touched),
        "backfill_events_count": backfill_events_count,
        "completed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **counts,
    }
    manifest_tmp = eff_manifest_dir / f".tmp-batch_{batch_id}.json"
    manifest_tmp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    os.replace(manifest_tmp, manifest_out)

    logger.info(
        "Batch %s COMPLETED | Reconciliation: %s",
        batch_id,
        summary["reconciliation_equation"],
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest Bronze batch into Silver ZSTD Parquet.")
    parser.add_argument("--batch-dir", type=Path, required=True)
    parser.add_argument("--ref-dir", type=Path, default=DEFAULT_REF_DIR)
    parser.add_argument("--clean-dir", type=Path, default=DEFAULT_CLEAN_DIR)
    parser.add_argument("--quarantine-dir", type=Path, default=DEFAULT_QUARANTINE_DIR)
    parser.add_argument("--dedup-db", type=Path, default=DEFAULT_DEDUP_DB)
    parser.add_argument("--lock-dir", type=Path, default=None)
    parser.add_argument("--gold-dir", type=Path, default=None)
    parser.add_argument("--report-date", type=str, default=None)
    parser.add_argument("--chunk-size", type=int, default=50_000)
    args = parser.parse_args()

    res = ingest_batch(
        batch_dir=args.batch_dir,
        ref_dir=args.ref_dir,
        clean_dir=args.clean_dir,
        quarantine_dir=args.quarantine_dir,
        dedup_db_path=args.dedup_db,
        lock_dir=args.lock_dir,
        gold_dir=args.gold_dir,
        report_date_local=args.report_date,
        chunk_size=args.chunk_size,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
