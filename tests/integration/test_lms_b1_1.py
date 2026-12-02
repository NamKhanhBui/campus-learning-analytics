"""Integration tests for Phase B1.1 (LMS API, Outbox Pattern, Argon2id/JWT/RBAC, Parquet PII & Bronze Export)."""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps" / "lms-api"))
sys.path.insert(0, str(ROOT_DIR))

from app.core.security import hash_password, verify_password  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.lms import (  # noqa: E402
    AttemptAnswer,
    LessonProgress,
    QuizAttempt,
    Role,
    StudentProfile,
    TelemetryEvent,
    User,
    UserRole,
)
from app.services.outbox import add_outbox_event  # noqa: E402
from database.exports.export_dimensions import PII_FORBIDDEN_COLUMNS, write_dimension_tables  # noqa: E402
from database.exports.export_outbox import write_bronze_batch_atomic  # noqa: E402


@pytest_asyncio.fixture()
async def test_session_factory(tmp_path: Path):
    """Provide an isolated async DB (uses TEST_DATABASE_URL if set, else temp SQLite)."""
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if test_db_url:
        engine = create_async_engine(test_db_url, echo=False)
    else:
        db_file = tmp_path / "test_lms.sqlite"
        engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    # Seed the 5 canonical roles + 4 test users (admin, instructor, student, data_ops)
    async with factory() as session:
        for role_id in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=role_id, description=role_id))

        admin_id = uuid.uuid4()
        inst_id = uuid.uuid4()
        stu_id = uuid.uuid4()
        ops_id = uuid.uuid4()

        session.add_all([
            User(user_id=admin_id, email="quantri@thpt.edu.vn", password_hash=hash_password("QuanTri@2026"), full_name="Nguyễn Hoàng Long"),
            User(user_id=inst_id, email="giaovien@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="Trần Đức Minh"),
            User(user_id=stu_id, email="hocsinh@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Lê Minh Anh"),
            User(user_id=ops_id, email="dataops@thpt.edu.vn", password_hash=hash_password("DataOps@2026"), full_name="Phạm Quang Huy"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=admin_id, role_id="admin"),
            UserRole(user_id=inst_id, role_id="instructor"),
            UserRole(user_id=stu_id, role_id="student"),
            UserRole(user_id=ops_id, role_id="data_ops"),
            StudentProfile(
                user_id=stu_id,
                student_code="HS26-12A1-001",
                cohort="K2024",
                major="Tự nhiên (Lý-Hóa-Sinh-Tin)",
                class_name="12A1",
            ),
        ])
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield factory, {"admin_id": admin_id, "inst_id": inst_id, "stu_id": stu_id}
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


def test_ddl_contracts_and_no_timestamp_check_constraint() -> None:
    ddl_001 = (ROOT_DIR / "database" / "ddl" / "001_initial_schema.sql").read_text(encoding="utf-8")
    ddl_002 = (ROOT_DIR / "database" / "ddl" / "002_spec_amendments.sql").read_text(encoding="utf-8")
    combined_no_comments = re.sub(r"--[^\n]*", "", ddl_001 + "\n" + ddl_002)

    # Must NOT have DB-level CHECK (event_timestamp <= created_at)
    assert "event_timestamp <= created_at" not in combined_no_comments
    # Must include all 5 roles and spec amendments
    for role in ("'student'", "'instructor'", "'analyst'", "'data_ops'", "'admin'"):
        assert role in combined_no_comments
    assert "lesson_id" in ddl_002
    assert "schema_version" in ddl_002
    assert "is_active" in ddl_002
    assert "max_score" in ddl_002


def test_argon2id_hashing_and_verification() -> None:
    hashed = hash_password("MatKhauTHPT@2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("MatKhauTHPT@2026", hashed) is True
    assert verify_password("SaiMatKhau", hashed) is False


def test_pii_guard_rejects_forbidden_columns(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="PII columns detected"):
        write_dimension_tables(
            {"dim_students": [{"student_id": "HS26-12A1-001", "email": "leak@thpt.edu.vn"}]},
            output_dir=tmp_path,
        )


@pytest.mark.asyncio
async def test_jwt_rbac_outbox_and_exports(test_session_factory, tmp_path: Path) -> None:
    factory, ids = test_session_factory
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Login as instructor, student, data_ops
        inst_login = await client.post("/api/v1/auth/login", json={"email": "giaovien@thpt.edu.vn", "password": "GiaoVien@2026"})
        assert inst_login.status_code == 200
        inst_headers = {"Authorization": f"Bearer {inst_login.json()['access_token']}"}

        stu_login = await client.post("/api/v1/auth/login", json={"email": "hocsinh@hs.thpt.edu.vn", "password": "HocSinh@2026"})
        assert stu_login.status_code == 200
        stu_headers = {"Authorization": f"Bearer {stu_login.json()['access_token']}"}

        ops_login = await client.post("/api/v1/auth/login", json={"email": "dataops@thpt.edu.vn", "password": "DataOps@2026"})
        assert ops_login.status_code == 200
        ops_headers = {"Authorization": f"Bearer {ops_login.json()['access_token']}"}

        # /me check
        me_res = await client.get("/api/v1/auth/me", headers=stu_headers)
        assert me_res.status_code == 200
        assert me_res.json()["roles"] == ["student"]

        # 2. RBAC: student & data_ops forbidden from creating course (403)
        course_payload = {
            "course_id": "TOAN12",
            "course_name": "Toán 12 — Giải tích & Hình học Oxyz",
            "instructor_id": str(ids["inst_id"]),
            "department": "Tổ Toán - Tin",
            "is_published": True,
        }
        assert (await client.post("/api/v1/courses", json=course_payload, headers=stu_headers)).status_code == 403
        assert (await client.post("/api/v1/courses", json=course_payload, headers=ops_headers)).status_code == 403

        # 3. Instructor creates course -> version -> module -> lessons -> video -> quiz -> enrollment
        assert (await client.post("/api/v1/courses", json=course_payload, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/course-versions", json={
            "course_version_id": "TOAN12-2026-KNTT",
            "course_id": "TOAN12",
            "version_label": "Kết nối tri thức",
            "effective_from": "2026-09-05",
            "is_active": True,
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/modules", json={
            "module_id": "MOD-01",
            "course_version_id": "TOAN12-2026-KNTT",
            "title": "Chương 1: Ứng dụng đạo hàm",
            "order_index": 1,
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/lessons", json={
            "lesson_id": "LES-VID-01",
            "module_id": "MOD-01",
            "title": "Tính đơn điệu của hàm số",
            "lesson_type": "video",
            "order_index": 1,
            "is_mandatory": True,
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/video-assets", json={
            "video_id": "VID-01",
            "lesson_id": "LES-VID-01",
            "duration_seconds": 300,
            "stream_url": "https://cdn.thpt.edu.vn/streams/vid-01.m3u8",
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/lessons", json={
            "lesson_id": "LES-QZ-01",
            "module_id": "MOD-01",
            "title": "Kiểm tra thường xuyên Chương 1",
            "lesson_type": "quiz",
            "order_index": 2,
            "is_mandatory": True,
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/quizzes", json={
            "quiz_id": "QZ-01",
            "lesson_id": "LES-QZ-01",
            "title": "Đề kiểm tra 15 phút",
            "time_limit_minutes": 15,
            "pass_percentage": 50,
            "max_attempts": 1,
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/questions", json={
            "question_id": "Q-01",
            "quiz_id": "QZ-01",
            "content": "Đạo hàm của y = x^2 là gì?",
            "order_index": 1,
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/question-options", json={
            "option_id": "OPT-01-A",
            "question_id": "Q-01",
            "content": "2x",
            "is_correct": True,
            "order_index": 1,
        }, headers=inst_headers)).status_code == 201
        assert (await client.post("/api/v1/question-options", json={
            "option_id": "OPT-01-B",
            "question_id": "Q-01",
            "content": "x",
            "is_correct": False,
            "order_index": 2,
        }, headers=inst_headers)).status_code == 201

        # Student cannot see is_correct flag when listing options
        stu_opts = await client.get("/api/v1/question-options?question_id=Q-01", headers=stu_headers)
        assert stu_opts.status_code == 200
        assert all(o["is_correct"] is None for o in stu_opts.json())

        assert (await client.post("/api/v1/enrollments", json={
            "enrollment_id": "ENR-TEST-001",
            "student_id": str(ids["stu_id"]),
            "course_id": "TOAN12",
            "course_version_id": "TOAN12-2026-KNTT",
        }, headers=inst_headers)).status_code == 201

        # 4. Learning actions: future client_timestamp MUST be clamped (LEAST(client, NOW())), no error
        future_ts = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        open_res = await client.post("/api/v1/learning/lessons/LES-VID-01/open", json={
            "enrollment_id": "ENR-TEST-001",
            "device": "desktop",
            "referrer": "course_outline",
            "client_timestamp": future_ts,
        }, headers=stu_headers)
        assert open_res.status_code == 200

        # Video progress heartbeat
        vp_res = await client.post("/api/v1/learning/lessons/LES-VID-01/video-progress", json={
            "enrollment_id": "ENR-TEST-001",
            "session_id": "sess-01",
            "position_from_seconds": 0.0,
            "position_to_seconds": 120.0,
            "played_seconds": 120.0,
        }, headers=stu_headers)
        assert vp_res.status_code == 200

        # Out-of-bounds video position rejected (422)
        bad_vp = await client.post("/api/v1/learning/lessons/LES-VID-01/video-progress", json={
            "enrollment_id": "ENR-TEST-001",
            "session_id": "sess-01",
            "position_from_seconds": 250.0,
            "position_to_seconds": 400.0,
            "played_seconds": 150.0,
        }, headers=stu_headers)
        assert bad_vp.status_code == 422

        # Complete video lesson
        comp_res = await client.post("/api/v1/learning/lessons/LES-VID-01/complete", json={
            "enrollment_id": "ENR-TEST-001",
            "completion_trigger": "video_finished",
        }, headers=stu_headers)
        assert comp_res.status_code == 200

        # Submit quiz (auto-grades 10.00/10.00, marks passed, emits question_answered + assessment_submitted + lesson_completed)
        qz_res = await client.post("/api/v1/learning/quizzes/QZ-01/submit", json={
            "enrollment_id": "ENR-TEST-001",
            "started_at": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            "answers": [{"question_id": "Q-01", "selected_option_id": "OPT-01-A"}],
        }, headers=stu_headers)
        assert qz_res.status_code == 200
        assert float(qz_res.json()["score"]) == 10.00
        assert qz_res.json()["is_passed"] is True

        # Second attempt exceeds max_attempts=1 -> 409 Conflict
        qz_res2 = await client.post("/api/v1/learning/quizzes/QZ-01/submit", json={
            "enrollment_id": "ENR-TEST-001",
            "started_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
            "answers": [{"question_id": "Q-01", "selected_option_id": "OPT-01-A"}],
        }, headers=stu_headers)
        assert qz_res2.status_code == 409

    # 5. Verify ACID rollback: if transaction fails, neither progress nor outbox event persists
    async with factory() as check_session:
        before_count = len((await check_session.execute(select(TelemetryEvent))).scalars().all())

    async with factory() as rb_session:
        try:
            async with rb_session.begin():
                enr = await rb_session.get(
                    __import__("app.models.lms", fromlist=["Enrollment"]).Enrollment,
                    "ENR-TEST-001",
                )
                await add_outbox_event(
                    rb_session,
                    enrollment=enr,
                    student_code="HS26-12A1-001",
                    lesson_id="LES-VID-01",
                    event_type="lesson_opened",
                    payload={"device": "mobile", "referrer": "direct_link"},
                )
                raise RuntimeError("Simulated mid-transaction failure")
        except RuntimeError:
            pass

    async with factory() as check_session2:
        after_count = len((await check_session2.execute(select(TelemetryEvent))).scalars().all())
        assert after_count == before_count

    # 6. Verify Outbox events & business state in DB + clock-skew clamp invariant
    async with factory() as session:
        events = (await session.execute(select(TelemetryEvent).order_by(TelemetryEvent.created_at))).scalars().all()
        assert len(events) == 6
        for ev in events:
            assert ev.student_id == "HS26-12A1-001"
            assert ev.schema_version == "1.0.0"
            assert ev.event_timestamp <= ev.created_at
            assert ev.is_exported is False

        progress_vid = await session.scalar(
            select(LessonProgress).where(LessonProgress.enrollment_id == "ENR-TEST-001", LessonProgress.lesson_id == "LES-VID-01")
        )
        assert progress_vid is not None and progress_vid.status == "completed" and progress_vid.watch_time_seconds == 120

        attempts = (await session.execute(select(QuizAttempt))).scalars().all()
        answers = (await session.execute(select(AttemptAnswer))).scalars().all()
        assert len(attempts) == 1 and len(answers) == 1

        raw_rows = [
            {
                "event_id": ev.event_id,
                "event_type": ev.event_type,
                "enrollment_id": ev.enrollment_id,
                "student_id": ev.student_id,
                "course_id": ev.course_id,
                "course_version_id": ev.course_version_id,
                "lesson_id": ev.lesson_id,
                "schema_version": ev.schema_version,
                "payload": ev.payload,
                "event_timestamp": ev.event_timestamp,
                "created_at": ev.created_at,
            }
            for ev in events
        ]

    # 7. Export Bronze batch and verify SHA-256 + JSON envelope contract
    raw_dir = tmp_path / "raw"
    manifest = write_bronze_batch_atomic(raw_rows, raw_dir=raw_dir, batch_id="test001")
    batch_dir = Path(manifest["batchDir"])
    jsonl_bytes = (batch_dir / "events.jsonl").read_bytes()
    assert hashlib.sha256(jsonl_bytes).hexdigest() == manifest["checksum"]
    assert manifest["recordCount"] == 6

    lines = [json.loads(line) for line in jsonl_bytes.decode("utf-8").strip().splitlines()]
    required_keys = {"eventId", "schemaVersion", "enrollmentId", "studentId", "courseId", "versionId", "lessonId", "eventType", "eventTime", "receivedAt", "payload"}
    for obj in lines:
        assert required_keys.issubset(obj.keys())
        assert obj["eventTime"].endswith("Z") and obj["receivedAt"].endswith("Z")
        assert obj["eventTime"] <= obj["receivedAt"]
        assert obj["studentId"] == "HS26-12A1-001"

    # 8. Export Dimensions Parquet and verify ZERO PII leakage
    ref_dir = tmp_path / "reference"
    dim_counts = write_dimension_tables(
        {
            "dim_students": [{
                "student_id": "HS26-12A1-001",
                "class_code": "12A1",
                "major": "Tự nhiên (Lý-Hóa-Sinh-Tin)",
                "cohort": "K2024",
                "created_at": "2026-10-01T00:00:00Z",
            }],
            "dim_courses": [{
                "course_id": "TOAN12",
                "course_name": "Toán 12",
                "department": "Tổ Toán - Tin",
                "instructor_id": str(ids["inst_id"]),
                "is_published": True,
                "created_at": "2026-10-01T00:00:00Z",
            }],
            "dim_course_versions": [{
                "course_id": "TOAN12",
                "version_id": "TOAN12-2026-KNTT",
                "version_label": "Kết nối tri thức",
                "effective_from": "2026-09-05",
                "is_active": True,
            }],
            "dim_lessons": [{
                "lesson_id": "LES-VID-01",
                "course_id": "TOAN12",
                "version_id": "TOAN12-2026-KNTT",
                "order_index": 1,
                "content_type": "video",
                "is_mandatory": True,
                "video_id": "VID-01",
                "duration_seconds": 300,
            }],
            "dim_enrollments": [{
                "enrollment_id": "ENR-TEST-001",
                "student_id": "HS26-12A1-001",
                "course_id": "TOAN12",
                "version_id": "TOAN12-2026-KNTT",
                "enrolled_at": "2026-10-01T01:00:00Z",
                "status": "active",
            }],
            "dim_questions": [{
                "question_id": "Q-01",
                "quiz_id": "QZ-01",
                "lesson_id": "LES-QZ-01",
                "course_id": "TOAN12",
                "version_id": "TOAN12-2026-KNTT",
                "question_type": "single_choice",
                "order_index": 1,
            }],
        },
        output_dir=ref_dir,
    )
    assert dim_counts["dim_students"] == 1

    stu_table = pq.read_table(ref_dir / "dim_students.parquet")
    assert set(stu_table.column_names) == {"student_id", "class_code", "major", "cohort", "created_at"}
    assert set(stu_table.column_names).isdisjoint(PII_FORBIDDEN_COLUMNS | {"user_id"})
    assert stu_table.to_pylist()[0]["student_id"] == "HS26-12A1-001"


def test_seed_script_gdpt_2018_quotas() -> None:
    """Verify GDPT 2018 seed configuration matches exact counts (20 courses, 100 lessons, 50 quizzes, 1000 students)."""
    from database.seeds.seed_lms_data import CLASSES_BY_GRADE, COURSES_SPEC, INSTRUCTORS_SPEC, _vietnamese_name

    assert len(COURSES_SPEC) == 20
    assert len(INSTRUCTORS_SPEC) == 10
    total_versions = sum(len(c[5]) for c in COURSES_SPEC)
    assert total_versions == 25  # 25 * 4 lessons = 100 lessons; 25 * 2 quizzes = 50 quizzes
    assert sum(len(v) for v in CLASSES_BY_GRADE.values()) == 24

    rng = random.Random(42)
    sample_names = [_vietnamese_name(rng) for _ in range(50)]
    assert all("Test" not in n for n in sample_names)
