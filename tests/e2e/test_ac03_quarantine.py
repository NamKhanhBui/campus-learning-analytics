"""AC03 E2E Acceptance Test: Event Conflict, (attemptId, questionId) Consistency, & All 7 Quarantine Error Codes."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from pipeline.generator.golden_dataset import materialize_golden_dataset
from pipeline.ingestion.ingest import ingest_batch


def test_ac03_conflict_and_all_seven_quarantine_codes(tmp_path: Path) -> None:
    ref_dir = tmp_path / "reference"
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean" / "events"
    q_dir = tmp_path / "quarantine"
    dedup_db = tmp_path / "clean" / "dedup_index.duckdb"

    golden = materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)

    # Seed Silver with AC01 (includes evt-001 with device="desktop")
    ingest_batch(
        batch_dir=golden["batches"]["ac01"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=50_000,
    )

    # Ingest AC03 batch (9 rows: 1 valid new, 1 duplicate, 1 conflict, 6 invalid covering remaining codes)
    s3 = ingest_batch(
        batch_dir=golden["batches"]["ac03"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=50_000,
    )
    assert s3["total_received"] == 9
    assert s3["valid_clean"] == 1
    assert s3["duplicate_ignored"] == 1
    assert s3["conflict_quarantined"] == 1
    assert s3["invalid_quarantined"] == 6
    assert s3["reconciliation_equation"] == "9 == 1 + 1 + 1 + 6"

    q_lines = [
        json.loads(line)
        for line in (q_dir / "batch_golden_ac03.jsonl").read_text(encoding="utf-8").strip().splitlines()
    ]
    assert len(q_lines) == 7
    assert {r["error_code"] for r in q_lines} == {
        "ERR_EVENT_CONFLICT",
        "ERR_JSON_INVALID",
        "ERR_MISSING_REQUIRED_FIELD",
        "ERR_SCHEMA_VERSION_UNSUPPORTED",
        "ERR_INVALID_TIMESTAMP",
        "ERR_FOREIGN_KEY_NOT_FOUND",
        "ERR_NUMERICAL_OUT_OF_BOUNDS",
    }
    for rec in q_lines:
        assert rec["batch_id"] == "golden_ac03"
        assert isinstance(rec["row_number"], int) and rec["row_number"] >= 1
        assert "raw_payload" in rec

    # Confirm Silver kept the FIRST evt-001 (device="desktop"), not "mobile"
    con = duckdb.connect(":memory:")
    con.execute("SET max_memory = '8GB';")
    payload_str = con.execute(
        f"SELECT payload_json FROM read_parquet('{clean_dir}/**/*.parquet', hive_partitioning=true) WHERE event_id = 'evt-001';"
    ).fetchone()[0]
    con.close()
    assert json.loads(payload_str)["device"] == "desktop"


def test_ac03_attempt_question_conflict_isolation(tmp_path: Path) -> None:
    """Verify (attemptId, questionId) consistency: different eventId with conflicting isCorrect is quarantined."""
    ref_dir = tmp_path / "reference"
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean" / "events"
    q_dir = tmp_path / "quarantine"
    dedup_db = tmp_path / "clean" / "dedup_index.duckdb"

    materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)

    qa_batch = raw_dir / "batch_qa_conflict"
    qa_batch.mkdir(parents=True, exist_ok=True)
    ev1 = {
        "eventId": "evt-qa-first",
        "schemaVersion": "1.0.0",
        "enrollmentId": "enr-01",
        "studentId": "hs-01",
        "courseId": "TOAN12",
        "versionId": "TOAN12-2026-V1",
        "lessonId": "toan12-l3",
        "eventType": "question_answered",
        "eventTime": "2026-10-16T04:00:00Z",
        "receivedAt": "2026-10-16T04:00:05Z",
        "payload": {"attemptId": "att-x-01", "questionId": "q-toan-01", "selectedAnswer": "B", "isCorrect": False},
    }
    ev2 = {
        "eventId": "evt-qa-second",
        "schemaVersion": "1.0.0",
        "enrollmentId": "enr-01",
        "studentId": "hs-01",
        "courseId": "TOAN12",
        "versionId": "TOAN12-2026-V1",
        "lessonId": "toan12-l3",
        "eventType": "question_answered",
        "eventTime": "2026-10-16T04:01:00Z",
        "receivedAt": "2026-10-16T04:01:05Z",
        "payload": {"attemptId": "att-x-01", "questionId": "q-toan-01", "selectedAnswer": "A", "isCorrect": True},
    }
    ev3_oob = {
        "eventId": "evt-assess-oob",
        "schemaVersion": "1.0.0",
        "enrollmentId": "enr-01",
        "studentId": "hs-01",
        "courseId": "TOAN12",
        "versionId": "TOAN12-2026-V1",
        "lessonId": "toan12-l3",
        "eventType": "assessment_submitted",
        "eventTime": "2026-10-16T04:02:00Z",
        "receivedAt": "2026-10-16T04:02:05Z",
        "payload": {"attemptId": "att-x-01", "score": 12.0, "maxScore": 10.0, "timeSpentSeconds": 120},
    }
    (qa_batch / "events.jsonl").write_text(
        "\n".join(json.dumps(x) for x in (ev1, ev2, ev3_oob)) + "\n",
        encoding="utf-8",
    )

    summary = ingest_batch(
        batch_dir=qa_batch,
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=50_000,
    )
    assert summary["total_received"] == 3
    assert summary["valid_clean"] == 1
    assert summary["conflict_quarantined"] == 1
    assert summary["invalid_quarantined"] == 1
    assert summary["reconciliation_equation"] == "3 == 1 + 0 + 1 + 1"

    q_recs = [
        json.loads(line)
        for line in (q_dir / "batch_qa_conflict.jsonl").read_text(encoding="utf-8").strip().splitlines()
    ]
    by_eid = {r["event_id"]: r["error_code"] for r in q_recs}
    assert by_eid == {
        "evt-qa-second": "ERR_EVENT_CONFLICT",
        "evt-assess-oob": "ERR_NUMERICAL_OUT_OF_BOUNDS",
    }
