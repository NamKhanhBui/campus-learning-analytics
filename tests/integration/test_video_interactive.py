"""Integration tests for Prep-style Interactive Video Checkpoints across Grades 10-12 (Task 6)."""

from __future__ import annotations

import sys
import uuid
from datetime import date
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps" / "lms-api"))
sys.path.insert(0, str(ROOT_DIR))

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.exam_2025 import BankQuestion  # noqa: E402
from app.models.lms import (  # noqa: E402
    Course,
    CourseVersion,
    Enrollment,
    Lesson,
    Module,
    Role,
    StudentProfile,
    TelemetryEvent,
    User,
    UserRole,
    VideoAsset,
)


@pytest_asyncio.fixture()
async def video_client(tmp_path: Path):
    db_file = tmp_path / "test_video_interactive.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst_math = uuid.uuid4()
        inst_phys = uuid.uuid4()
        stu10 = uuid.uuid4()
        session.add_all([
            User(user_id=inst_math, email="gv.toan@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Toán"),
            User(user_id=inst_phys, email="gv.ly@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Lý"),
            User(user_id=stu10, email="hs10@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Học Sinh Lớp 10"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=inst_math, role_id="instructor"),
            UserRole(user_id=inst_phys, role_id="instructor"),
            UserRole(user_id=stu10, role_id="student"),
            StudentProfile(user_id=stu10, student_code="HS26-10A1-001", cohort="K2026", major="Tự nhiên", class_name="10A1"),
            Course(course_id="TOAN10", course_name="Toán 10", instructor_id=inst_math, department="Toán", is_published=True),
            Course(course_id="LY11", course_name="Vật lý 11", instructor_id=inst_phys, department="KHTN", is_published=True),
            CourseVersion(course_version_id="TOAN10-2026-KNTT", course_id="TOAN10", version_label="Kết nối tri thức", effective_from=date(2026, 9, 5), is_active=True),
            Module(module_id="MOD-T10-1", course_version_id="TOAN10-2026-KNTT", title="Chương 1", order_index=1),
            Lesson(lesson_id="LES-T10-V1", module_id="MOD-T10-1", title="Video Tập hợp", lesson_type="video", order_index=1, is_mandatory=True),
            VideoAsset(video_id="VID-T10-01", lesson_id="LES-T10-V1", duration_seconds=120, stream_url="https://cdn.thpt.edu.vn/v1.m3u8"),
            Enrollment(enrollment_id="ENR-T10-01", student_id=stu10, course_id="TOAN10", course_version_id="TOAN10-2026-KNTT", status="active"),
        ])
        await session.flush()

        session.add_all([
            BankQuestion(
                question_id="VQ-T10-MC",
                course_id="TOAN10",
                grade_level="10",
                topic="Tập hợp",
                difficulty="recognition",
                question_format="multiple_choice",
                track_tag="common",
                stem="Tập rỗng ký hiệu là gì?",
                metadata_json={"options": [{"key": k, "text": t} for k, t in zip(("A", "B", "C", "D"), ("∅", "ℝ", "ℕ", "ℤ"))]},
                answer_key_json={"correct_key": "A"},
                explanation="Tập rỗng được ký hiệu là ∅.",
                created_by=inst_math,
            ),
            BankQuestion(
                question_id="VQ-T10-SA",
                course_id="TOAN10",
                grade_level="10",
                topic="Tập hợp",
                difficulty="comprehension",
                question_format="short_answer",
                track_tag="common",
                stem="Tập {1, 2, 3, 4} có bao nhiêu phần tử?",
                metadata_json={"unit": "", "max_length": 4},
                answer_key_json={"accepted_values": ["4"], "numeric_tolerance": 0.0},
                explanation="Có đúng 4 phần tử.",
                created_by=inst_math,
            ),
            BankQuestion(
                question_id="VQ-LY11-MC",
                course_id="LY11",
                grade_level="11",
                topic="Dao động",
                difficulty="recognition",
                question_format="multiple_choice",
                track_tag="common",
                stem="Đơn vị của tần số là:",
                metadata_json={"options": [{"key": k, "text": t} for k, t in zip(("A", "B", "C", "D"), ("Hz", "m", "s", "rad"))]},
                answer_key_json={"correct_key": "A"},
                explanation="Đơn vị tần số là Hertz (Hz).",
                created_by=inst_phys,
            ),
        ])
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    tokens = {
        "inst_math": create_access_token(inst_math, "gv.toan@thpt.edu.vn", ["instructor"]),
        "inst_phys": create_access_token(inst_phys, "gv.ly@thpt.edu.vn", ["instructor"]),
        "student": create_access_token(stu10, "hs10@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tokens, factory

    app.dependency_overrides.clear()
    await engine.dispose()


async def test_video_checkpoints_authoring_tree_and_attempt_lifecycle(video_client) -> None:
    client, tokens, factory = video_client
    math_h = {"Authorization": f"Bearer {tokens['inst_math']}"}
    phys_h = {"Authorization": f"Bearer {tokens['inst_phys']}"}
    stu_h = {"Authorization": f"Bearer {tokens['student']}"}

    # 1. Cross-course instructor blocked (403)
    r_cross = await client.post(
        "/api/v1/video-checkpoints/by-video/VID-T10-01",
        headers=phys_h,
        json={"question_id": "VQ-T10-MC", "trigger_seconds": 15},
    )
    assert r_cross.status_code == 403

    # 2. Invalid trigger_seconds >= video duration (120) or cross-course question -> 422
    r_bad_sec = await client.post(
        "/api/v1/video-checkpoints/by-video/VID-T10-01",
        headers=math_h,
        json={"question_id": "VQ-T10-MC", "trigger_seconds": 120},
    )
    assert r_bad_sec.status_code == 422
    r_bad_course_q = await client.post(
        "/api/v1/video-checkpoints/by-video/VID-T10-01",
        headers=math_h,
        json={"question_id": "VQ-LY11-MC", "trigger_seconds": 20},
    )
    assert r_bad_course_q.status_code == 422

    # 3. Owning instructor creates 2 checkpoints out of order (45s first, then 15s)
    r_cp2 = await client.post(
        "/api/v1/video-checkpoints/by-video/VID-T10-01",
        headers=math_h,
        json={"question_id": "VQ-T10-SA", "trigger_seconds": 45, "is_required": False, "order_index": 2},
    )
    assert r_cp2.status_code == 201
    r_cp1 = await client.post(
        "/api/v1/video-checkpoints/by-video/VID-T10-01",
        headers=math_h,
        json={"question_id": "VQ-T10-MC", "trigger_seconds": 15, "is_required": True, "order_index": 1},
    )
    assert r_cp1.status_code == 201
    cp1_id = r_cp1.json()["checkpoint_id"]

    # Duplicate trigger_seconds -> 409 Conflict
    r_dup = await client.post(
        "/api/v1/video-checkpoints/by-video/VID-T10-01",
        headers=math_h,
        json={"question_id": "VQ-T10-SA", "trigger_seconds": 15},
    )
    assert r_dup.status_code == 409

    # 4. Student reads course tree -> checkpoints ordered [15, 45] & zero answer leakage before attempt
    r_tree = await client.get("/api/v1/portal/course-versions/TOAN10-2026-KNTT/tree", headers=stu_h)
    assert r_tree.status_code == 200
    vnode = r_tree.json()["modules"][0]["lessons"][0]["video"]
    cps = vnode["checkpoints"]
    assert [c["trigger_seconds"] for c in cps] == [15, 45]
    assert cps[0]["completed"] is False
    assert cps[0]["review"] is None
    assert "answer_key_json" not in cps[0]["question"]
    assert "explanation" not in cps[0]["question"]

    # 5. Student attempts wrong first -> instant explanation + retry allowed + can_resume True
    r_att1 = await client.post(
        f"/api/v1/video-checkpoints/{cp1_id}/attempt",
        headers=stu_h,
        json={"answer": "B"},
    )
    assert r_att1.status_code == 200
    a1 = r_att1.json()
    assert a1["is_correct"] is False
    assert a1["attempts_count"] == 1
    assert a1["can_resume"] is True
    assert a1["correct_answer"] == "A"
    assert "∅" in a1["explanation"]

    # 6. Retry with correct answer -> updates attempts_count=2, is_correct=True
    r_att2 = await client.post(
        f"/api/v1/video-checkpoints/{cp1_id}/attempt",
        headers=stu_h,
        json={"answer": "A"},
    )
    assert r_att2.status_code == 200
    assert r_att2.json()["is_correct"] is True
    assert r_att2.json()["attempts_count"] == 2

    # 7. Reload tree -> checkpoint 1 now marked completed & includes student review, checkpoint 2 still uncompleted
    r_tree2 = await client.get("/api/v1/portal/course-versions/TOAN10-2026-KNTT/tree", headers=stu_h)
    cps2 = r_tree2.json()["modules"][0]["lessons"][0]["video"]["checkpoints"]
    assert cps2[0]["completed"] is True
    assert cps2[0]["last_is_correct"] is True
    assert cps2[0]["attempts_count"] == 2
    assert cps2[0]["review"]["correct_answer"] == "A"
    assert cps2[1]["completed"] is False
    assert cps2[1]["review"] is None

    # Verify NO invalid question_answered event leaked into Outbox telemetry_events
    async with factory() as s:
        ev_cnt = int((await s.execute(select(func.count()).select_from(TelemetryEvent))).scalar_one())
        assert ev_cnt == 0
