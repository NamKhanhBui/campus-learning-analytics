"""DuckDB Gold-layer aggregation engine (SET max_memory = '8GB', absolute DUCKDB_TEMP_DIR)."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from pipeline.aggregation.video_coverage import merge_intervals_length
from pipeline.duckdb_config import open_duckdb, resolve_duckdb_temp_dir, write_parquet_atomic
from pipeline.ingestion.partition_lock import acquire_partition_locks, acquire_resource_lock

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_REF_DIR = ROOT_DIR / "data" / "reference"
DEFAULT_CLEAN_DIR = ROOT_DIR / "data" / "clean" / "events"
DEFAULT_GOLD_DIR = ROOT_DIR / "data" / "aggregated"
DEFAULT_QUARANTINE_DIR = ROOT_DIR / "data" / "quarantine"


def _query_arrow(
    con: duckdb.DuckDBPyConnection,
    sql: str,
    params: list[Any] | None = None,
) -> pa.Table:
    return con.sql(sql, params=params).to_arrow_table() if params is not None else con.sql(sql).to_arrow_table()


def _write_parquet_atomic(table: pa.Table, target_path: Path) -> None:
    write_parquet_atomic(table, target_path)


def _create_empty_silver_view(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE OR REPLACE TEMP VIEW v_silver_active AS
        SELECT CAST(NULL AS VARCHAR) AS event_id,
               CAST(NULL AS VARCHAR) AS schema_version,
               CAST(NULL AS VARCHAR) AS enrollment_id,
               CAST(NULL AS VARCHAR) AS student_id,
               CAST(NULL AS VARCHAR) AS course_id,
               CAST(NULL AS VARCHAR) AS version_id,
               CAST(NULL AS VARCHAR) AS lesson_id,
               CAST(NULL AS VARCHAR) AS event_type,
               CAST(NULL AS TIMESTAMPTZ) AS event_time,
               CAST(NULL AS TIMESTAMPTZ) AS received_at,
               CAST(NULL AS DATE) AS event_date,
               CAST(NULL AS INTEGER) AS lag_days,
               CAST(NULL AS BOOLEAN) AS requires_backfill,
               CAST(NULL AS VARCHAR) AS payload_json,
               CAST(NULL AS VARCHAR) AS payload_sha256,
               CAST(NULL AS VARCHAR) AS batch_id
        WHERE 1 = 0;
        """
    )


def _compute_pending_backfill(
    con: duckdb.DuckDBPyConnection,
    has_parquet: bool,
) -> tuple[int, list[str]]:
    if not has_parquet:
        return 0, []
    rows = con.execute(
        """
        SELECT strftime(CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE), '%Y-%m-%d') AS d,
               COUNT(*)::BIGINT AS cnt
        FROM v_silver_raw
        WHERE requires_backfill = TRUE
        GROUP BY 1
        ORDER BY 1;
        """
    ).fetchall()
    total = sum(int(r[1]) for r in rows)
    dates = [str(r[0]) for r in rows if r[0]]
    return total, dates


def _sql_in_dates(dates: list[str]) -> str:
    escaped = [d.replace("'", "''") for d in dates]
    return ", ".join(f"DATE '{d}'" for d in escaped)


def build_gold_marts(
    *,
    ref_dir: Path = DEFAULT_REF_DIR,
    clean_dir: Path = DEFAULT_CLEAN_DIR,
    gold_dir: Path = DEFAULT_GOLD_DIR,
    lock_dir: Path | None = None,
    report_date_local: str | None = None,
    max_memory: str = "8GB",
) -> dict[str, Any]:
    """Compute and atomically persist all Gold Parquet marts from Silver + Reference dimensions."""
    eff_lock_dir = lock_dir or (clean_dir.parent / "locks")
    with acquire_resource_lock(eff_lock_dir, "gold_update"):
        return _build_gold_impl(
            ref_dir=ref_dir,
            clean_dir=clean_dir,
            gold_dir=gold_dir,
            report_date_local=report_date_local,
            incremental_dates=None,
            max_memory=max_memory,
        )


