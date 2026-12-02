"""Analytics reporting endpoints (Screens 1-4) served from Gold Parquet + DuckDB."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import AnalyticsUser, assert_course_access, require_reporting_access
from app.db.duckdb_client import duckdb_connection, get_data_paths, pq_sql, read_watermark_metadata

router = APIRouter(tags=["Analytics Reporting"])


def _in_clause(col: str, allowed_courses: list[str] | None) -> tuple[str, list[Any]]:
    if allowed_courses is None:
        return "1=1", []
    if not allowed_courses:
        return "1=0", []
    placeholders = ", ".join(["?"] * len(allowed_courses))
    return f"{col} IN ({placeholders})", list(allowed_courses)


@router.get("/watermark")
def get_watermark(_: AnalyticsUser = Depends(require_reporting_access)) -> dict[str, Any]:
    return read_watermark_metadata()


@router.get("/overview")
def get_school_overview(
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    course_id: str | None = Query(default=None),
    user: AnalyticsUser = Depends(require_reporting_access),
) -> dict[str, Any]:
    allowed = assert_course_access(user, course_id)
    paths = get_data_paths()
    gold = paths["aggregated"]
    clean = paths["clean"]
    watermark = read_watermark_metadata()

    if not (gold / "fact_enrollment_completion.parquet").exists():
        raise HTTPException(status_code=503, detail="Gold Data Marts chưa được khởi tạo")

    fact_comp = pq_sql(gold / "fact_enrollment_completion.parquet")
    daily_school = pq_sql(gold / "agg_daily_school_activity.parquet")
    daily_course = pq_sql(gold / "agg_daily_course_activity.parquet")
    need_support = pq_sql(gold / "mart_need_support_students.parquet")
    breakdown_pq = pq_sql(gold / "agg_school_grade_department.parquet")

    where_c, params_c = _in_clause("course_id", allowed)
    as_of = end_date or watermark.get("report_date_local")

    with duckdb_connection() as con:
        # M04 Completion Rate @ T from fact_enrollment_completion
        comp_params: list[Any] = []
        if as_of:
            comp_sql = f"""
                SELECT COUNT(CASE WHEN CAST(timezone('Asia/Ho_Chi_Minh', enrolled_at) AS DATE) <= ?::DATE THEN 1 END)::BIGINT AS total_enr,
                       SUM(CASE WHEN completed_at IS NOT NULL AND CAST(timezone('Asia/Ho_Chi_Minh', completed_at) AS DATE) <= ?::DATE THEN 1 ELSE 0 END)::BIGINT AS done_enr
                FROM read_parquet('{fact_comp}')
                WHERE {where_c};
            """
            comp_params = [as_of, as_of, *params_c]
        else:
            comp_sql = f"""
                SELECT COUNT(*)::BIGINT AS total_enr,
                       SUM(CASE WHEN completed_at IS NOT NULL THEN 1 ELSE 0 END)::BIGINT AS done_enr
                FROM read_parquet('{fact_comp}')
                WHERE {where_c};
            """
            comp_params = list(params_c)

        total_enr, done_enr = con.execute(comp_sql, comp_params).fetchone()
        completion_rate = round((done_enr * 100.0) / total_enr, 2) if total_enr and total_enr > 0 else None

        support_cnt = con.execute(
            f"SELECT COUNT(*)::BIGINT FROM read_parquet('{need_support}') WHERE {where_c};",
            params_c,
        ).fetchone()[0]

        # Non-additive distinct active students across selected range (NEVER sum daily DAU!)
        silver_files = list(clean.glob("**/*.parquet")) if clean.exists() else []
        if (
            allowed is None
            and not start_date
            and not end_date
            and watermark.get("distinct_active_students_window") is not None
        ):
            distinct_active = int(watermark["distinct_active_students_window"])
        elif silver_files:
            silver_glob = pq_sql(clean / "**" / "*.parquet")
            date_conds = ["requires_backfill = FALSE"]
            silver_params: list[Any] = []
            if start_date:
                date_conds.append("event_date >= ?::DATE")
                silver_params.append(start_date)
            if end_date:
                date_conds.append("event_date <= ?::DATE")
                silver_params.append(end_date)
            date_conds.append(where_c)
            silver_params.extend(params_c)
            distinct_active = con.execute(
                f"SELECT COUNT(DISTINCT student_id)::BIGINT FROM read_parquet('{silver_glob}', hive_partitioning=true) WHERE {' AND '.join(date_conds)};",
                silver_params,
            ).fetchone()[0]
        else:
            distinct_active = 0

        # DAU Trend: fast pre-aggregated Gold when unfiltered school-wide; Silver scoped when instructor/filtered
        trend_conds = ["1=1"]
        trend_params: list[Any] = []
        if start_date:
            trend_conds.append("event_date >= ?::DATE")
            trend_params.append(start_date)
        if end_date:
            trend_conds.append("event_date <= ?::DATE")
            trend_params.append(end_date)

        if allowed is None:
            trend_rows = con.execute(
                f"""
                SELECT strftime(event_date, '%Y-%m-%d') AS event_date, dau_count, total_events
                FROM read_parquet('{daily_school}')
                WHERE {' AND '.join(trend_conds)}
                ORDER BY 1;
                """,
                trend_params,
            ).fetchall()
        elif len(allowed) == 1:
            trend_rows = con.execute(
                f"""
                SELECT strftime(event_date, '%Y-%m-%d') AS event_date, dau_count, total_events
                FROM read_parquet('{daily_course}')
                WHERE {' AND '.join(trend_conds)} AND course_id = ?
                ORDER BY 1;
                """,
                [*trend_params, allowed[0]],
            ).fetchall()
        elif silver_files:
            trend_rows = con.execute(
                f"""
                SELECT strftime(event_date, '%Y-%m-%d') AS event_date,
                       COUNT(DISTINCT student_id)::BIGINT AS dau_count,
                       COUNT(*)::BIGINT AS total_events
                FROM read_parquet('{pq_sql(clean / "**" / "*.parquet")}', hive_partitioning=true)
                WHERE requires_backfill = FALSE AND {' AND '.join(trend_conds)} AND {where_c}
                GROUP BY 1
                ORDER BY 1;
                """,
                [*trend_params, *params_c],
            ).fetchall()
        else:
            trend_rows = []

        breakdown_rows = con.execute(
            f"""
            SELECT grade_label, department, course_id, course_name, version_id,
                   enrolled_count, completed_count, completion_rate_pct, total_events
            FROM read_parquet('{breakdown_pq}')
            WHERE {where_c}
            ORDER BY grade_label, department, course_id;
            """,
            params_c,
        ).fetchall()

    return {
        "watermark": watermark,
        "kpis": {
            "total_enrollments": int(total_enr or 0),
            "completed_enrollments": int(done_enr or 0),
            "completion_rate_pct": completion_rate,
            "distinct_active_students": int(distinct_active or 0),
            "need_support_count": int(support_cnt or 0),
        },
        "dau_trend": [
            {"event_date": r[0], "dau_count": int(r[1]), "total_events": int(r[2])}
            for r in trend_rows
        ],
        "breakdown": [
            {
                "grade_label": r[0],
                "department": r[1],
                "course_id": r[2],
                "course_name": r[3],
                "version_id": r[4],
                "enrolled_count": int(r[5]),
                "completed_count": int(r[6]),
                "completion_rate_pct": float(r[7]) if r[7] is not None else None,
                "total_events": int(r[8]),
            }
            for r in breakdown_rows
        ],
    }


@router.get("/courses/filters")
def get_course_filters(
    user: AnalyticsUser = Depends(require_reporting_access),
) -> list[dict[str, Any]]:
    allowed = assert_course_access(user, None)
    paths = get_data_paths()
    courses_pq = pq_sql(paths["reference"] / "dim_courses.parquet")
    vers_pq = pq_sql(paths["reference"] / "dim_course_versions.parquet")
    where_c, params_c = _in_clause("c.course_id", allowed)

    with duckdb_connection() as con:
        rows = con.execute(
            f"""
            SELECT c.course_id, c.course_name, c.department, v.version_id, v.version_label
            FROM read_parquet('{courses_pq}') c
            JOIN read_parquet('{vers_pq}') v ON v.course_id = c.course_id
            WHERE {where_c}
            ORDER BY c.course_id, v.version_id;
            """,
            params_c,
        ).fetchall()

    grouped: dict[str, dict[str, Any]] = {}
    for cid, cname, dept, vid, vlabel in rows:
        entry = grouped.setdefault(
            cid,
            {"course_id": cid, "course_name": cname, "department": dept, "versions": []},
        )
        entry["versions"].append({"version_id": vid, "version_label": vlabel})
    return list(grouped.values())


@router.get("/courses/{course_id}/overview")
def get_course_overview(
    course_id: str,
    version_id: str | None = None,
    as_of_date: str | None = None,
    user: AnalyticsUser = Depends(require_reporting_access),
) -> dict[str, Any]:
    assert_course_access(user, course_id)
    paths = get_data_paths()
    gold = paths["aggregated"]
    fact_comp = pq_sql(gold / "fact_enrollment_completion.parquet")
    watermark = read_watermark_metadata()
    target_date = as_of_date or watermark.get("report_date_local")

    conds = ["course_id = ?"]
    params: list[Any] = [course_id]
    if version_id:
        conds.append("version_id = ?")
        params.append(version_id)

    with duckdb_connection() as con:
        if target_date:
            row = con.execute(
                f"""
                SELECT COUNT(CASE WHEN CAST(timezone('Asia/Ho_Chi_Minh', enrolled_at) AS DATE) <= ?::DATE THEN 1 END)::BIGINT,
                       SUM(CASE WHEN completed_at IS NOT NULL AND CAST(timezone('Asia/Ho_Chi_Minh', completed_at) AS DATE) <= ?::DATE THEN 1 ELSE 0 END)::BIGINT
                FROM read_parquet('{fact_comp}')
                WHERE {' AND '.join(conds)};
                """,
                [target_date, target_date, *params],
            ).fetchone()
        else:
            row = con.execute(
                f"""
                SELECT COUNT(*)::BIGINT,
                       SUM(CASE WHEN completed_at IS NOT NULL THEN 1 ELSE 0 END)::BIGINT
                FROM read_parquet('{fact_comp}')
                WHERE {' AND '.join(conds)};
                """,
                params,
            ).fetchone()

    total_enr, done_enr = int(row[0] or 0), int(row[1] or 0)
    rate = round((done_enr * 100.0) / total_enr, 2) if total_enr > 0 else None
    return {
        "course_id": course_id,
        "version_id": version_id,
        "as_of_date": target_date,
        "total_enrollments": total_enr,
        "completed_enrollments": done_enr,
        "completion_rate_pct": rate,
    }


@router.get("/courses/{course_id}/funnel")
def get_course_funnel(
    course_id: str,
    version_id: str | None = None,
    user: AnalyticsUser = Depends(require_reporting_access),
) -> dict[str, Any]:
    assert_course_access(user, course_id)
    gold = get_data_paths()["aggregated"]
    funnel_pq = pq_sql(gold / "agg_lesson_completion_funnel.parquet")

    conds = ["course_id = ?"]
    params: list[Any] = [course_id]
    if version_id:
        conds.append("version_id = ?")
        params.append(version_id)

    with duckdb_connection() as con:
        rows = con.execute(
            f"""
            SELECT course_id, version_id, lesson_id, order_index, content_type, is_mandatory,
                   enrolled_count, opened_count, completed_count, completion_rate_pct, drop_off_count
            FROM read_parquet('{funnel_pq}')
            WHERE {' AND '.join(conds)}
            ORDER BY version_id, order_index;
            """,
            params,
        ).fetchall()

    items = [
        {
            "course_id": r[0],
            "version_id": r[1],
            "lesson_id": r[2],
            "order_index": int(r[3]),
            "content_type": r[4],
            "is_mandatory": bool(r[5]),
            "enrolled_count": int(r[6]),
            "opened_count": int(r[7]),
            "completed_count": int(r[8]),
            "completion_rate_pct": float(r[9]) if r[9] is not None else None,
            "drop_off_count": int(r[10]),
        }
        for r in rows
    ]
    return {"course_id": course_id, "version_id": version_id, "items": items}


@router.get("/courses/{course_id}/at-risk")
def get_course_at_risk(
    course_id: str,
    version_id: str | None = None,
    user: AnalyticsUser = Depends(require_reporting_access),
) -> dict[str, Any]:
    assert_course_access(user, course_id)
    gold = get_data_paths()["aggregated"]
    mart_pq = pq_sql(gold / "mart_need_support_students.parquet")

    conds = ["course_id = ?"]
    params: list[Any] = [course_id]
    if version_id:
        conds.append("version_id = ?")
        params.append(version_id)

    with duckdb_connection() as con:
        rows = con.execute(
            f"""
            SELECT enrollment_id, student_id, class_code, major, cohort,
                   course_id, version_id,
                   strftime(last_active_date, '%Y-%m-%d') AS last_active_date,
                   last_opened_lesson, days_inactive
            FROM read_parquet('{mart_pq}')
            WHERE {' AND '.join(conds)}
            ORDER BY days_inactive DESC, student_id;
            """,
            params,
        ).fetchall()

    return {
        "course_id": course_id,
        "items": [
            {
                "enrollment_id": r[0],
                "student_id": r[1],
                "class_code": r[2],
                "major": r[3],
                "cohort": r[4],
                "course_id": r[5],
                "version_id": r[6],
                "last_active_date": r[7],
                "last_opened_lesson": r[8],
                "days_inactive": int(r[9]),
            }
            for r in rows
        ],
    }


@router.get("/videos/engagement")
def get_video_engagement(
    course_id: str | None = None,
    lesson_id: str | None = None,
    user: AnalyticsUser = Depends(require_reporting_access),
) -> dict[str, Any]:
    allowed = assert_course_access(user, course_id)
    gold = get_data_paths()["aggregated"]
    vid_pq = pq_sql(gold / "agg_video_engagement.parquet")
    seg_pq = pq_sql(gold / "agg_video_segment_heatmap.parquet")

    where_c, params_c = _in_clause("course_id", allowed)
    conds = [where_c]
    params = list(params_c)
    if lesson_id:
        conds.append("lesson_id = ?")
        params.append(lesson_id)

    with duckdb_connection() as con:
        summary_rows = con.execute(
            f"""
            SELECT lesson_id, course_id, version_id, duration_seconds,
                   COUNT(DISTINCT student_id)::BIGINT AS viewer_count,
                   ROUND(AVG(total_watch_seconds), 2) AS avg_watch_seconds,
                   ROUND(AVG(content_coverage_pct), 2) AS avg_coverage_pct,
                   ROUND(MAX(content_coverage_pct), 2) AS max_coverage_pct
            FROM read_parquet('{vid_pq}')
            WHERE {' AND '.join(conds)}
            GROUP BY 1, 2, 3, 4
            ORDER BY course_id, lesson_id;
            """,
            params,
        ).fetchall()

        segment_rows = con.execute(
            f"""
            SELECT lesson_id, course_id, segment_index, start_sec, end_sec, segment_hits, distinct_students
            FROM read_parquet('{seg_pq}')
            WHERE {' AND '.join(conds)}
            ORDER BY lesson_id, segment_index;
            """,
            params,
        ).fetchall()

    return {
        "lessons": [
            {
                "lesson_id": r[0],
                "course_id": r[1],
                "version_id": r[2],
                "duration_seconds": int(r[3]),
                "viewer_count": int(r[4]),
                "avg_watch_seconds": float(r[5]) if r[5] is not None else None,
                "avg_coverage_pct": float(r[6]) if r[6] is not None else None,
                "max_coverage_pct": float(r[7]) if r[7] is not None else None,
            }
            for r in summary_rows
        ],
        "segments": [
            {
                "lesson_id": r[0],
                "course_id": r[1],
                "segment_index": int(r[2]),
                "start_sec": float(r[3]),
                "end_sec": float(r[4]),
                "segment_hits": int(r[5]),
                "distinct_students": int(r[6]),
            }
            for r in segment_rows
        ],
    }


@router.get("/questions/statistics")
def get_question_statistics(
    course_id: str | None = None,
    user: AnalyticsUser = Depends(require_reporting_access),
) -> dict[str, Any]:
    allowed = assert_course_access(user, course_id)
    gold = get_data_paths()["aggregated"]
    q_pq = pq_sql(gold / "agg_question_statistics.parquet")
    where_c, params_c = _in_clause("course_id", allowed)

    with duckdb_connection() as con:
        rows = con.execute(
            f"""
            SELECT question_id, quiz_id, lesson_id, course_id, version_id,
                   total_attempts, distinct_students, wrong_answers, error_rate_pct
            FROM read_parquet('{q_pq}')
            WHERE {where_c}
            ORDER BY error_rate_pct DESC NULLS LAST, total_attempts DESC, question_id;
            """,
            params_c,
        ).fetchall()

    return {
        "items": [
            {
                "question_id": r[0],
                "quiz_id": r[1],
                "lesson_id": r[2],
                "course_id": r[3],
                "version_id": r[4],
                "total_attempts": int(r[5]),
                "distinct_students": int(r[6]),
                "wrong_answers": int(r[7]),
                "error_rate_pct": float(r[8]) if r[8] is not None else None,
                "is_small_sample": int(r[5]) < 30,
            }
            for r in rows
        ]
    }
