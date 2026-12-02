"""Golden Dataset materializer & independent hand-computed expected answers (AC01-AC04)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_GOLDEN_JSON = ROOT_DIR / "tests" / "e2e" / "golden_dataset.json"

# Hand-computed expected answers per docs/GOLDEN_TEST_SPEC.md (2 decimal places)
GOLDEN_EXPECTED_ANSWERS: dict[str, Any] = {
    "ac01_reconciliation": {
        "total_received": 43,
        "valid_clean": 43,
        "duplicate_ignored": 0,
        "conflict_quarantined": 0,
        "invalid_quarantined": 0,
    },
    "dau_by_date": {
        "2026-10-10": 1,
        "2026-10-15": 2,
        "2026-10-16": 1,
        "2026-10-18": 2,
    },
    "dau_distinct_window": 4,
    "dau_naive_sum": 6,
    "lesson_completed": {
        "toan12-l1": 2,
        "toan12-l2": 1,
        "toan12-l3": 1,
        "tin12-l1": 2,
        "tin12-l2": 2,
    },
    "course_completion_rate_pct": {
        "TOAN12": 20.00,
        "TIN12": 100.00,
        "LY12": None,
    },
    "question_stats": {
        "q-toan-01": {"total_attempts": 3, "distinct_students": 2, "wrong_answers": 2, "error_rate_pct": 66.67},
        "q-toan-02": {"total_attempts": 2, "distinct_students": 1, "wrong_answers": 0, "error_rate_pct": 0.00},
        "q-toan-03": {"total_attempts": 0, "distinct_students": 0, "wrong_answers": 0, "error_rate_pct": None},
        "q-tin-01": {"total_attempts": 3, "distinct_students": 2, "wrong_answers": 1, "error_rate_pct": 33.33},
    },
    "video_engagement": {
        ("toan12-l1", "hs-01"): {"watch_time_seconds": 390.00, "content_coverage_pct": 90.00},
        ("toan12-l1", "hs-02"): {"watch_time_seconds": 90.00, "content_coverage_pct": 30.00},
        ("toan12-l1", "hs-03"): {"watch_time_seconds": 150.00, "content_coverage_pct": 50.00},
        ("tin12-l1", "hs-01"): {"watch_time_seconds": 300.00, "content_coverage_pct": 100.00},
        ("tin12-l1", "hs-06"): {"watch_time_seconds": 150.00, "content_coverage_pct": 75.00},
    },
    "drop_off_by_enrollment": {"enr-02": "toan12-l2"},
    "at_risk_enrollments": ["enr-02", "enr-05"],
}


def materialize_golden_dataset(
    ref_dir: Path,
    raw_dir: Path,
    golden_json_path: Path = DEFAULT_GOLDEN_JSON,
) -> dict[str, Any]:
    """Write Golden 6 dim_*.parquet files and AC01/AC03/AC04 Bronze batch files."""
    data = json.loads(golden_json_path.read_text(encoding="utf-8"))
    dims = data["dimensions"]
    ref_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    # 1. Write 6 Parquet reference files
    dim_specs: list[tuple[str, pa.Schema, list[dict[str, Any]]]] = [
        (
            "dim_students",
            pa.schema([
                ("student_id", pa.string()),
                ("class_code", pa.string()),
                ("major", pa.string()),
                ("cohort", pa.string()),
                ("created_at", pa.string()),
            ]),
            [{**s, "created_at": "2026-09-01T00:00:00Z"} for s in dims["students"]],
        ),
        (
            "dim_courses",
            pa.schema([
                ("course_id", pa.string()),
                ("course_name", pa.string()),
                ("department", pa.string()),
                ("instructor_id", pa.string()),
                ("is_published", pa.bool_()),
                ("created_at", pa.string()),
            ]),
            [
                {
                    "course_id": c["course_id"],
                    "course_name": c["course_name"],
                    "department": "Tổ Chuyên môn THPT",
                    "instructor_id": c["instructor_id"],
                    "is_published": True,
                    "created_at": "2026-09-01T00:00:00Z",
                }
                for c in dims["courses"]
            ],
        ),
        (
            "dim_course_versions",
            pa.schema([
                ("course_id", pa.string()),
                ("version_id", pa.string()),
                ("version_label", pa.string()),
                ("effective_from", pa.string()),
                ("is_active", pa.bool_()),
            ]),
            [
                {
                    "course_id": v["course_id"],
                    "version_id": v["version_id"],
                    "version_label": "Kết nối tri thức",
                    "effective_from": "2026-09-05",
                    "is_active": v["is_active"],
                }
                for v in dims["course_versions"]
            ],
        ),
        (
            "dim_lessons",
            pa.schema([
                ("lesson_id", pa.string()),
                ("course_id", pa.string()),
                ("version_id", pa.string()),
                ("order_index", pa.int32()),
                ("content_type", pa.string()),
                ("is_mandatory", pa.bool_()),
                ("video_id", pa.string()),
                ("duration_seconds", pa.int32()),
            ]),
            dims["lessons"],
        ),
        (
            "dim_enrollments",
            pa.schema([
                ("enrollment_id", pa.string()),
                ("student_id", pa.string()),
                ("course_id", pa.string()),
                ("version_id", pa.string()),
                ("enrolled_at", pa.string()),
                ("status", pa.string()),
            ]),
            [{**e, "status": "active"} for e in dims["enrollments"]],
        ),
        (
            "dim_questions",
            pa.schema([
                ("question_id", pa.string()),
                ("quiz_id", pa.string()),
                ("lesson_id", pa.string()),
                ("course_id", pa.string()),
                ("version_id", pa.string()),
                ("question_type", pa.string()),
                ("order_index", pa.int32()),
            ]),
            [
                {
                    "question_id": q["question_id"],
                    "quiz_id": f"quiz-{q['course_id'].lower()}",
                    "lesson_id": q["lesson_id"],
                    "course_id": q["course_id"],
                    "version_id": f"{q['course_id']}-2026-V1",
                    "question_type": "single_choice",
                    "order_index": idx + 1,
                }
                for idx, q in enumerate(dims["questions"])
            ],
        ),
    ]

    for name, schema, records in dim_specs:
        cols = {f.name: [r.get(f.name) for r in records] for f in schema}
        pq.write_table(pa.table(cols, schema=schema), ref_dir / f"{name}.parquet", compression="zstd")

    # 2. Write AC01, AC02 replay, AC03 quarantine batch JSONL + manifests
    batches: dict[str, Path] = {}
    batches["ac01"] = _write_batch_lines(
        raw_dir / "batch_golden_ac01",
        "golden_ac01",
        [json.dumps(e, ensure_ascii=False) for e in data["ac01_events"]],
    )
    batches["ac02_replay"] = _write_batch_lines(
        raw_dir / "batch_golden_ac02_replay",
        "golden_ac02_replay",
        [json.dumps(e, ensure_ascii=False) for e in data["ac01_events"]],
    )
    batches["ac03"] = _write_batch_lines(
        raw_dir / "batch_golden_ac03",
        "golden_ac03",
        list(data["ac03_batch_lines"]),
    )
    if data.get("ac04_late_events"):
        batches["ac04_late"] = _write_batch_lines(
            raw_dir / "batch_golden_ac04_late",
            "golden_ac04_late",
            [json.dumps(e, ensure_ascii=False) for e in data["ac04_late_events"]],
        )

    return {
        "report_date_local": data["report_date_local"],
        "batches": batches,
        "expected": GOLDEN_EXPECTED_ANSWERS,
    }


def _write_batch_lines(batch_dir: Path, batch_id: str, lines: list[str]) -> Path:
    batch_dir.mkdir(parents=True, exist_ok=True)
    raw_bytes = ("\n".join(lines) + "\n").encode("utf-8")
    (batch_dir / "events.jsonl").write_bytes(raw_bytes)
    manifest = {
        "batchId": batch_id,
        "checksum": hashlib.sha256(raw_bytes).hexdigest(),
        "hashAlgorithm": "sha256",
        "recordCount": len(lines),
        "status": "READY",
    }
    (batch_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return batch_dir