def _build_gold_impl(
    *,
    ref_dir: Path,
    clean_dir: Path,
    gold_dir: Path,
    report_date_local: str | None,
    incremental_dates: list[str] | None,
    max_memory: str,
) -> dict[str, Any]:
    gold_dir.mkdir(parents=True, exist_ok=True)
    con = open_duckdb(":memory:", temp_fallback=gold_dir, max_memory=max_memory)

    try:
        parquet_files = list(clean_dir.glob("**/part-*.parquet")) if clean_dir.exists() else []
        has_parquet = len(parquet_files) > 0
        existing_meta_path = gold_dir / "gold_metadata.json"
        existing_meta = (
            json.loads(existing_meta_path.read_text(encoding="utf-8"))
            if existing_meta_path.exists()
            else {}
        )

        if has_parquet:
            silver_glob = (clean_dir / "**" / "part-*.parquet").as_posix().replace("'", "''")
            con.execute(
                f"""
                CREATE OR REPLACE TEMP VIEW v_silver_raw AS
                SELECT * FROM read_parquet('{silver_glob}', hive_partitioning=true);
                """
            )
            if report_date_local is not None:
                report_date_obj = date.fromisoformat(report_date_local)
            elif incremental_dates and existing_meta.get("report_date_local"):
                report_date_obj = date.fromisoformat(existing_meta["report_date_local"])
            else:
                max_d = con.execute(
                    "SELECT MAX(CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE)) FROM v_silver_raw WHERE NOT requires_backfill;"
                ).fetchone()[0]
                report_date_obj = max_d if max_d is not None else datetime.now(timezone(timedelta(hours=7))).date()

            report_date_sql = report_date_obj.isoformat()
            con.execute(
                f"""
                CREATE OR REPLACE TEMP VIEW v_silver_active AS
                SELECT *,
                       CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE) AS vn_event_date
                FROM v_silver_raw
                WHERE requires_backfill = FALSE
                  AND CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE) <= DATE '{report_date_sql}';
                """
            )
        else:
            report_date_obj = (
                date.fromisoformat(report_date_local)
                if report_date_local
                else datetime.now(timezone(timedelta(hours=7))).date()
            )
            _create_empty_silver_view(con)

        # Register reference Parquet views
        for dim_name in (
            "dim_students",
            "dim_courses",
            "dim_course_versions",
            "dim_lessons",
            "dim_enrollments",
            "dim_questions",
        ):
            dim_path = (ref_dir / f"{dim_name}.parquet").as_posix().replace("'", "''")
            con.execute(f"CREATE OR REPLACE TEMP VIEW {dim_name} AS SELECT * FROM read_parquet('{dim_path}');")

        daily_course_path = gold_dir / "agg_daily_course_activity.parquet"
        daily_school_path = gold_dir / "agg_daily_school_activity.parquet"
        can_incremental = bool(
            has_parquet
            and incremental_dates
            and daily_course_path.exists()
            and daily_school_path.exists()
            and existing_meta.get("report_date_local") == report_date_obj.isoformat()
        )

        if can_incremental and incremental_dates is not None:
            date_list_sql = _sql_in_dates(incremental_dates)
            part_globs = [
                (clean_dir / f"event_date={d}" / "*.parquet").as_posix().replace("'", "''")
                for d in incremental_dates
                if (clean_dir / f"event_date={d}").exists() and list((clean_dir / f"event_date={d}").glob("*.parquet"))
            ]
            if part_globs:
                files_arr = ", ".join(f"'{g}'" for g in part_globs)
                con.execute(
                    f"""
                    CREATE OR REPLACE TEMP VIEW v_silver_affected AS
                    SELECT *,
                           CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE) AS vn_event_date
                    FROM read_parquet([{files_arr}], hive_partitioning=true)
                    WHERE requires_backfill = FALSE
                      AND CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE) <= DATE '{report_date_obj.isoformat()}'
                      AND CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE) IN ({date_list_sql});
                    """
                )
            else:
                con.execute(
                    "CREATE OR REPLACE TEMP VIEW v_silver_affected AS SELECT * FROM v_silver_active WHERE 1=0;"
                )

            dc_sql_path = daily_course_path.as_posix().replace("'", "''")
            t_daily_course = _query_arrow(
                con,
                f"""
                SELECT * FROM read_parquet('{dc_sql_path}')
                WHERE event_date NOT IN ({date_list_sql})
                UNION ALL
                SELECT vn_event_date AS event_date,
                       course_id,
                       COUNT(DISTINCT student_id)::BIGINT AS dau_count,
                       COUNT(DISTINCT lesson_id)::BIGINT AS active_lessons_count,
                       COUNT(*)::BIGINT AS total_events
                FROM v_silver_affected
                GROUP BY 1, 2
                ORDER BY 2, 1;
                """,
            )
            ds_sql_path = daily_school_path.as_posix().replace("'", "''")
            t_daily_school = _query_arrow(
                con,
                f"""
                SELECT * FROM read_parquet('{ds_sql_path}')
                WHERE event_date NOT IN ({date_list_sql})
                UNION ALL
                SELECT vn_event_date AS event_date,
                       COUNT(DISTINCT student_id)::BIGINT AS dau_count,
                       COUNT(DISTINCT course_id)::BIGINT AS active_courses_count,
                       COUNT(*)::BIGINT AS total_events
                FROM v_silver_affected
                GROUP BY 1
                ORDER BY 1;
                """,
            )
        else:
            # 1. agg_daily_course_activity (clustered by course_id, event_date)
            t_daily_course = _query_arrow(
                con,
                """
                SELECT CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE) AS event_date,
                       course_id,
                       COUNT(DISTINCT student_id)::BIGINT AS dau_count,
                       COUNT(DISTINCT lesson_id)::BIGINT AS active_lessons_count,
                       COUNT(*)::BIGINT AS total_events
                FROM v_silver_active
                GROUP BY 1, 2
                ORDER BY 2, 1;
                """,
            )
            # 1b. agg_daily_school_activity (non-additive school-wide DAU per event_date)
            t_daily_school = _query_arrow(
                con,
                """
                SELECT CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE) AS event_date,
                       COUNT(DISTINCT student_id)::BIGINT AS dau_count,
                       COUNT(DISTINCT course_id)::BIGINT AS active_courses_count,
                       COUNT(*)::BIGINT AS total_events
                FROM v_silver_active
                GROUP BY 1
                ORDER BY 1;
                """,
            )

        _write_parquet_atomic(t_daily_course, daily_course_path)
        _write_parquet_atomic(t_daily_school, daily_school_path)

        # 2. fact_enrollment_completion (M03 & M04 Completion Rate @ T, clustered by course_id, student_id)
        t_fact_completion = _query_arrow(
            con,
            """
            WITH mandatory_req AS (
                SELECT course_id, version_id, COUNT(*)::BIGINT AS req_cnt
                FROM dim_lessons
                WHERE is_mandatory = TRUE
                GROUP BY 1, 2
            ),
            per_lesson_first_done AS (
                SELECT s.enrollment_id,
                       s.lesson_id,
                       MIN(s.event_time) AS first_done_at
                FROM v_silver_active s
                JOIN dim_lessons l ON l.lesson_id = s.lesson_id AND l.is_mandatory = TRUE
                WHERE s.event_type = 'lesson_completed'
                GROUP BY 1, 2
            ),
            enr_done AS (
                SELECT e.enrollment_id,
                       COUNT(p.lesson_id)::BIGINT AS done_cnt,
                       MAX(p.first_done_at) AS max_done_at
                FROM dim_enrollments e
                LEFT JOIN per_lesson_first_done p ON p.enrollment_id = e.enrollment_id
                GROUP BY 1
            )
            SELECT e.enrollment_id,
                   e.student_id,
                   e.course_id,
                   e.version_id,
                   CAST(e.enrolled_at AS TIMESTAMPTZ) AS enrolled_at,
                   CASE
                       WHEN COALESCE(m.req_cnt, 0) > 0 AND ed.done_cnt = m.req_cnt
                       THEN ed.max_done_at
                       ELSE NULL
                   END AS completed_at
            FROM dim_enrollments e
            LEFT JOIN mandatory_req m ON m.course_id = e.course_id AND m.version_id = e.version_id
            LEFT JOIN enr_done ed ON ed.enrollment_id = e.enrollment_id
            ORDER BY e.course_id, e.student_id, e.enrollment_id;
            """,
        )
        _write_parquet_atomic(t_fact_completion, gold_dir / "fact_enrollment_completion.parquet")
        con.register("v_fact_completion", t_fact_completion)

        # 3. mart_need_support_students (M07) & observed drop-off helper
        t_enr_activity = _query_arrow(
            con,
            """
            WITH last_act AS (
                SELECT enrollment_id,
                       MAX(event_time) AS last_event_time,
                       MAX(CAST(timezone('Asia/Ho_Chi_Minh', event_time) AS DATE)) AS last_active_date
                FROM v_silver_active
                GROUP BY 1
            ),
            highest_open AS (
                SELECT s.enrollment_id,
                       arg_max(s.lesson_id, (l.order_index, s.event_time)) AS last_opened_lesson
                FROM v_silver_active s
                JOIN dim_lessons l ON l.lesson_id = s.lesson_id
                WHERE s.event_type = 'lesson_opened'
                GROUP BY 1
            )
            SELECT fc.enrollment_id,
                   fc.student_id,
                   st.class_code,
                   st.major,
                   st.cohort,
                   fc.course_id,
                   c.course_name,
                   fc.version_id,
                   fc.enrolled_at,
                   la.last_event_time,
                   la.last_active_date,
                   ho.last_opened_lesson,
                   CAST(timezone('Asia/Ho_Chi_Minh', fc.enrolled_at) AS DATE) AS enrolled_date_vn,
                   fc.completed_at IS NOT NULL AS is_completed
            FROM v_fact_completion fc
            JOIN dim_students st ON st.student_id = fc.student_id
            JOIN dim_courses c ON c.course_id = fc.course_id
            LEFT JOIN last_act la ON la.enrollment_id = fc.enrollment_id
            LEFT JOIN highest_open ho ON ho.enrollment_id = fc.enrollment_id
            WHERE CAST(timezone('Asia/Ho_Chi_Minh', fc.enrolled_at) AS DATE) <= ?;
            """,
            [report_date_obj],
        )
        con.register("v_enr_activity", t_enr_activity)

        t_need_support = _query_arrow(
            con,
            """
            SELECT enrollment_id,
                   student_id,
                   class_code,
                   major,
                   cohort,
                   course_id,
                   course_name,
                   version_id,
                   enrolled_at,
                   last_event_time,
                   last_active_date,
                   last_opened_lesson,
                   CASE
                       WHEN last_active_date IS NOT NULL THEN date_diff('day', last_active_date, ?::DATE)
                       ELSE date_diff('day', enrolled_date_vn, ?::DATE)
                   END::INTEGER AS days_inactive
            FROM v_enr_activity
            WHERE is_completed = FALSE
              AND date_diff('day', enrolled_date_vn, ?::DATE) >= 7
              AND (
                  last_active_date IS NULL
                  OR date_diff('day', last_active_date, ?::DATE) >= 7
              )
            ORDER BY days_inactive DESC, student_id;
            """,
            [report_date_obj, report_date_obj, report_date_obj, report_date_obj],
        )
        _write_parquet_atomic(t_need_support, gold_dir / "mart_need_support_students.parquet")

        # 4. agg_lesson_completion_funnel (M02 + M05 Observed Drop-off Point)
        t_funnel = _query_arrow(
            con,
            """
            WITH enrolled_by_ver AS (
                SELECT course_id, version_id, COUNT(*)::BIGINT AS enrolled_count
                FROM dim_enrollments
                GROUP BY 1, 2
            ),
            opened_by_les AS (
                SELECT lesson_id, COUNT(DISTINCT enrollment_id)::BIGINT AS opened_count
                FROM v_silver_active
                WHERE event_type = 'lesson_opened'
                GROUP BY 1
            ),
            completed_by_les AS (
                SELECT lesson_id, COUNT(DISTINCT enrollment_id)::BIGINT AS completed_count
                FROM v_silver_active
                WHERE event_type = 'lesson_completed'
                GROUP BY 1
            ),
            dropoff_by_les AS (
                SELECT last_opened_lesson AS lesson_id,
                       COUNT(*)::BIGINT AS drop_off_count
                FROM v_enr_activity
                WHERE is_completed = FALSE
                  AND last_active_date IS NOT NULL
                  AND date_diff('day', last_active_date, ?::DATE) >= 7
                  AND last_opened_lesson IS NOT NULL
                GROUP BY 1
            )
            SELECT l.course_id,
                   l.version_id,
                   l.lesson_id,
                   l.order_index,
                   l.content_type,
                   l.is_mandatory,
                   COALESCE(ebv.enrolled_count, 0)::BIGINT AS enrolled_count,
                   COALESCE(obl.opened_count, 0)::BIGINT AS opened_count,
                   COALESCE(cbl.completed_count, 0)::BIGINT AS completed_count,
                   ROUND(COALESCE(cbl.completed_count, 0) * 100.0 / NULLIF(COALESCE(ebv.enrolled_count, 0), 0), 2) AS completion_rate_pct,
                   COALESCE(dbl.drop_off_count, 0)::BIGINT AS drop_off_count
            FROM dim_lessons l
            LEFT JOIN enrolled_by_ver ebv ON ebv.course_id = l.course_id AND ebv.version_id = l.version_id
            LEFT JOIN opened_by_les obl ON obl.lesson_id = l.lesson_id
            LEFT JOIN completed_by_les cbl ON cbl.lesson_id = l.lesson_id
            LEFT JOIN dropoff_by_les dbl ON dbl.lesson_id = l.lesson_id
            ORDER BY l.course_id, l.version_id, l.order_index;
            """,
            [report_date_obj],
        )
        _write_parquet_atomic(t_funnel, gold_dir / "agg_lesson_completion_funnel.parquet")

        # 5. agg_question_statistics (M06)
        t_questions = _query_arrow(
            con,
            """
            WITH qa_latest AS (
                SELECT json_extract_string(payload_json, '$.attemptId') AS attempt_id,
                       json_extract_string(payload_json, '$.questionId') AS question_id,
                       student_id,
                       arg_max(CAST(json_extract(payload_json, '$.isCorrect') AS BOOLEAN), event_time) AS is_correct
                FROM v_silver_active
                WHERE event_type = 'question_answered'
                GROUP BY 1, 2, 3
            ),
            qa_agg AS (
                SELECT question_id,
                       COUNT(*)::BIGINT AS total_attempts,
                       COUNT(DISTINCT student_id)::BIGINT AS distinct_students,
                       SUM(CASE WHEN is_correct = FALSE THEN 1 ELSE 0 END)::BIGINT AS wrong_answers
                FROM qa_latest
                GROUP BY 1
            )
            SELECT q.question_id,
                   q.quiz_id,
                   q.lesson_id,
                   q.course_id,
                   q.version_id,
                   COALESCE(qa.total_attempts, 0)::BIGINT AS total_attempts,
                   COALESCE(qa.distinct_students, 0)::BIGINT AS distinct_students,
                   COALESCE(qa.wrong_answers, 0)::BIGINT AS wrong_answers,
                   ROUND(COALESCE(qa.wrong_answers, 0) * 100.0 / NULLIF(COALESCE(qa.total_attempts, 0), 0), 2) AS error_rate_pct
            FROM dim_questions q
            LEFT JOIN qa_agg qa ON qa.question_id = q.question_id
            ORDER BY error_rate_pct DESC NULLS LAST, q.question_id;
            """,
        )
        _write_parquet_atomic(t_questions, gold_dir / "agg_question_statistics.parquet")

        # 6. agg_video_engagement (Watch Time vs Content Coverage via exact interval union)
        cur = con.execute(
            """
            SELECT s.lesson_id,
                   s.course_id,
                   s.version_id,
                   s.student_id,
                   l.duration_seconds,
                   ROUND(SUM(CAST(json_extract(s.payload_json, '$.playedSeconds') AS DOUBLE)), 2) AS total_watch_seconds,
                   LIST(DISTINCT STRUCT_PACK(
                       s := CAST(json_extract(s.payload_json, '$.positionFromSeconds') AS DOUBLE),
                       e := CAST(json_extract(s.payload_json, '$.positionToSeconds') AS DOUBLE)
                   )) AS intervals
            FROM v_silver_active s
            JOIN dim_lessons l ON l.lesson_id = s.lesson_id
            WHERE s.event_type = 'video_progress'
              AND l.duration_seconds IS NOT NULL
              AND l.duration_seconds > 0
            GROUP BY 1, 2, 3, 4, 5
            ORDER BY 1, 4;
            """
        )
        vid_rows: list[dict[str, Any]] = []
        while True:
            batch = cur.fetchmany(5_000)
            if not batch:
                break
            for lid, cid, vid_ver, sid, dur, wt, ivs in batch:
                dur_f = float(dur)
                pairs = [(float(item["s"]), float(item["e"])) for item in ivs]
                cov_len = round(merge_intervals_length(pairs, dur_f), 2)
                cov_pct = round(min(100.0, (cov_len / dur_f) * 100.0), 2) if dur_f > 0 else None
                vid_rows.append({
                    "lesson_id": lid,
                    "course_id": cid,
                    "version_id": vid_ver,
                    "student_id": sid,
                    "duration_seconds": int(dur),
                    "total_watch_seconds": float(wt),
                    "covered_seconds": cov_len,
                    "content_coverage_pct": cov_pct,
                })

        vid_schema = pa.schema([
            ("lesson_id", pa.string()),
            ("course_id", pa.string()),
            ("version_id", pa.string()),
            ("student_id", pa.string()),
            ("duration_seconds", pa.int32()),
            ("total_watch_seconds", pa.float64()),
            ("covered_seconds", pa.float64()),
            ("content_coverage_pct", pa.float64()),
        ])
        vid_rows.sort(key=lambda r: (r["course_id"], r["lesson_id"], r["student_id"]))
        t_video = pa.table(
            {f.name: [r[f.name] for r in vid_rows] for f in vid_schema},
            schema=vid_schema,
        )
        _write_parquet_atomic(t_video, gold_dir / "agg_video_engagement.parquet")

        # 6b. agg_video_segment_heatmap (10 decile segments per video lesson for replay timeline)
        t_video_segments = _query_arrow(
            con,
            """
            WITH buckets AS (
                SELECT UNNEST(GENERATE_SERIES(0, 9)) AS segment_index
            ),
            vp AS (
                SELECT s.lesson_id,
                       s.course_id,
                       s.version_id,
                       s.student_id,
                       l.duration_seconds::DOUBLE AS dur,
                       CAST(json_extract(s.payload_json, '$.positionFromSeconds') AS DOUBLE) AS pf,
                       CAST(json_extract(s.payload_json, '$.positionToSeconds') AS DOUBLE) AS pt
                FROM v_silver_active s
                JOIN dim_lessons l ON l.lesson_id = s.lesson_id
                WHERE s.event_type = 'video_progress' AND l.duration_seconds > 0
            )
            SELECT vp.lesson_id,
                   vp.course_id,
                   vp.version_id,
                   b.segment_index::INTEGER AS segment_index,
                   ROUND(b.segment_index * vp.dur / 10.0, 1) AS start_sec,
                   ROUND((b.segment_index + 1) * vp.dur / 10.0, 1) AS end_sec,
                   COUNT(*)::BIGINT AS segment_hits,
                   COUNT(DISTINCT vp.student_id)::BIGINT AS distinct_students
            FROM vp
            JOIN buckets b
              ON vp.pf < ((b.segment_index + 1) * vp.dur / 10.0)
             AND vp.pt > (b.segment_index * vp.dur / 10.0)
            GROUP BY 1, 2, 3, 4, 5, 6
            ORDER BY 1, 4;
            """,
        )
        _write_parquet_atomic(t_video_segments, gold_dir / "agg_video_segment_heatmap.parquet")

        # 7. agg_school_grade_department (breakdown by Grade / Department / Course / Version)
        t_school_breakdown = _query_arrow(
            con,
            """
            WITH ev_by_enr AS (
                SELECT enrollment_id, COUNT(*)::BIGINT AS ev_cnt
                FROM v_silver_active
                GROUP BY 1
            )
            SELECT CASE
                       WHEN st.class_code LIKE '10%' THEN 'Khối 10'
                       WHEN st.class_code LIKE '11%' THEN 'Khối 11'
                       WHEN st.class_code LIKE '12%' THEN 'Khối 12'
                       WHEN st.class_code IS NULL AND RIGHT(c.course_id, 2) = '10' THEN 'Khối 10'
                       WHEN st.class_code IS NULL AND RIGHT(c.course_id, 2) = '11' THEN 'Khối 11'
                       WHEN st.class_code IS NULL AND RIGHT(c.course_id, 2) = '12' THEN 'Khối 12'
                       ELSE 'Khác'
                   END AS grade_label,
                   c.department,
                   c.course_id,
                   c.course_name,
                   COALESCE(cv.version_id, fc.version_id, 'v1') AS version_id,
                   COUNT(DISTINCT fc.enrollment_id)::BIGINT AS enrolled_count,
                   SUM(CASE WHEN fc.completed_at IS NOT NULL THEN 1 ELSE 0 END)::BIGINT AS completed_count,
                   ROUND(
                       SUM(CASE WHEN fc.completed_at IS NOT NULL THEN 1 ELSE 0 END) * 100.0
                       / NULLIF(COUNT(DISTINCT fc.enrollment_id), 0),
                       2
                   ) AS completion_rate_pct,
                   COALESCE(SUM(eb.ev_cnt), 0)::BIGINT AS total_events
            FROM dim_courses c
            LEFT JOIN dim_course_versions cv ON cv.course_id = c.course_id
            LEFT JOIN v_fact_completion fc
              ON fc.course_id = c.course_id
             AND (cv.version_id IS NULL OR fc.version_id = cv.version_id)
            LEFT JOIN dim_students st ON st.student_id = fc.student_id
            LEFT JOIN ev_by_enr eb ON eb.enrollment_id = fc.enrollment_id
            GROUP BY 1, 2, 3, 4, 5
            ORDER BY 1, 2, 3, 5;
            """,
        )
        _write_parquet_atomic(t_school_breakdown, gold_dir / "agg_school_grade_department.parquet")

        distinct_active_window = int(
            con.execute("SELECT COUNT(DISTINCT student_id)::BIGINT FROM v_silver_active;").fetchone()[0] or 0
        )
        pending_events, pending_dates = _compute_pending_backfill(con, has_parquet)
        watermark_safe_date = (report_date_obj - timedelta(days=7)).isoformat()
        reconcile_start = (report_date_obj - timedelta(days=6)).isoformat()
        meta = {
            "report_date_local": report_date_obj.isoformat(),
            "timezone": "Asia/Ho_Chi_Minh",
            "watermark_safe_date": watermark_safe_date,
            "reconciliation_window": {
                "start_date": reconcile_start,
                "end_date": report_date_obj.isoformat(),
                "window_days": 7,
            },
            "distinct_active_students_window": distinct_active_window,
            "pending_backfill_events": pending_events,
            "pending_backfill_dates": pending_dates,
            "built_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tables": {
                "agg_daily_course_activity": t_daily_course.num_rows,
                "agg_daily_school_activity": t_daily_school.num_rows,
                "agg_lesson_completion_funnel": t_funnel.num_rows,
                "agg_video_engagement": t_video.num_rows,
                "agg_video_segment_heatmap": t_video_segments.num_rows,
                "agg_question_statistics": t_questions.num_rows,
                "mart_need_support_students": t_need_support.num_rows,
                "fact_enrollment_completion": t_fact_completion.num_rows,
                "agg_school_grade_department": t_school_breakdown.num_rows,
            },
        }
        meta_path = gold_dir / "gold_metadata.json"
        meta_tmp = gold_dir / ".tmp-gold_metadata.json"
        meta_tmp.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(meta_tmp, meta_path)
        return meta
    finally:
        con.close()


