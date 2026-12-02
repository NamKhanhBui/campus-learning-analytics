"""AC02 E2E Acceptance Test: Batch Replay Idempotency & Reconciliation Equation."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from pipeline.generator.golden_dataset import materialize_golden_dataset
from pipeline.ingestion.ingest import ingest_batch


def test_ac02_idempotent_replay_and_intra_chunk_dedup(tmp_path: Path) -> None:
    ref_dir = tmp_path / "reference"
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean" / "events"
    q_dir = tmp_path / "quarantine"
    dedup_db = tmp_path / "clean" / "dedup_index.duckdb"

    golden = materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)

    # First run: 43 clean
    s1 = ingest_batch(
        batch_dir=golden["batches"]["ac01"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=50_000,
    )
    assert s1["valid_clean"] == 43
    assert s1["duplicate_ignored"] == 0

    # Replay identical batch: 0 clean, 43 duplicates
    s2 = ingest_batch(
        batch_dir=golden["batches"]["ac02_replay"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=50_000,
    )
    assert s2["total_received"] == 43
    assert s2["valid_clean"] == 0
    assert s2["duplicate_ignored"] == 43
    assert s2["conflict_quarantined"] == 0
    assert s2["invalid_quarantined"] == 0
    assert s2["reconciliation_equation"] == "43 == 0 + 43 + 0 + 0"

    # Intra-chunk duplicate batch (same event repeated twice inside 1 chunk)
    intra_dir = raw_dir / "batch_intra_dup"
    intra_dir.mkdir(parents=True, exist_ok=True)
    first_line = (golden["batches"]["ac01"] / "events.jsonl").read_text(encoding="utf-8").splitlines()[0]
    ev_obj = json.loads(first_line)
    ev_obj["eventId"] = "evt-intra-999"
    dup_line = json.dumps(ev_obj)
    (intra_dir / "events.jsonl").write_text(dup_line + "\n" + dup_line + "\n", encoding="utf-8")

    s3 = ingest_batch(
        batch_dir=intra_dir,
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=50_000,
    )
    assert s3["total_received"] == 2
    assert s3["valid_clean"] == 1
    assert s3["duplicate_ignored"] == 1

    # Verify total Silver row count is strictly 44 (43 + 1)
    con = duckdb.connect(":memory:")
    con.execute("SET max_memory = '8GB';")
    silver_count = con.execute(
        f"SELECT COUNT(*) FROM read_parquet('{clean_dir}/**/*.parquet', hive_partitioning=true);"
    ).fetchone()[0]
    con.close()
    assert silver_count == 44
