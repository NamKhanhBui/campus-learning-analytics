"""AC01 E2E Acceptance Test: Golden Dataset Bronze -> Silver ZSTD Parquet -> DuckDB Metrics."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from pipeline.generator.golden_dataset import materialize_golden_dataset
from pipeline.ingestion.ingest import ingest_batch


def _merge_intervals_length(intervals: list[tuple[float, float]], duration: float) -> float:
    clipped = [(max(0.0, s), min(duration, e)) for s, e in intervals if min(duration, e) > max(0.0, s)]
    if not clipped:
        return 0.0
    clipped.sort()
    merged = [clipped[0]]
    for s, e in clipped[1:]:
        ps, pe = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return sum(e - s for s, e in merged)


def test_ac01_golden_dataset_ingestion_and_metrics(tmp_path: Path) -> None:
    ref_dir = tmp_path / "reference"
    raw_dir = tmp_path / "raw"
    clean_dir = tmp_path / "clean" / "events"
    q_dir = tmp_path / "quarantine"
    dedup_db = tmp_path / "clean" / "dedup_index.duckdb"

    golden = materialize_golden_dataset(ref_dir=ref_dir, raw_dir=raw_dir)
    expected = golden["expected"]

    # 1. Ingest AC01 batch
    summary = ingest_batch(
        batch_dir=golden["batches"]["ac01"],
        ref_dir=ref_dir,
        clean_dir=clean_dir,
        quarantine_dir=q_dir,
        dedup_db_path=dedup_db,
        chunk_size=50_000,
    )
    assert summary["total_received"] == expected["ac01_reconciliation"]["total_received"]
    assert summary["valid_clean"] == expected["ac01_reconciliation"]["valid_clean"]
    assert summary["duplicate_ignored"] == 0
    assert summary["conflict_quarantined"] == 0
    assert summary["invalid_quarantined"] == 0

    # 2. Verify Silver Parquet partitions (Asia/Ho_Chi_Minh UTC+7), ZSTD compression, and TIMESTAMPTZ
    part_dirs = sorted(p.name for p in clean_dir.iterdir() if p.is_dir())
    assert part_dirs == [
        "event_date=2026-10-10",
        "event_date=2026-10-15",
        "event_date=2026-10-16",
        "event_date=2026-10-18",
    ]
    sample_pq = next((clean_dir / "event_date=2026-10-15").glob("*.parquet"))
    meta = pq.read_metadata(sample_pq)
    assert meta.row_group(0).column(0).compression == "ZSTD"
    schema = pq.read_schema(sample_pq)
    assert schema.field("event_time").type == pa.timestamp("us", tz="UTC")

    # 3. Query Silver Parquet with DuckDB (SET max_memory = '8GB') and verify M01-M07 + Video
    con = duckdb.connect(":memory:")
    con.execute("SET max_memory = '8GB';")
    silver_glob = str(clean_dir / "**" / "*.parquet")
    lessons_pq = str(ref_dir / "dim_lessons.parquet")
    enrollments_pq = str(ref_dir / "dim_enrollments.parquet")
    courses_pq = str(ref_dir / "dim_courses.parquet")
    questions_pq = str(ref_dir / "dim_questions.parquet")

    # M01: DAU by Asia/Ho_Chi_Minh date & window distinct
    dau_rows = con.execute(
        f"""
        SELECT strftime(CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE), '%Y-%m-%d') AS d,
               COUNT(DISTINCT student_id) AS dau
        FROM read_parquet('{silver_glob}', hive_partitioning=true)
        GROUP BY 1
        ORDER BY 1;
        """
    ).fetchall()
    assert dict(dau_rows) == expected["dau_by_date"]
    window_distinct = con.execute(
        f"SELECT COUNT(DISTINCT student_id) FROM read_parquet('{silver_glob}', hive_partitioning=true);"
    ).fetchone()[0]
    assert window_distinct == expected["dau_distinct_window"]

    # M02: Lesson completion count (distinct enrollment_id)
    lc_rows = con.execute(
        f"""
        SELECT lesson_id, COUNT(DISTINCT enrollment_id) AS cnt
        FROM read_parquet('{silver_glob}', hive_partitioning=true)
        WHERE event_type = 'lesson_completed'
        GROUP BY 1;
        """
    ).fetchall()
    assert dict(lc_rows) == expected["lesson_completed"]

    # M03 & M04: Course completion rate @ 2026-10-20 (NULL when total_enrollments == 0)
    cr_rows = con.execute(
        f"""
        WITH mandatory_cnt AS (
            SELECT course_id, version_id, COUNT(*) AS req_cnt
            FROM read_parquet('{lessons_pq}')
            WHERE is_mandatory
            GROUP BY 1, 2
        ),
        done_mandatory AS (
            SELECT e.enrollment_id, COUNT(DISTINCT s.lesson_id) AS done_cnt
            FROM read_parquet('{enrollments_pq}') e
            JOIN read_parquet('{silver_glob}', hive_partitioning=true) s
              ON s.enrollment_id = e.enrollment_id AND s.event_type = 'lesson_completed'
            JOIN read_parquet('{lessons_pq}') l
              ON l.lesson_id = s.lesson_id AND l.is_mandatory
            GROUP BY 1
        ),
        enr_status AS (
            SELECT e.course_id, e.enrollment_id,
                   CASE WHEN COALESCE(d.done_cnt, 0) = m.req_cnt THEN 1 ELSE 0 END AS is_done
            FROM read_parquet('{enrollments_pq}') e
            JOIN mandatory_cnt m ON m.course_id = e.course_id AND m.version_id = e.version_id
            LEFT JOIN done_mandatory d ON d.enrollment_id = e.enrollment_id
        )
        SELECT c.course_id,
               ROUND(SUM(es.is_done) * 100.0 / NULLIF(COUNT(es.enrollment_id), 0), 2) AS rate_pct
        FROM read_parquet('{courses_pq}') c
        LEFT JOIN enr_status es ON es.course_id = c.course_id
        GROUP BY 1;
        """
    ).fetchall()
    for cid, rate in cr_rows:
        assert rate == expected["course_completion_rate_pct"][cid]

    # M06: Question error rate (NULL when attempts == 0)
    q_rows = con.execute(
        f"""
        WITH qa AS (
            SELECT json_extract_string(payload_json, '$.questionId') AS question_id,
                   student_id,
                   CAST(json_extract(payload_json, '$.isCorrect') AS BOOLEAN) AS is_correct
            FROM read_parquet('{silver_glob}', hive_partitioning=true)
            WHERE event_type = 'question_answered'
        )
        SELECT q.question_id,
               COUNT(qa.question_id) AS total_attempts,
               COUNT(DISTINCT qa.student_id) AS distinct_students,
               SUM(CASE WHEN qa.is_correct = FALSE THEN 1 ELSE 0 END) AS wrong_answers,
               ROUND(SUM(CASE WHEN qa.is_correct = FALSE THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(qa.question_id), 0), 2) AS error_rate_pct
        FROM read_parquet('{questions_pq}') q
        LEFT JOIN qa ON qa.question_id = q.question_id
        GROUP BY 1;
        """
    ).fetchall()
    for qid, tot, stu_cnt, wrong, err_pct in q_rows:
        exp_q = expected["question_stats"][qid]
        assert tot == exp_q["total_attempts"]
        assert stu_cnt == exp_q["distinct_students"]
        assert wrong == exp_q["wrong_answers"]
        assert err_pct == exp_q["error_rate_pct"]

    # Video Watch Time vs Content Coverage
    vp_rows = con.execute(
        f"""
        SELECT s.lesson_id, s.student_id, l.duration_seconds, s.payload_json
        FROM read_parquet('{silver_glob}', hive_partitioning=true) s
        JOIN read_parquet('{lessons_pq}') l ON l.lesson_id = s.lesson_id
        WHERE s.event_type = 'video_progress';
        """
    ).fetchall()
    by_video_stu: dict[tuple[str, str], tuple[float, list[dict]]] = {}
    for lid, sid, dur, p_json in vp_rows:
        p = json.loads(p_json)
        entry = by_video_stu.setdefault((lid, sid), (float(dur), []))
        entry[1].append(p)

    for key, (dur, payloads) in by_video_stu.items():
        wt = round(sum(float(p["playedSeconds"]) for p in payloads), 2)
        cov_len = _merge_intervals_length(
            [(float(p["positionFromSeconds"]), float(p["positionToSeconds"])) for p in payloads],
            dur,
        )
        cov_pct = round(min(100.0, (cov_len / dur) * 100.0), 2)
        assert wt == expected["video_engagement"][key]["watch_time_seconds"]
        assert cov_pct == expected["video_engagement"][key]["content_coverage_pct"]

    # M05 & M07: Drop-off & At-risk as of 2026-10-20
    report_date = date(2026, 10, 20)
    enr_activity = con.execute(
        f"""
        WITH completed_mandatory AS (
            SELECT e.enrollment_id, COUNT(DISTINCT s.lesson_id) AS done_cnt
            FROM read_parquet('{enrollments_pq}') e
            JOIN read_parquet('{silver_glob}', hive_partitioning=true) s
              ON s.enrollment_id = e.enrollment_id AND s.event_type = 'lesson_completed'
            JOIN read_parquet('{lessons_pq}') l
              ON l.lesson_id = s.lesson_id AND l.is_mandatory
            GROUP BY 1
        ),
        mandatory_cnt AS (
            SELECT course_id, version_id, COUNT(*) AS req_cnt
            FROM read_parquet('{lessons_pq}') WHERE is_mandatory GROUP BY 1, 2
        ),
        last_act AS (
            SELECT enrollment_id,
                   MAX(CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE)) AS last_date
            FROM read_parquet('{silver_glob}', hive_partitioning=true)
            GROUP BY 1
        ),
        highest_open AS (
            SELECT s.enrollment_id,
                   arg_max(s.lesson_id, l.order_index) AS drop_lesson
            FROM read_parquet('{silver_glob}', hive_partitioning=true) s
            JOIN read_parquet('{lessons_pq}') l ON l.lesson_id = s.lesson_id
            WHERE s.event_type = 'lesson_opened'
            GROUP BY 1
        )
        SELECT e.enrollment_id,
               CAST(timezone('Asia/Ho_Chi_Minh', CAST(e.enrolled_at AS TIMESTAMPTZ)) AS DATE) AS enr_date,
               la.last_date,
               ho.drop_lesson,
               COALESCE(cm.done_cnt, 0) = mc.req_cnt AS is_done
        FROM read_parquet('{enrollments_pq}') e
        JOIN mandatory_cnt mc ON mc.course_id = e.course_id AND mc.version_id = e.version_id
        LEFT JOIN completed_mandatory cm ON cm.enrollment_id = e.enrollment_id
        LEFT JOIN last_act la ON la.enrollment_id = e.enrollment_id
        LEFT JOIN highest_open ho ON ho.enrollment_id = e.enrollment_id
        ORDER BY 1;
        """
    ).fetchall()

    drop_off: dict[str, str] = {}
    at_risk: list[str] = []
    for enr_id, enr_date, last_date, drop_lesson, is_done in enr_activity:
        if is_done:
            continue
        if last_date is not None and (report_date - last_date).days >= 7 and drop_lesson is not None:
            drop_off[enr_id] = drop_lesson
        days_since_enroll = (report_date - enr_date).days
        days_inactive = (report_date - last_date).days if last_date is not None else days_since_enroll
        if days_since_enroll >= 7 and days_inactive >= 7:
            at_risk.append(enr_id)

    assert drop_off == expected["drop_off_by_enrollment"]
    assert at_risk == expected["at_risk_enrollments"]
    con.close()
