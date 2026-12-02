"""AC07 E2E Acceptance Test: Cross-platform FileLock Partition Locking & Concurrent Workers."""

from __future__ import annotations

import hashlib
import json
import multiprocessing
from pathlib import Path

import duckdb
import pytest
from filelock import Timeout

from pipeline.generator.golden_dataset import materialize_golden_dataset
from pipeline.ingestion.ingest import ingest_batch
from pipeline.ingestion.partition_lock import acquire_partition_locks


def _write_synthetic_day_batch(
    batch_dir: Path,
    batch_id: str,
    prefix: str,
    count: int,
    event_date_utc: str = "2026-10-15T04:00:00Z",
    received_utc: str = "2026-10-15T04:05:00Z",
) -> Path:
    batch_dir.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for i in range(count):
        ev = {
            "eventId": f"{prefix}-{i:04d}",
            "schemaVersion": "1.0.0",
            "enrollmentId": "enr-01",
            "studentId": "hs-01",
            "courseId": "TOAN12",
            "versionId": "TOAN12-2026-V1",
            "lessonId": "toan12-l1",
            "eventType": "lesson_opened",
            "eventTime": event_date_utc,
            "receivedAt": received_utc,
            "payload": {"device": "desktop", "referrer": "course_outline"},
        }
        lines.append(json.dumps(ev))
    raw_bytes = ("\n".join(lines) + "\n").encode("utf-8")
    (batch_dir / "events.jsonl").write_bytes(raw_bytes)
    (batch_dir / "manifest.json").write_text(
        json.dumps(
            {
                "batchId": batch_id,
                "checksum": hashlib.sha256(raw_bytes).hexdigest(),
                "hashAlgorithm": "sha256",
                "recordCount": count,
                "status": "READY",
            }
        ),
        encoding="utf-8",
    )
    return batch_dir


def _worker_ingest(args: tuple[str, str, str, str, str, str, str]) -> dict:
    batch_dir, ref_dir, clean_dir, q_dir, dedup_db, manifest_dir, lock_dir = args
    return ingest_batch(
        batch_dir=Path(batch_dir),
        ref_dir=Path(ref_dir),
        clean_dir=Path(clean_dir),
        quarantine_dir=Path(q_dir),
        dedup_db_path=Path(dedup_db),
        manifest_dir=Path(manifest_dir),
        lock_dir=Path(lock_dir),
        chunk_size=25,
    )


def _hold_partition_lock_child(lock_dir: str, ready_file: str, release_file: str) -> None:
    import time

    with acquire_partition_locks(Path(lock_dir), ["2026-10-15"], timeout=10.0):
        Path(ready_file).write_text("LOCKED", encoding="utf-8")
        while not Path(release_file).exists():
            time.sleep(0.05)


def test_ac07_filelock_cross_process_contention(tmp_path: Path) -> None:
    """Verify filelock prevents simultaneous entry on event_date=2026-10-15.lock across OS processes."""
    lock_dir = tmp_path / "locks"
    ready_file = tmp_path / "ready.flag"
    release_file = tmp_path / "release.flag"

    ctx = multiprocessing.get_context("spawn")
    proc = ctx.Process(
        target=_hold_partition_lock_child,
        args=(str(lock_dir), str(ready_file), str(release_file)),
    )
    proc.start()
    try:
        import time

        deadline = time.monotonic() + 10.0
        while not ready_file.exists():
            assert time.monotonic() < deadline, "Child process failed to acquire lock"
            time.sleep(0.05)

        assert (lock_dir / "event_date=2026-10-15.lock").exists()

        # Competing acquisition on same partition MUST raise filelock.Timeout
        with pytest.raises(Timeout):
            with acquire_partition_locks(lock_dir, ["2026-10-15"], timeout=0.2):
                pass

        # Signal child to release; lock acquisition succeeds immediately after
        release_file.write_text("GO", encoding="utf-8")
        proc.join(timeout=10.0)
        assert proc.exitcode == 0

        with acquire_partition_locks(lock_dir, ["2026-10-15"], timeout=2.0):
            pass
    finally:
        release_file.write_text("GO", encoding="utf-8")
        if proc.is_alive():
            proc.terminate()
        proc.join(timeout=5.0)


def test_ac07_parallel_two_jobs_same_partition_zero_data_loss(tmp_path: Path) -> None:
    """Job-A (100) and Job-B (100) concurrently target event_date=2026-10-15 -> strictly 200 Silver rows."""
    ref_dir = tmp_path / "reference"
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean" / "events"
    q_dir = tmp_path / "quarantine"
    dedup_db = tmp_path / "clean" / "dedup_index.duckdb"
    manifest_dir = tmp_path / "clean" / "_manifests"
    lock_dir = tmp_path / "clean" / "locks"

    materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)
    batch_a = _write_synthetic_day_batch(raw_dir / "batch_job_a", "job_a", "evt-a", 100)
    batch_b = _write_synthetic_day_batch(raw_dir / "batch_job_b", "job_b", "evt-b", 100)

    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(processes=2) as pool:
        results = pool.map(
            _worker_ingest,
            [
                (str(batch_a), str(ref_dir), str(clean_dir), str(q_dir), str(dedup_db), str(manifest_dir), str(lock_dir)),
                (str(batch_b), str(ref_dir), str(clean_dir), str(q_dir), str(dedup_db), str(manifest_dir), str(lock_dir)),
            ],
        )

    assert len(results) == 2
    for res in results:
        assert res["status"] == "COMPLETED"
        assert res["reconciliation_equation"] == "100 == 100 + 0 + 0 + 0"

    con = duckdb.connect(":memory:")
    con.execute("SET max_memory = '8GB';")
    total, distinct_ids = con.execute(
        f"SELECT COUNT(*), COUNT(DISTINCT event_id) FROM read_parquet('{(clean_dir / 'event_date=2026-10-15').as_posix()}/*.parquet');"
    ).fetchone()
    con.close()
    assert total == 200
    assert distinct_ids == 200
