"""AC05 E2E Acceptance Test: Crash Recovery, .tmp Cleanup, Checksum Validation & Checkpoint Resume."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from pipeline.generator.golden_dataset import materialize_golden_dataset
from pipeline.ingestion.checkpoint import BatchCheckpointStore
from pipeline.ingestion.ingest import ingest_batch

ROOT_DIR = Path(__file__).resolve().parents[2]


def _build_10_event_batch(golden_ac01_dir: Path, target_batch_dir: Path) -> str:
    target_batch_dir.mkdir(parents=True, exist_ok=True)
    lines = (golden_ac01_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()[:10]
    assert len(lines) == 10
    raw_bytes = ("\n".join(lines) + "\n").encode("utf-8")
    (target_batch_dir / "events.jsonl").write_bytes(raw_bytes)
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    (target_batch_dir / "manifest.json").write_text(
        json.dumps(
            {
                "batchId": "ac05_crash_batch",
                "checksum": checksum,
                "hashAlgorithm": "sha256",
                "recordCount": 10,
                "status": "READY",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return checksum


def test_ac05_checkpoint_state_transitions_and_resume_after_crash(tmp_path: Path) -> None:
    ref_dir = tmp_path / "reference"
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean" / "events"
    q_dir = tmp_path / "quarantine"
    dedup_db = tmp_path / "clean" / "dedup_index.duckdb"
    manifest_dir = tmp_path / "clean" / "_manifests"

    golden = materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)
    batch_dir = raw_dir / "batch_ac05_crash_batch"
    expected_sha = _build_10_event_batch(golden["batches"]["ac01"], batch_dir)

    # 1. Verify PENDING -> checkpoint lifecycle
    store = BatchCheckpointStore(manifest_dir)
    ckpt = store.init_or_load(
        batch_id="ac05_crash_batch",
        checksum_sha256=expected_sha,
        chunk_size=4,
    )
    assert ckpt.status == "PENDING"
    assert ckpt.last_completed_chunk == 0
    assert ckpt.checksum_sha256 == expected_sha

    # 2. Simulate abrupt crash inside a separate subprocess during Chunk 2 (chunk_idx == 1)
    # Chunk 1 (4 events) commits; Chunk 2 leaves an orphaned .tmp Parquet before os._exit(1)
    crash_script = f"""
import sys
from pathlib import Path
sys.path.insert(0, {str(ROOT_DIR)!r})
from pipeline.ingestion.ingest import ingest_batch

def abort_during_chunk_2(batch_id: str, chunk_idx: int, clean_dir: Path) -> None:
    if chunk_idx == 1:
        part_dir = clean_dir / "event_date=2026-10-15"
        part_dir.mkdir(parents=True, exist_ok=True)
        (part_dir / f".tmp-part-{{batch_id}}-{{chunk_idx:05d}}.parquet").write_bytes(b"CORRUPT_PARTIAL")
        import os
        os._exit(99)

ingest_batch(
    batch_dir=Path({str(batch_dir)!r}),
    ref_dir=Path({str(ref_dir)!r}),
    clean_dir=Path({str(clean_dir)!r}),
    quarantine_dir=Path({str(q_dir)!r}),
    dedup_db_path=Path({str(dedup_db)!r}),
    manifest_dir=Path({str(manifest_dir)!r}),
    chunk_size=4,
    _on_before_chunk_commit=abort_during_chunk_2,
)
"""
    proc = subprocess.run([sys.executable, "-c", crash_script], check=False)
    assert proc.returncode == 99

    # Verify orphaned .tmp exists and checkpoint saved Chunk 1 (last_completed_chunk == 1)
    leftover_tmps = list(clean_dir.rglob(".tmp-part-ac05_crash_batch-*.parquet"))
    assert len(leftover_tmps) == 1
    mid_ckpt = store.load("ac05_crash_batch")
    assert mid_ckpt is not None
    assert mid_ckpt.status in ("PROCESSING", "FAILED")
    assert mid_ckpt.last_completed_chunk == 1
    assert mid_ckpt.total_received == 4
    assert mid_ckpt.valid_clean == 4

    # 3. Resume pipeline on same batch_id: cleans .tmp, skips Chunk 1, commits Chunks 2 & 3 cleanly
    resumed = ingest_batch(
        batch_dir=batch_dir,
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        manifest_dir=manifest_dir,
        chunk_size=4,
    )
    assert resumed["status"] == "COMPLETED"
    assert resumed["checksum"] == expected_sha
    assert resumed["last_completed_chunk"] == 3
    assert resumed["total_received"] == 10
    assert resumed["valid_clean"] == 10
    assert resumed["duplicate_ignored"] == 0
    assert resumed["conflict_quarantined"] == 0
    assert resumed["invalid_quarantined"] == 0
    assert resumed["reconciliation_equation"] == "10 == 10 + 0 + 0 + 0"

    # Leftover .tmp must be cleaned up automatically
    assert list(clean_dir.rglob(".tmp-*")) == []

    final_ckpt = store.load("ac05_crash_batch")
    assert final_ckpt is not None
    assert final_ckpt.status == "COMPLETED"
    assert final_ckpt.last_completed_chunk == 3

    # Silver Parquet must hold strictly 10 distinct rows (no dropped/duplicated Chunk 1)
    con = duckdb.connect(":memory:")
    con.execute("SET max_memory = '8GB';")
    cnt = con.execute(
        f"SELECT COUNT(*), COUNT(DISTINCT event_id) FROM read_parquet('{clean_dir.as_posix()}/**/*.parquet', hive_partitioning=true);"
    ).fetchone()
    con.close()
    assert cnt == (10, 10)

    # 4. Re-running completed identical batch returns idempotently without re-inserting rows
    replay = ingest_batch(
        batch_dir=batch_dir,
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        manifest_dir=manifest_dir,
        chunk_size=4,
    )
    assert replay["status"] == "COMPLETED"
    assert replay["valid_clean"] == 10

    # 5. Tampering file checksum on same batch_id must fail explicitly
    (batch_dir / "events.jsonl").write_text('{"corrupt": true}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        ingest_batch(
            batch_dir=batch_dir,
            ref_dir=ref_dir,
            clean_dir=clean_dir,
            quarantine_dir=q_dir,
            dedup_db_path=dedup_db,
            manifest_dir=manifest_dir,
            chunk_size=4,
        )
