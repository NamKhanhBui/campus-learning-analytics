"""Seed-controlled streaming event generator (1M -> 10M -> 100M events) from data/reference/dim_*.parquet."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import orjson
import pyarrow as pa
import pyarrow.parquet as pq

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_REF_DIR = ROOT_DIR / "data" / "reference"
DEFAULT_RAW_DIR = ROOT_DIR / "data" / "raw"

ERROR_TYPES = (
    "ERR_JSON_INVALID",
    "ERR_MISSING_REQUIRED_FIELD",
    "ERR_SCHEMA_VERSION_UNSUPPORTED",
    "ERR_INVALID_TIMESTAMP",
    "ERR_FOREIGN_KEY_NOT_FOUND",
    "ERR_NUMERICAL_OUT_OF_BOUNDS",
)


@dataclass(slots=True)
class ReferenceCatalog:
    enrollments: list[tuple[str, str, str, str]]  # (enrollment_id, student_id, course_id, version_id)
    lessons_by_ver: dict[tuple[str, str], list[tuple[str, str, str | None, int | None]]]  # (lesson_id, content_type, video_id, duration)
    questions_by_ver: dict[tuple[str, str], list[tuple[str, str]]]  # (question_id, lesson_id)


def ensure_thpt_reference_dimensions(ref_dir: Path = DEFAULT_REF_DIR) -> Path:
    """Create 6 GDPT 2018 dim_*.parquet files if not already exported from PostgreSQL."""
    expected_files = [
        "dim_students.parquet",
        "dim_courses.parquet",
        "dim_course_versions.parquet",
        "dim_lessons.parquet",
        "dim_enrollments.parquet",
        "dim_questions.parquet",
    ]
    if all((ref_dir / f).exists() for f in expected_files):
        return ref_dir

    ref_dir.mkdir(parents=True, exist_ok=True)
    classes = [
        "10A1", "10A2", "10A3", "10A4", "10D1", "10D2", "10D3", "10D4",
        "11A1", "11A2", "11A3", "11A4", "11D1", "11D2", "11D3", "11D4",
        "12A1", "12A2", "12A3", "12A4", "12D1", "12D2", "12D3", "12D4",
    ]
    students = []
    seq_per_cls: dict[str, int] = {c: 0 for c in classes}
    for i in range(1000):
        cls = classes[i % len(classes)]
        seq_per_cls[cls] += 1
        cohort = "K2026" if cls.startswith("10") else ("K2025" if cls.startswith("11") else "K2024")
        major = "Tự nhiên (Lý-Hóa-Sinh-Tin)" if ("A1" in cls or "A2" in cls) else ("Tự nhiên - Công nghệ" if "A" in cls else "Xã hội (Sử-Địa-GDKT&PL)")
        students.append({
            "student_id": f"HS26-{cls}-{seq_per_cls[cls]:03d}",
            "class_code": cls,
            "major": major,
            "cohort": cohort,
            "created_at": "2026-09-01T00:00:00Z",
        })

    courses_list = [
        ("TOAN10", "Toán 10", "Tổ Toán - Tin"),
        ("TOAN11", "Toán 11", "Tổ Toán - Tin"),
        ("TOAN12", "Toán 12", "Tổ Toán - Tin"),
        ("VAN10", "Ngữ văn 10", "Tổ Ngữ văn"),
        ("VAN11", "Ngữ văn 11", "Tổ Ngữ văn"),
        ("VAN12", "Ngữ văn 12", "Tổ Ngữ văn"),
        ("ANH10", "Tiếng Anh 10", "Tổ Ngoại ngữ"),
        ("ANH11", "Tiếng Anh 11", "Tổ Ngoại ngữ"),
        ("ANH12", "Tiếng Anh 12", "Tổ Ngoại ngữ"),
        ("SU10", "Lịch sử 10", "Tổ Khoa học Xã hội"),
        ("SU11", "Lịch sử 11", "Tổ Khoa học Xã hội"),
        ("SU12", "Lịch sử 12", "Tổ Khoa học Xã hội"),
        ("LY11", "Vật lý 11", "Tổ Khoa học Tự nhiên"),
        ("LY12", "Vật lý 12", "Tổ Khoa học Tự nhiên"),
        ("HOA11", "Hóa học 11", "Tổ Khoa học Tự nhiên"),
        ("HOA12", "Hóa học 12", "Tổ Khoa học Tự nhiên"),
        ("SINH12", "Sinh học 12", "Tổ Khoa học Tự nhiên"),
        ("TIN11", "Tin học 11", "Tổ Toán - Tin"),
        ("TIN12", "Tin học 12", "Tổ Toán - Tin"),
        ("GDKTPL11", "GD Kinh tế & Pháp luật 11", "Tổ Khoa học Xã hội"),
    ]
    courses = [
        {
            "course_id": cid,
            "course_name": cname,
            "department": dept,
            "instructor_id": f"gv-{cid.lower()}",
            "is_published": True,
            "created_at": "2026-09-01T00:00:00Z",
        }
        for cid, cname, dept in courses_list
    ]
    versions = [
        {
            "course_id": cid,
            "version_id": f"{cid}-2026-KNTT",
            "version_label": "Kết nối tri thức",
            "effective_from": "2026-09-05",
            "is_active": True,
        }
        for cid, _, _ in courses_list
    ]
    lessons = []
    questions = []
    for cid, _, _ in courses_list:
        vid_id = f"{cid}-2026-KNTT"
        lessons.extend([
            {"lesson_id": f"LES-{cid}-01", "course_id": cid, "version_id": vid_id, "order_index": 1, "content_type": "video", "is_mandatory": True, "video_id": f"VID-{cid}-01", "duration_seconds": 600},
            {"lesson_id": f"LES-{cid}-02", "course_id": cid, "version_id": vid_id, "order_index": 2, "content_type": "reading", "is_mandatory": True, "video_id": None, "duration_seconds": None},
            {"lesson_id": f"LES-{cid}-03", "course_id": cid, "version_id": vid_id, "order_index": 3, "content_type": "quiz", "is_mandatory": True, "video_id": None, "duration_seconds": None},
            {"lesson_id": f"LES-{cid}-04", "course_id": cid, "version_id": vid_id, "order_index": 4, "content_type": "quiz", "is_mandatory": True, "video_id": None, "duration_seconds": None},
            {"lesson_id": f"LES-{cid}-05", "course_id": cid, "version_id": vid_id, "order_index": 5, "content_type": "reading", "is_mandatory": False, "video_id": None, "duration_seconds": None},
        ])
        for q_ord in (1, 2):
            questions.append({"question_id": f"Q-{cid}-03-{q_ord}", "quiz_id": f"QZ-{cid}-03", "lesson_id": f"LES-{cid}-03", "course_id": cid, "version_id": vid_id, "question_type": "single_choice", "order_index": q_ord})
            questions.append({"question_id": f"Q-{cid}-04-{q_ord}", "quiz_id": f"QZ-{cid}-04", "lesson_id": f"LES-{cid}-04", "course_id": cid, "version_id": vid_id, "question_type": "single_choice", "order_index": q_ord})

    enrollments = []
    enr_seq = 0
    for s in students:
        grade = s["class_code"][:2]
        matching_courses = [cid for cid, _, _ in courses_list if cid.endswith(grade)]
        for cid in matching_courses:
            enr_seq += 1
            enrollments.append({
                "enrollment_id": f"ENR-2026-{enr_seq:05d}",
                "student_id": s["student_id"],
                "course_id": cid,
                "version_id": f"{cid}-2026-KNTT",
                "enrolled_at": "2026-09-06T01:00:00Z",
                "status": "active",
            })

    _write_dim_parquet(ref_dir / "dim_students.parquet", students, pa.schema([
        ("student_id", pa.string()), ("class_code", pa.string()), ("major", pa.string()), ("cohort", pa.string()), ("created_at", pa.string())
    ]))
    _write_dim_parquet(ref_dir / "dim_courses.parquet", courses, pa.schema([
        ("course_id", pa.string()), ("course_name", pa.string()), ("department", pa.string()), ("instructor_id", pa.string()), ("is_published", pa.bool_()), ("created_at", pa.string())
    ]))
    _write_dim_parquet(ref_dir / "dim_course_versions.parquet", versions, pa.schema([
        ("course_id", pa.string()), ("version_id", pa.string()), ("version_label", pa.string()), ("effective_from", pa.string()), ("is_active", pa.bool_())
    ]))
    _write_dim_parquet(ref_dir / "dim_lessons.parquet", lessons, pa.schema([
        ("lesson_id", pa.string()), ("course_id", pa.string()), ("version_id", pa.string()), ("order_index", pa.int32()), ("content_type", pa.string()), ("is_mandatory", pa.bool_()), ("video_id", pa.string()), ("duration_seconds", pa.int32())
    ]))
    _write_dim_parquet(ref_dir / "dim_enrollments.parquet", enrollments, pa.schema([
        ("enrollment_id", pa.string()), ("student_id", pa.string()), ("course_id", pa.string()), ("version_id", pa.string()), ("enrolled_at", pa.string()), ("status", pa.string())
    ]))
    _write_dim_parquet(ref_dir / "dim_questions.parquet", questions, pa.schema([
        ("question_id", pa.string()), ("quiz_id", pa.string()), ("lesson_id", pa.string()), ("course_id", pa.string()), ("version_id", pa.string()), ("question_type", pa.string()), ("order_index", pa.int32())
    ]))
    return ref_dir


def _write_dim_parquet(path: Path, rows: list[dict[str, Any]], schema: pa.Schema) -> None:
    cols = {f.name: [r.get(f.name) for r in rows] for f in schema}
    pq.write_table(pa.table(cols, schema=schema), path, compression="zstd")


def load_reference_catalog(ref_dir: Path) -> ReferenceCatalog:
    enr_tbl = pq.read_table(ref_dir / "dim_enrollments.parquet", columns=["enrollment_id", "student_id", "course_id", "version_id"])
    enrollments = list(zip(
        enr_tbl["enrollment_id"].to_pylist(),
        enr_tbl["student_id"].to_pylist(),
        enr_tbl["course_id"].to_pylist(),
        enr_tbl["version_id"].to_pylist(),
    ))

    les_tbl = pq.read_table(ref_dir / "dim_lessons.parquet", columns=["lesson_id", "course_id", "version_id", "content_type", "video_id", "duration_seconds"])
    lessons_by_ver: dict[tuple[str, str], list[tuple[str, str, str | None, int | None]]] = {}
    for lid, cid, vid_ver, ctype, video_id, dur in zip(
        les_tbl["lesson_id"].to_pylist(),
        les_tbl["course_id"].to_pylist(),
        les_tbl["version_id"].to_pylist(),
        les_tbl["content_type"].to_pylist(),
        les_tbl["video_id"].to_pylist(),
        les_tbl["duration_seconds"].to_pylist(),
    ):
        lessons_by_ver.setdefault((cid, vid_ver), []).append((lid, ctype, video_id, dur))

    q_tbl = pq.read_table(ref_dir / "dim_questions.parquet", columns=["question_id", "lesson_id", "course_id", "version_id"])
    questions_by_ver: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for qid, lid, cid, vid_ver in zip(
        q_tbl["question_id"].to_pylist(),
        q_tbl["lesson_id"].to_pylist(),
        q_tbl["course_id"].to_pylist(),
        q_tbl["version_id"].to_pylist(),
    ):
        questions_by_ver.setdefault((cid, vid_ver), []).append((qid, lid))

    return ReferenceCatalog(
        enrollments=enrollments,
        lessons_by_ver=lessons_by_ver,
        questions_by_ver=questions_by_ver,
    )


def generate_events_stream(
    *,
    total_events: int,
    seed: int = 20261116,
    ref_dir: Path = DEFAULT_REF_DIR,
    raw_dir: Path = DEFAULT_RAW_DIR,
    batch_id: str | None = None,
    duplicate_rate: float = 0.0,
    conflict_rate: float = 0.0,
    error_rate: float = 0.0,
    chunk_size: int = 50_000,
) -> dict[str, Any]:
    """Stream-generate synthetic events into data/raw/batch_{batch_id}/events.jsonl with exact reconciliation metadata."""
    if duplicate_rate + conflict_rate + error_rate > 0.9:
        raise ValueError("Combined noise rates must not exceed 0.9")

    ensure_thpt_reference_dimensions(ref_dir)
    catalog = load_reference_catalog(ref_dir)
    rng = random.Random(seed)

    bid = batch_id or f"scale_{total_events}_seed{seed}"
    batch_dir = raw_dir / f"batch_{bid}"
    batch_dir.mkdir(parents=True, exist_ok=True)
    events_path = batch_dir / "events.jsonl"

    base_ts = datetime(2026, 10, 10, 0, 0, 0, tzinfo=timezone.utc)
    # Pre-formatted 14-day UTC timestamps lookup (fast string selection without per-event strftime!)
    ts_pool = [
        (base_ts + timedelta(minutes=m * 5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for m in range(14 * 24 * 12)
    ]
    n_ts = len(ts_pool)
    n_enr = len(catalog.enrollments)

    # Ring buffer of recent clean events to synthesize exact duplicates & conflicts without unbounded RAM
    recent_clean: list[dict[str, Any]] = []
    RECENT_CAP = 2000

    sha256 = hashlib.sha256()
    counts = {"total_received": 0, "valid_clean": 0, "duplicate": 0, "conflict": 0, "invalid": 0}
    err_idx = 0
    attempt_seq = 0
    buffer: list[bytes] = []

    with events_path.open("wb") as fh:
        for idx in range(total_events):
            roll = rng.random()
            if recent_clean and roll < duplicate_rate:
                src = recent_clean[idx % len(recent_clean)]
                line_bytes = orjson.dumps(src) + b"\n"
                counts["duplicate"] += 1
            elif recent_clean and roll < duplicate_rate + conflict_rate:
                src = recent_clean[idx % len(recent_clean)]
                mutated = dict(src)
                mutated["payload"] = dict(src["payload"])
                et = src["eventType"]
                if et == "lesson_opened":
                    mutated["payload"]["referrer"] = (
                        "direct_link" if mutated["payload"]["referrer"] != "direct_link" else "next_button"
                    )
                elif et == "lesson_completed":
                    mutated["payload"]["completionTrigger"] = (
                        "video_finished" if mutated["payload"]["completionTrigger"] != "video_finished" else "scroll_bottom"
                    )
                elif et == "video_progress":
                    mutated["payload"]["playedSeconds"] = float(mutated["payload"]["playedSeconds"]) + 1.0
                elif et == "question_answered":
                    mutated["payload"]["isCorrect"] = not bool(mutated["payload"]["isCorrect"])
                elif et == "assessment_submitted":
                    cur = float(mutated["payload"]["score"])
                    mutated["payload"]["score"] = 9.0 if cur != 9.0 else 7.0
                line_bytes = orjson.dumps(mutated) + b"\n"
                counts["conflict"] += 1
            elif roll < duplicate_rate + conflict_rate + error_rate:
                code = ERROR_TYPES[err_idx % len(ERROR_TYPES)]
                err_idx += 1
                enr_id, stu_id, cid, vid_ver = catalog.enrollments[idx % n_enr]
                les_list = catalog.lessons_by_ver[(cid, vid_ver)]
                lid = les_list[0][0]
                if code == "ERR_JSON_INVALID":
                    line_bytes = b'{"eventId":"evt-bad","eventType":\n'
                elif code == "ERR_MISSING_REQUIRED_FIELD":
                    line_bytes = orjson.dumps({"eventId": f"evt-err-{idx}", "schemaVersion": "1.0.0", "courseId": cid}) + b"\n"
                elif code == "ERR_SCHEMA_VERSION_UNSUPPORTED":
                    line_bytes = orjson.dumps({
                        "eventId": f"evt-err-{idx}", "schemaVersion": "9.9.9", "enrollmentId": enr_id,
                        "studentId": stu_id, "courseId": cid, "versionId": vid_ver, "lessonId": lid,
                        "eventType": "lesson_opened", "eventTime": ts_pool[0], "receivedAt": ts_pool[1],
                        "payload": {"device": "desktop", "referrer": "course_outline"},
                    }) + b"\n"
                elif code == "ERR_INVALID_TIMESTAMP":
                    line_bytes = orjson.dumps({
                        "eventId": f"evt-err-{idx}", "schemaVersion": "1.0.0", "enrollmentId": enr_id,
                        "studentId": stu_id, "courseId": cid, "versionId": vid_ver, "lessonId": lid,
                        "eventType": "lesson_opened", "eventTime": ts_pool[100], "receivedAt": ts_pool[10],
                        "payload": {"device": "desktop", "referrer": "course_outline"},
                    }) + b"\n"
                elif code == "ERR_FOREIGN_KEY_NOT_FOUND":
                    line_bytes = orjson.dumps({
                        "eventId": f"evt-err-{idx}", "schemaVersion": "1.0.0", "enrollmentId": "ENR-MISSING",
                        "studentId": "HS-UNKNOWN", "courseId": cid, "versionId": vid_ver, "lessonId": lid,
                        "eventType": "lesson_opened", "eventTime": ts_pool[0], "receivedAt": ts_pool[1],
                        "payload": {"device": "desktop", "referrer": "course_outline"},
                    }) + b"\n"
                else:
                    # ERR_NUMERICAL_OUT_OF_BOUNDS
                    vid_les = [l for l in les_list if l[1] == "video"][0]
                    line_bytes = orjson.dumps({
                        "eventId": f"evt-err-{idx}", "schemaVersion": "1.0.0", "enrollmentId": enr_id,
                        "studentId": stu_id, "courseId": cid, "versionId": vid_ver, "lessonId": vid_les[0],
                        "eventType": "video_progress", "eventTime": ts_pool[0], "receivedAt": ts_pool[1],
                        "payload": {"videoId": vid_les[2], "sessionId": "sess-bad", "positionFromSeconds": 0.0, "positionToSeconds": 9999.0, "playedSeconds": 10.0},
                    }) + b"\n"
                counts["invalid"] += 1
            else:
                enr_id, stu_id, cid, vid_ver = catalog.enrollments[idx % n_enr]
                les_list = catalog.lessons_by_ver[(cid, vid_ver)]
                t_slot = idx % (n_ts - 2)
                ev_ts = ts_pool[t_slot]
                rc_ts = ts_pool[t_slot + 1]
                eid = f"evt-{uuid.UUID(int=(seed * 100_000_000 + idx) & ((1 << 128) - 1))}"

                kind = idx % 5
                if kind == 0:
                    lid = les_list[idx % len(les_list)][0]
                    ev_type = "lesson_opened"
                    payload = {"device": "desktop", "referrer": "course_outline"}
                elif kind == 1:
                    vid_les = [l for l in les_list if l[1] == "video"][0]
                    lid = vid_les[0]
                    dur = float(vid_les[3] or 600)
                    p_from = float((idx % 5) * 60)
                    p_to = min(dur, p_from + 60.0)
                    ev_type = "video_progress"
                    payload = {
                        "videoId": vid_les[2],
                        "sessionId": f"sess-{idx % 500}",
                        "positionFromSeconds": p_from,
                        "positionToSeconds": p_to,
                        "playedSeconds": p_to - p_from,
                    }
                elif kind == 2:
                    q_list = catalog.questions_by_ver[(cid, vid_ver)]
                    qid, lid = q_list[idx % len(q_list)]
                    attempt_seq += 1
                    ev_type = "question_answered"
                    payload = {
                        "attemptId": f"att-{seed}-{attempt_seq}",
                        "questionId": qid,
                        "selectedAnswer": "A",
                        "isCorrect": (idx % 3 != 0),
                    }
                elif kind == 3:
                    qz_les = [l for l in les_list if l[1] == "quiz"][0]
                    lid = qz_les[0]
                    attempt_seq += 1
                    ev_type = "assessment_submitted"
                    payload = {
                        "attemptId": f"att-{seed}-{attempt_seq}",
                        "score": 8.0,
                        "maxScore": 10.0,
                        "timeSpentSeconds": 600,
                    }
                else:
                    lid = les_list[idx % len(les_list)][0]
                    ev_type = "lesson_completed"
                    payload = {"completionTrigger": "scroll_bottom"}

                evt_obj = {
                    "eventId": eid,
                    "schemaVersion": "1.0.0",
                    "enrollmentId": enr_id,
                    "studentId": stu_id,
                    "courseId": cid,
                    "versionId": vid_ver,
                    "lessonId": lid,
                    "eventType": ev_type,
                    "eventTime": ev_ts,
                    "receivedAt": rc_ts,
                    "payload": payload,
                }
                line_bytes = orjson.dumps(evt_obj) + b"\n"
                counts["valid_clean"] += 1
                if len(recent_clean) < RECENT_CAP:
                    recent_clean.append(evt_obj)

            counts["total_received"] += 1
            buffer.append(line_bytes)
            if len(buffer) >= chunk_size:
                chunk_bytes = b"".join(buffer)
                sha256.update(chunk_bytes)
                fh.write(chunk_bytes)
                buffer.clear()

        if buffer:
            chunk_bytes = b"".join(buffer)
            sha256.update(chunk_bytes)
            fh.write(chunk_bytes)
            buffer.clear()

    manifest = {
        "batchId": bid,
        "checksum": sha256.hexdigest(),
        "hashAlgorithm": "sha256",
        "recordCount": counts["total_received"],
        "seed": seed,
        "expectedCounts": counts,
        "status": "READY",
    }
    (batch_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"batch_dir": batch_dir, "manifest": manifest}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate large-scale THPT telemetry events.")
    parser.add_argument("--count", type=int, default=1_000_000)
    parser.add_argument("--seed", type=int, default=20261116)
    parser.add_argument("--batch-id", type=str, default=None)
    parser.add_argument("--dup-rate", type=float, default=0.01)
    parser.add_argument("--conflict-rate", type=float, default=0.005)
    parser.add_argument("--error-rate", type=float, default=0.005)
    args = parser.parse_args()

    res = generate_events_stream(
        total_events=args.count,
        seed=args.seed,
        batch_id=args.batch_id,
        duplicate_rate=args.dup_rate,
        conflict_rate=args.conflict_rate,
        error_rate=args.error_rate,
    )
    print(json.dumps(res["manifest"], indent=2))


if __name__ == "__main__":
    main()