def refresh_pending_backfill_metadata(
    *,
    clean_dir: Path = DEFAULT_CLEAN_DIR,
    gold_dir: Path = DEFAULT_GOLD_DIR,
    lock_dir: Path | None = None,
    max_memory: str = "8GB",
) -> dict[str, Any]:
    """Update only pending_backfill counters in gold_metadata.json without touching Gold metrics."""
    meta_path = gold_dir / "gold_metadata.json"
    if not meta_path.exists():
        return {}
    eff_lock_dir = lock_dir or (clean_dir.parent / "locks")

    with acquire_resource_lock(eff_lock_dir, "gold_update"):
        parquet_files = list(clean_dir.glob("**/part-*.parquet")) if clean_dir.exists() else []
        con = open_duckdb(":memory:", temp_fallback=gold_dir, max_memory=max_memory)
        try:
            if parquet_files:
                silver_glob = (clean_dir / "**" / "part-*.parquet").as_posix().replace("'", "''")
                con.execute(
                    f"CREATE OR REPLACE TEMP VIEW v_silver_raw AS SELECT * FROM read_parquet('{silver_glob}', hive_partitioning=true);"
                )
            pending_events, pending_dates = _compute_pending_backfill(con, len(parquet_files) > 0)
        finally:
            con.close()

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["pending_backfill_events"] = pending_events
        meta["pending_backfill_dates"] = pending_dates
        meta_tmp = gold_dir / ".tmp-gold_metadata.json"
        meta_tmp.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(meta_tmp, meta_path)
        return meta


