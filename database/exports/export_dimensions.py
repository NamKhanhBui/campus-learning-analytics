"""Export 6 PII-free reference dimension Parquet files to data/reference/."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

import asyncpg
import pyarrow as pa
import pyarrow.parquet as pq

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_REF_DIR = ROOT_DIR / "data" / "reference"

PII_FORBIDDEN_COLUMNS = {"email", "full_name", "password_hash"}


def get_dsn() -> str:
    raw = os.getenv(
        "DATABASE_URL",
        "postgresql://cla_user:cla_secret_2026@localhost:5432/campus_lms",
    )
    return raw.replace("postgresql+asyncpg://", "postgresql://")


def _write_parquet_atomic(table: pa.Table, target_path: Path) -> None:
    forbidden = set(table.column_names) & PII_FORBIDDEN_COLUMNS
    if forbidden:
        raise ValueError(f"PII columns detected in dimension export {target_path.name}: {forbidden}")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp_path, compression="snappy")
    os.replace(tmp_path, target_path)


def write_dimension_tables(rows_by_table: dict[str, list[dict[str, Any]]], output_dir: Path = DEFAULT_REF_DIR) -> dict[str, int]:
    """Serialize pre-fetched PII-free dimension rows into 6 Parquet files atomically."""
    schemas: dict[str, pa.Schema] = {
        "dim_students": pa.schema([
            ("student_id", pa.string()),
            ("class_code", pa.string()),
            ("major", pa.string()),
            ("cohort", pa.string()),
            ("created_at", pa.string()),
        ]),
        "dim_courses": pa.schema([
            ("course_id", pa.string()),
            ("course_name", pa.string()),
            ("department", pa.string()),
            ("instructor_id", pa.string()),
            ("is_published", pa.bool_()),
            ("created_at", pa.string()),
        ]),
        "dim_course_versions": pa.schema([
            ("course_id", pa.string()),
            ("version_id", pa.string()),
            ("version_label", pa.string()),
            ("effective_from", pa.string()),
            ("is_active", pa.bool_()),
        ]),
        "dim_lessons": pa.schema([
            ("lesson_id", pa.string()),
            ("course_id", pa.string()),
            ("version_id", pa.string()),
            ("order_index", pa.int32()),
            ("content_type", pa.string()),
            ("is_mandatory", pa.bool_()),
            ("video_id", pa.string()),
            ("duration_seconds", pa.int32()),
        ]),
        "dim_enrollments": pa.schema([
            ("enrollment_id", pa.string()),
            ("student_id", pa.string()),
            ("course_id", pa.string()),
            ("version_id", pa.string()),
            ("enrolled_at", pa.string()),
            ("status", pa.string()),
        ]),
        "dim_questions": pa.schema([
            ("question_id", pa.string()),
            ("quiz_id", pa.string()),
            ("lesson_id", pa.string()),
            ("course_id", pa.string()),
            ("version_id", pa.string()),
            ("question_type", pa.string()),
            ("order_index", pa.int32()),
        ]),
    }

    counts: dict[str, int] = {}
    for name, schema in schemas.items():
        records = rows_by_table.get(name, [])
        for rec in records:
            leaked = set(rec.keys()) & PII_FORBIDDEN_COLUMNS
            if leaked:
                raise ValueError(f"PII columns detected in dimension input {name}: {sorted(leaked)}")
        columns = {field.name: [r.get(field.name) for r in records] for field in schema}
        table = pa.table(columns, schema=schema)
        _write_parquet_atomic(table, output_dir / f"{name}.parquet")
        counts[name] = len(records)
    return counts


async def export_dimensions_pg(dsn: str | None = None, output_dir: Path = DEFAULT_REF_DIR) -> dict[str, int]:
    """Fetch 6 dimension datasets from PostgreSQL (strictly PII-free) and write Parquet."""
    conn = await asyncpg.connect(dsn or get_dsn())
    try:
        students = await conn.fetch(
            """
            SELECT sp.student_code AS student_id,
                   sp.class_name AS class_code,
                   sp.major,
                   sp.cohort,
                   to_char(u.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS created_at
            FROM student_profiles sp
            JOIN users u ON u.user_id = sp.user_id
            ORDER BY sp.student_code;
            """
        )
        courses = await conn.fetch(
            """
            SELECT course_id,
                   course_name,
                   department,
                   instructor_id::text AS instructor_id,
                   is_published,
                   to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS created_at
            FROM courses
            ORDER BY course_id;
            """
        )
        versions = await conn.fetch(
            """
            SELECT course_id,
                   course_version_id AS version_id,
                   version_label,
                   effective_from::text AS effective_from,
                   is_active
            FROM course_versions
            ORDER BY course_id, course_version_id;
            """
        )
        lessons = await conn.fetch(
            """
            SELECT l.lesson_id,
                   cv.course_id,
                   cv.course_version_id AS version_id,
                   ROW_NUMBER() OVER (
                       PARTITION BY m.course_version_id
                       ORDER BY m.order_index, l.order_index
                   )::int AS order_index,
                   l.lesson_type AS content_type,
                   l.is_mandatory,
                   va.video_id,
                   va.duration_seconds
            FROM lessons l
            JOIN modules m ON m.module_id = l.module_id
            JOIN course_versions cv ON cv.course_version_id = m.course_version_id
            LEFT JOIN video_assets va ON va.lesson_id = l.lesson_id
            ORDER BY cv.course_id, cv.course_version_id, order_index;
            """
        )
        enrollments = await conn.fetch(
            """
            SELECT e.enrollment_id,
                   COALESCE(sp.student_code, e.student_id::text) AS student_id,
                   e.course_id,
                   e.course_version_id AS version_id,
                   to_char(e.enrolled_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS enrolled_at,
                   e.status
            FROM enrollments e
            LEFT JOIN student_profiles sp ON sp.user_id = e.student_id
            ORDER BY e.enrollment_id;
            """
        )
        questions = await conn.fetch(
            """
            SELECT q.question_id,
                   q.quiz_id,
                   qz.lesson_id,
                   cv.course_id,
                   cv.course_version_id AS version_id,
                   q.question_type,
                   q.order_index
            FROM questions q
            JOIN quizzes qz ON qz.quiz_id = q.quiz_id
            JOIN lessons l ON l.lesson_id = qz.lesson_id
            JOIN modules m ON m.module_id = l.module_id
            JOIN course_versions cv ON cv.course_version_id = m.course_version_id
            ORDER BY q.question_id;
            """
        )

        rows_by_table = {
            "dim_students": [dict(r) for r in students],
            "dim_courses": [dict(r) for r in courses],
            "dim_course_versions": [dict(r) for r in versions],
            "dim_lessons": [dict(r) for r in lessons],
            "dim_enrollments": [dict(r) for r in enrollments],
            "dim_questions": [dict(r) for r in questions],
        }
        return write_dimension_tables(rows_by_table, output_dir=output_dir)
    finally:
        await conn.close()


if __name__ == "__main__":
    result = asyncio.run(export_dimensions_pg())
    print(f"Exported dimensions to {DEFAULT_REF_DIR}: {result}")
