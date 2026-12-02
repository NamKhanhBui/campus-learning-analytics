"""Chunked schema, foreign-key, timestamp, and numerical bounds validator (7 Quarantine codes)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import orjson
import pyarrow.parquet as pq

TZ_VN = timezone(timedelta(hours=7))

REQUIRED_ENVELOPE_KEYS = frozenset({
    "eventId",
    "schemaVersion",
    "enrollmentId",
    "studentId",
    "courseId",
    "versionId",
    "lessonId",
    "eventType",
    "eventTime",
    "receivedAt",
    "payload",
})

VALID_EVENT_TYPES = frozenset({
    "lesson_opened",
    "lesson_completed",
    "video_progress",
    "question_answered",
    "assessment_submitted",
})

VALID_DEVICES = frozenset({"desktop", "mobile", "tablet"})
VALID_REFERRERS = frozenset({"course_outline", "next_button", "direct_link"})
VALID_TRIGGERS = frozenset({"scroll_bottom", "video_finished", "quiz_passed"})


@dataclass(slots=True)
class LessonRef:
    course_id: str
    version_id: str
    content_type: str
    video_id: str | None
    duration_seconds: int | None


@dataclass(slots=True)
class ReferenceStore:
    students: frozenset[str]
    courses: frozenset[str]
    versions: frozenset[tuple[str, str]]
    lessons: dict[str, LessonRef]
    enrollments: dict[str, tuple[str, str, str]]  # enrollment_id -> (student_id, course_id, version_id)
    questions: dict[str, tuple[str, str]]  # question_id -> (course_id, version_id)

    @classmethod
    def from_parquet_dir(cls, ref_dir: Path) -> "ReferenceStore":
        stu_tbl = pq.read_table(ref_dir / "dim_students.parquet", columns=["student_id"])
        students = frozenset(stu_tbl["student_id"].to_pylist())

        crs_tbl = pq.read_table(ref_dir / "dim_courses.parquet", columns=["course_id"])
        courses = frozenset(crs_tbl["course_id"].to_pylist())

        ver_tbl = pq.read_table(ref_dir / "dim_course_versions.parquet", columns=["course_id", "version_id"])
        versions = frozenset(zip(ver_tbl["course_id"].to_pylist(), ver_tbl["version_id"].to_pylist()))

        les_tbl = pq.read_table(
            ref_dir / "dim_lessons.parquet",
            columns=["lesson_id", "course_id", "version_id", "content_type", "video_id", "duration_seconds"],
        )
        lessons: dict[str, LessonRef] = {}
        for lid, cid, vid_ver, ctype, vid_id, dur in zip(
            les_tbl["lesson_id"].to_pylist(),
            les_tbl["course_id"].to_pylist(),
            les_tbl["version_id"].to_pylist(),
            les_tbl["content_type"].to_pylist(),
            les_tbl["video_id"].to_pylist(),
            les_tbl["duration_seconds"].to_pylist(),
        ):
            lessons[lid] = LessonRef(
                course_id=cid,
                version_id=vid_ver,
                content_type=ctype,
                video_id=vid_id,
                duration_seconds=dur,
            )

        enr_tbl = pq.read_table(
            ref_dir / "dim_enrollments.parquet",
            columns=["enrollment_id", "student_id", "course_id", "version_id"],
        )
        enrollments = {
            eid: (sid, cid, vid_ver)
            for eid, sid, cid, vid_ver in zip(
                enr_tbl["enrollment_id"].to_pylist(),
                enr_tbl["student_id"].to_pylist(),
                enr_tbl["course_id"].to_pylist(),
                enr_tbl["version_id"].to_pylist(),
            )
        }

        questions: dict[str, tuple[str, str]] = {}
        q_path = ref_dir / "dim_questions.parquet"
        if q_path.exists():
            q_tbl = pq.read_table(q_path, columns=["question_id", "course_id", "version_id"])
            questions = {
                qid: (cid, vid_ver)
                for qid, cid, vid_ver in zip(
                    q_tbl["question_id"].to_pylist(),
                    q_tbl["course_id"].to_pylist(),
                    q_tbl["version_id"].to_pylist(),
                )
            }

        return cls(
            students=students,
            courses=courses,
            versions=versions,
            lessons=lessons,
            enrollments=enrollments,
            questions=questions,
        )


@dataclass(slots=True)
class ValidatedEvent:
    row_number: int
    event_id: str
    schema_version: str
    enrollment_id: str
    student_id: str
    course_id: str
    version_id: str
    lesson_id: str | None
    event_type: str
    event_time_utc: datetime
    received_at_utc: datetime
    event_date: date
    lag_days: int
    requires_backfill: bool
    payload_json: str
    payload_sha256: str
    raw_payload: str
    is_qa: bool
    attempt_id: str | None
    question_id: str | None
    is_correct: bool | None


@dataclass(slots=True)
class QuarantineRecord:
    batch_id: str
    row_number: int
    event_id: str | None
    error_code: str
    error_detail: str
    raw_payload: str


def _parse_utc_iso(ts: Any) -> datetime | None:
    if not isinstance(ts, str) or len(ts) < 19:
        return None
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def canonical_payload_sha256(evt: dict[str, Any]) -> tuple[str, str]:
    """Compute canonical JSON (sort-keys) and SHA-256 digest for conflict detection."""
    payload_bytes = orjson.dumps(evt["payload"], option=orjson.OPT_SORT_KEYS)
    canonical_envelope = orjson.dumps(
        {
            "enrollmentId": evt["enrollmentId"],
            "studentId": evt["studentId"],
            "courseId": evt["courseId"],
            "versionId": evt["versionId"],
            "lessonId": evt["lessonId"],
            "eventType": evt["eventType"],
            "eventTime": evt["eventTime"],
            "payload": evt["payload"],
        },
        option=orjson.OPT_SORT_KEYS,
    )
    return payload_bytes.decode("utf-8"), hashlib.sha256(canonical_envelope).hexdigest()


def validate_chunk(
    raw_lines: list[bytes],
    start_row_number: int,
    batch_id: str,
    refs: ReferenceStore,
    ts_cache: dict[str, datetime] | None = None,
) -> tuple[list[ValidatedEvent], list[QuarantineRecord]]:
    """Validate a chunk of JSONL lines into ValidatedEvents and QuarantineRecords."""
    valid: list[ValidatedEvent] = []
    quarantine: list[QuarantineRecord] = []
    cache = ts_cache if ts_cache is not None else {}

    students = refs.students
    courses = refs.courses
    versions = refs.versions
    lessons = refs.lessons
    enrollments = refs.enrollments
    questions = refs.questions

    for offset, raw_bytes in enumerate(raw_lines):
        row_num = start_row_number + offset
        raw_str = raw_bytes.decode("utf-8", errors="replace").rstrip("\r\n")

        try:
            evt = orjson.loads(raw_bytes)
        except Exception as exc:
            quarantine.append(QuarantineRecord(batch_id, row_num, None, "ERR_JSON_INVALID", str(exc), raw_str))
            continue

        if not isinstance(evt, dict):
            quarantine.append(QuarantineRecord(batch_id, row_num, None, "ERR_JSON_INVALID", "JSON root must be an object", raw_str))
            continue

        event_id = evt.get("eventId") if isinstance(evt.get("eventId"), str) else None
        if not REQUIRED_ENVELOPE_KEYS.issubset(evt.keys()) or not event_id:
            quarantine.append(QuarantineRecord(batch_id, row_num, event_id, "ERR_MISSING_REQUIRED_FIELD", "Missing required envelope field", raw_str))
            continue

        schema_ver = evt["schemaVersion"]
        ev_type = evt["eventType"]
        if schema_ver != "1.0.0" or ev_type not in VALID_EVENT_TYPES:
            quarantine.append(QuarantineRecord(batch_id, row_num, event_id, "ERR_SCHEMA_VERSION_UNSUPPORTED", f"Unsupported schemaVersion={schema_ver} or eventType={ev_type}", raw_str))
            continue

        ev_ts_raw = evt["eventTime"]
        rc_ts_raw = evt["receivedAt"]
        ev_dt = cache.get(ev_ts_raw) if isinstance(ev_ts_raw, str) else None
        if ev_dt is None:
            ev_dt = _parse_utc_iso(ev_ts_raw)
            if ev_dt is not None and len(cache) < 50_000:
                cache[ev_ts_raw] = ev_dt

        rc_dt = cache.get(rc_ts_raw) if isinstance(rc_ts_raw, str) else None
        if rc_dt is None:
            rc_dt = _parse_utc_iso(rc_ts_raw)
            if rc_dt is not None and len(cache) < 50_000:
                cache[rc_ts_raw] = rc_dt

        if ev_dt is None or rc_dt is None or ev_dt > rc_dt:
            quarantine.append(QuarantineRecord(batch_id, row_num, event_id, "ERR_INVALID_TIMESTAMP", "Invalid UTC timestamp or eventTime > receivedAt", raw_str))
            continue

        stu_id = evt["studentId"]
        crs_id = evt["courseId"]
        ver_id = evt["versionId"]
        enr_id = evt["enrollmentId"]
        les_id = evt["lessonId"]

        enr_ref = enrollments.get(enr_id)
        les_ref = lessons.get(les_id) if isinstance(les_id, str) else None
        if (
            stu_id not in students
            or crs_id not in courses
            or (crs_id, ver_id) not in versions
            or enr_ref is None
            or enr_ref != (stu_id, crs_id, ver_id)
            or les_ref is None
            or les_ref.course_id != crs_id
            or les_ref.version_id != ver_id
        ):
            quarantine.append(QuarantineRecord(batch_id, row_num, event_id, "ERR_FOREIGN_KEY_NOT_FOUND", "Foreign key reference mismatch in dim_*", raw_str))
            continue

        payload = evt["payload"]
        if not isinstance(payload, dict):
            quarantine.append(QuarantineRecord(batch_id, row_num, event_id, "ERR_MISSING_REQUIRED_FIELD", "payload must be an object", raw_str))
            continue

        err_code: str | None = None
        err_msg = ""
        is_qa = False
        attempt_id: str | None = None
        question_id: str | None = None
        is_correct: bool | None = None

        if ev_type == "lesson_opened":
            if payload.get("device") not in VALID_DEVICES or payload.get("referrer") not in VALID_REFERRERS:
                err_code, err_msg = "ERR_MISSING_REQUIRED_FIELD", "Invalid lesson_opened payload"
        elif ev_type == "lesson_completed":
            if payload.get("completionTrigger") not in VALID_TRIGGERS:
                err_code, err_msg = "ERR_MISSING_REQUIRED_FIELD", "Invalid lesson_completed payload"
        elif ev_type == "video_progress":
            vid_id = payload.get("videoId")
            sess_id = payload.get("sessionId")
            pf = payload.get("positionFromSeconds")
            pt = payload.get("positionToSeconds")
            ps = payload.get("playedSeconds")
            if not isinstance(vid_id, str) or not isinstance(sess_id, str) or pf is None or pt is None or ps is None:
                err_code, err_msg = "ERR_MISSING_REQUIRED_FIELD", "Missing video_progress payload fields"
            elif les_ref.content_type != "video" or vid_id != les_ref.video_id:
                err_code, err_msg = "ERR_FOREIGN_KEY_NOT_FOUND", "videoId does not match lesson video_asset"
            elif not isinstance(pf, (int, float)) or not isinstance(pt, (int, float)) or not isinstance(ps, (int, float)):
                err_code, err_msg = "ERR_NUMERICAL_OUT_OF_BOUNDS", "Non-numeric video_progress metrics"
            else:
                dur = float(les_ref.duration_seconds or 0)
                if ps < 0 or pf < 0 or pf > pt or pt > dur:
                    err_code, err_msg = "ERR_NUMERICAL_OUT_OF_BOUNDS", f"Video bounds violated (duration={dur})"
        elif ev_type == "question_answered":
            attempt_id = payload.get("attemptId")
            question_id = payload.get("questionId")
            sel_ans = payload.get("selectedAnswer")
            is_correct = payload.get("isCorrect")
            if not isinstance(attempt_id, str) or not isinstance(question_id, str) or not isinstance(sel_ans, str) or not isinstance(is_correct, bool):
                err_code, err_msg = "ERR_MISSING_REQUIRED_FIELD", "Missing question_answered payload fields"
            elif questions and questions.get(question_id) != (crs_id, ver_id):
                err_code, err_msg = "ERR_FOREIGN_KEY_NOT_FOUND", f"questionId {question_id} not found for course/version"
            else:
                is_qa = True
        elif ev_type == "assessment_submitted":
            att = payload.get("attemptId")
            score = payload.get("score")
            max_score = payload.get("maxScore")
            spent = payload.get("timeSpentSeconds")
            if not isinstance(att, str) or score is None or max_score is None or spent is None:
                err_code, err_msg = "ERR_MISSING_REQUIRED_FIELD", "Missing assessment_submitted payload fields"
            elif not isinstance(score, (int, float)) or not isinstance(max_score, (int, float)) or not isinstance(spent, (int, float)):
                err_code, err_msg = "ERR_NUMERICAL_OUT_OF_BOUNDS", "Non-numeric assessment_submitted fields"
            elif max_score <= 0 or score < 0 or score > max_score or spent < 0:
                err_code, err_msg = "ERR_NUMERICAL_OUT_OF_BOUNDS", "Assessment score or timeSpent out of bounds"

        if err_code is not None:
            quarantine.append(QuarantineRecord(batch_id, row_num, event_id, err_code, err_msg, raw_str))
            continue

        payload_json, payload_sha256 = canonical_payload_sha256(evt)
        ev_vn_date = ev_dt.astimezone(TZ_VN).date()
        rc_vn_date = rc_dt.astimezone(TZ_VN).date()
        lag_days = (rc_vn_date - ev_vn_date).days

        valid.append(
            ValidatedEvent(
                row_number=row_num,
                event_id=event_id,
                schema_version=schema_ver,
                enrollment_id=enr_id,
                student_id=stu_id,
                course_id=crs_id,
                version_id=ver_id,
                lesson_id=les_id,
                event_type=ev_type,
                event_time_utc=ev_dt,
                received_at_utc=rc_dt,
                event_date=ev_vn_date,
                lag_days=lag_days,
                requires_backfill=lag_days > 7,
                payload_json=payload_json,
                payload_sha256=payload_sha256,
                raw_payload=raw_str,
                is_qa=is_qa,
                attempt_id=attempt_id,
                question_id=question_id,
                is_correct=is_correct,
            )
        )

    return valid, quarantine