def refresh_gold_for_dates(
    *,
    affected_dates: Iterable[str | date],
    ref_dir: Path = DEFAULT_REF_DIR,
    clean_dir: Path = DEFAULT_CLEAN_DIR,
    gold_dir: Path = DEFAULT_GOLD_DIR,
    lock_dir: Path | None = None,
    report_date_local: str | None = None,
    max_memory: str = "8GB",
) -> dict[str, Any]:
    """Incrementally recompute Gold daily partitions + cumulative marts under FileLock protection."""
    normalized_dates = sorted({d.isoformat() if isinstance(d, date) else str(d) for d in affected_dates if str(d).strip()})
    eff_lock_dir = lock_dir or (clean_dir.parent / "locks")
    if not normalized_dates:
        return refresh_pending_backfill_metadata(
            clean_dir=clean_dir,
            gold_dir=gold_dir,
            lock_dir=eff_lock_dir,
            max_memory=max_memory,
        )

    with acquire_partition_locks(eff_lock_dir, normalized_dates):
        with acquire_resource_lock(eff_lock_dir, "gold_update"):
            return _build_gold_impl(
                ref_dir=ref_dir,
                clean_dir=clean_dir,
                gold_dir=gold_dir,
                report_date_local=report_date_local,
                incremental_dates=normalized_dates,
                max_memory=max_memory,
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Gold Parquet Data Marts using DuckDB.")
    parser.add_argument("--ref-dir", type=Path, default=DEFAULT_REF_DIR)
    parser.add_argument("--clean-dir", type=Path, default=DEFAULT_CLEAN_DIR)
    parser.add_argument("--gold-dir", type=Path, default=DEFAULT_GOLD_DIR)
    parser.add_argument("--report-date", type=str, default=None)
    args = parser.parse_args()

    res = build_gold_marts(
        ref_dir=args.ref_dir,
        clean_dir=args.clean_dir,
        gold_dir=args.gold_dir,
        report_date_local=args.report_date,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
