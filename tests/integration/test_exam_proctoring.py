"""Integration & RBAC tests for Anti-Cheating Exam Proctoring (Task 9)."""

from __future__ import annotations

import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps" / "lms-api"))
sys.path.insert(0, str(ROOT_DIR))

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.exam_2025 import (  # noqa: E402
    BankQuestion,
    ExamViolation,
    MockExamQuestion,
    MockExamTemplate,
)
from app.models.lms import Course, Role, StudentProfile, User, UserRole  # noqa: E402


@pytest_asyncio.fixture()
async def proctor_client(tmp_path: Path):
    db_file = tmp_path / "test_proctoring.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst_math = uuid.uuid4()
        inst_other = uuid.uuid4()
        stu1 = uuid.uuid4()
        stu2 = uuid.uuid4()
        session.add_all([
            User(user_id=inst_math, email="gv.toan@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Toán"),
            User(user_id=inst_other, email="gv.khac@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Môn Khác"),
            User(user_id=stu1, email="hs1@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="HS Một"),
            User(user_id=stu2, email="hs2@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="HS Hai"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=inst_math, role_id="instructor"),
            UserRole(user_id=inst_other, role_id="instructor"),
            UserRole(user_id=stu1, role_id="student"),
            UserRole(user_id=stu2, role_id="student"),
            StudentProfile(user_id=stu1, student_code="HS26-11A1-001", cohort="K2025", major="Tự nhiên", class_name="11A1"),
            StudentProfile(user_id=stu2, student_code="HS26-11A1-002", cohort="K2025", major="Tự nhiên", class_name="11A1"),
            Course(course_id="TOAN11", course_name="Toán 11", instructor_id=inst_math, department="Toán", is_published=True),
        ])
        await session.flush()

        session.add(
            BankQuestion(
                question_id="PRCT-Q1", course_id="TOAN11", grade_level="11",
                topic="Lượng giác", difficulty="recognition", question_format="multiple_choice",
                stem="sin(π/2) bằng:",
                metadata_json={"options": [{"key": k, "text": t} for k, t in zip(("A", "B", "C", "D"), ("1", "0", "-1", "2"))]},
                answer_key_json={"correct_key": "A"}, explanation="sin(π/2) = 1.", created_by=inst_math,
            )
        )
        session.add(
            MockExamTemplate(
                exam_id="EX-T11-HK1", course_id="TOAN11", grade_level="11", exam_type="semester", semester_term="HK1",
                title="Toán 11 — Học kỳ I", subject_code="TOAN", duration_minutes=60,
                part1_count=1, part2_count=0, part3_count=0,
                scoring_rules_json={"part1_point": "10.00", "part2_point": "0", "part3_point": "0", "part2_selected_count": 0},
                max_violations=3, is_published=True, created_by=inst_math,
            )
        )
        await session.flush()
        session.add(
            MockExamQuestion(
                exam_id="EX-T11-HK1", question_id="PRCT-Q1", part_number=1, order_index=1,
                points_weight=Decimal("10.00"), track_tag="common",
            )
        )
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    tokens = {
        "inst_math": create_access_token(inst_math, "gv.toan@thpt.edu.vn", ["instructor"]),
        "inst_other": create_access_token(inst_other, "gv.khac@thpt.edu.vn", ["instructor"]),
        "stu1": create_access_token(stu1, "hs1@hs.thpt.edu.vn", ["student"]),
        "stu2": create_access_token(stu2, "hs2@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tokens, factory

    app.dependency_overrides.clear()
    await engine.dispose()


async def test_three_violations_trigger_auto_submit_and_instructor_monitoring(proctor_client) -> None:
    client, tokens, factory = proctor_client
    h_s1 = {"Authorization": f"Bearer {tokens['stu1']}"}
    h_s2 = {"Authorization": f"Bearer {tokens['stu2']}"}
    h_math = {"Authorization": f"Bearer {tokens['inst_math']}"}
    h_other = {"Authorization": f"Bearer {tokens['inst_other']}"}

    r_start = await client.post("/api/v1/mock-exams/EX-T11-HK1/start", headers=h_s1, json={})
    sid = r_start.json()["session_id"]

    # Student picks 'A' in draft BEFORE violations reach threshold
    await client.put(f"/api/v1/mock-exams/sessions/{sid}/draft", headers=h_s1, json={"answers": {"PRCT-Q1": "A"}})

    # Another student cannot report violations onto stu1's session
    r_forbid = await client.post(
        f"/api/v1/mock-exams/sessions/{sid}/violations",
        headers=h_s2,
        json={"violation_type": "tab_switch"},
    )
    assert r_forbid.status_code == 403

    # Violation 1 & 2 -> remain in_progress
    v1 = await client.post(
        f"/api/v1/mock-exams/sessions/{sid}/violations",
        headers=h_s1,
        json={"violation_type": "tab_switch", "detail_json": {"hiddenMs": 2000}},
    )
    assert v1.status_code == 200
    assert v1.json()["violation_count"] == 1
    assert v1.json()["status"] == "in_progress"
    assert v1.json()["auto_submitted"] is False

    v2 = await client.post(
        f"/api/v1/mock-exams/sessions/{sid}/violations",
        headers=h_s1,
        json={"violation_type": "fullscreen_exit"},
    )
    assert v2.status_code == 200
    assert v2.json()["violation_count"] == 2
    assert v2.json()["status"] == "in_progress"

    # Violation 3 -> auto_submitted_violation & grades saved draft ('A' => 10.0)
    v3 = await client.post(
        f"/api/v1/mock-exams/sessions/{sid}/violations",
        headers=h_s1,
        json={"violation_type": "window_blur"},
    )
    assert v3.status_code == 200
    assert v3.json()["violation_count"] == 3
    assert v3.json()["status"] == "auto_submitted_violation"
    assert v3.json()["auto_submitted"] is True
    assert v3.json()["total_score"] == 10.0

    # Further draft edits rejected with 409 Conflict
    r_locked = await client.put(
        f"/api/v1/mock-exams/sessions/{sid}/draft",
        headers=h_s1,
        json={"answers": {"PRCT-Q1": "B"}},
    )
    assert r_locked.status_code == 409

    # Audit log persists all 3 violations
    async with factory() as s:
        logs = (await s.execute(select(ExamViolation).where(ExamViolation.session_id == sid))).scalars().all()
        assert len(logs) == 3

    # Instructor RBAC on proctoring report
    r_cross_inst = await client.get("/api/v1/mock-exams/EX-T11-HK1/sessions", headers=h_other)
    assert r_cross_inst.status_code == 403

    r_own_inst = await client.get("/api/v1/mock-exams/EX-T11-HK1/sessions", headers=h_math)
    assert r_own_inst.status_code == 200
    rows = r_own_inst.json()["sessions"]
    assert len(rows) == 1
    assert rows[0]["status"] == "auto_submitted_violation"
    assert rows[0]["violation_count"] == 3
    assert len(rows[0]["violations"]) == 3
