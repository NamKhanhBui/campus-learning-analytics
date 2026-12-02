"""Integration tests for Instructor Unified Gradebook API (Practice + Mock Exam + Lesson Quiz)."""

from __future__ import annotations

import sys
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps" / "lms-api"))
sys.path.insert(0, str(ROOT_DIR))

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.exam_2025 import (  # noqa: E402
    BankQuestion,
    MockExamQuestion,
    MockExamSession,
    MockExamTemplate,
)
from app.models.lms import (  # noqa: E402
    Course,
    CourseVersion,
    Enrollment,
    Lesson,
    Module,
    Quiz,
    QuizAttempt,
    Role,
    StudentProfile,
    User,
    UserRole,
)


@pytest_asyncio.fixture()
async def gradebook_client(tmp_path: Path):
    db_file = tmp_path / "test_gradebook.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst1_id = uuid.uuid4()
        inst2_id = uuid.uuid4()
        stu10_id = uuid.uuid4()
        stu12_id = uuid.uuid4()
        session.add_all([
            User(user_id=inst1_id, email="gv_toan@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="Thầy Toán"),
            User(user_id=inst2_id, email="gv_ly@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="Cô Vật Lý"),
            User(user_id=stu10_id, email="hs10@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Nguyễn Minh An"),
            User(user_id=stu12_id, email="hs12@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Trần Gia Bảo"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=inst1_id, role_id="instructor"),
            UserRole(user_id=inst2_id, role_id="instructor"),
            UserRole(user_id=stu10_id, role_id="student"),
            UserRole(user_id=stu12_id, role_id="student"),
            StudentProfile(user_id=stu10_id, student_code="HS26-10A1-001", cohort="K2026", major="Tự nhiên", class_name="10A1"),
            StudentProfile(user_id=stu12_id, student_code="HS26-12A1-002", cohort="K2024", major="Tự nhiên", class_name="12A1"),
            Course(course_id="TOAN10", course_name="Toán 10", instructor_id=inst1_id, department="Toán", is_published=True),
            Course(course_id="TOAN12", course_name="Toán 12", instructor_id=inst1_id, department="Toán", is_published=True),
            Course(course_id="VATLY12", course_name="Vật Lý 12", instructor_id=inst2_id, department="Vật Lý", is_published=True),
            CourseVersion(course_version_id="TOAN10-2026", course_id="TOAN10", version_label="KNTT", effective_from=date(2026, 9, 5), is_active=True),
            CourseVersion(course_version_id="TOAN12-2026", course_id="TOAN12", version_label="KNTT", effective_from=date(2026, 9, 5), is_active=True),
            Module(module_id="MOD-T10-1", course_version_id="TOAN10-2026", title="Mệnh đề Tập hợp", order_index=1),
            Lesson(lesson_id="LES-T10-Q1", module_id="MOD-T10-1", title="Kiểm tra Tập hợp", lesson_type="quiz", order_index=1, is_mandatory=True),
            Quiz(quiz_id="QUIZ-T10-1", lesson_id="LES-T10-Q1", title="Quiz Tập hợp 10A1", time_limit_minutes=15, pass_percentage=70, max_attempts=3),
            Enrollment(enrollment_id="ENR-10-1", student_id=stu10_id, course_id="TOAN10", course_version_id="TOAN10-2026", status="active"),
            Enrollment(enrollment_id="ENR-12-1", student_id=stu12_id, course_id="TOAN12", course_version_id="TOAN12-2026", status="active"),
        ])
        await session.flush()

        # Bank questions for Grade 10 & Grade 12
        session.add_all([
            BankQuestion(
                question_id="GB-10-MC",
                course_id="TOAN10",
                grade_level="10",
                module_id="MOD-T10-1",
                topic="Tập hợp",
                difficulty="recognition",
                question_format="multiple_choice",
                track_tag="common",
                stem="1 + 1 = ?",
                metadata_json={"options": [{"key": "A", "text": "2"}, {"key": "B", "text": "3"}, {"key": "C", "text": "4"}, {"key": "D", "text": "5"}]},
                answer_key_json={"correct_key": "A"},
                explanation="1 + 1 = 2.",
                created_by=inst1_id,
            ),
            BankQuestion(
                question_id="GB-10-TF",
                course_id="TOAN10",
                grade_level="10",
                module_id="MOD-T10-1",
                topic="Tập hợp",
                difficulty="comprehension",
                question_format="true_false_4",
                track_tag="common",
                stem="Xét tính đúng sai:",
                metadata_json={"statements": [{"key": k, "text": f"Ý {k}"} for k in ("a", "b", "c", "d")]},
                answer_key_json={"statements": {"a": True, "b": False, "c": True, "d": False}},
                explanation="a, c đúng; b, d sai.",
                created_by=inst1_id,
            ),
            BankQuestion(
                question_id="GB-12-SA",
                course_id="TOAN12",
                grade_level="12",
                module_id=None,
                topic="Hàm số",
                difficulty="application",
                question_format="short_answer",
                track_tag="common",
                stem="Giá trị của 2^3 là:",
                metadata_json={"unit": "", "max_length": 4},
                answer_key_json={"accepted_values": ["8", "8,0"], "numeric_tolerance": 0.0},
                explanation="2^3 = 8.",
                created_by=inst1_id,
            ),
            BankQuestion(
                question_id="GB-12-LY",
                course_id="VATLY12",
                grade_level="12",
                module_id=None,
                topic="Dao động",
                difficulty="recognition",
                question_format="multiple_choice",
                track_tag="common",
                stem="Đơn vị tần số là:",
                metadata_json={"options": [{"key": "A", "text": "Hz"}, {"key": "B", "text": "m"}, {"key": "C", "text": "s"}, {"key": "D", "text": "kg"}]},
                answer_key_json={"correct_key": "A"},
                explanation="Hz.",
                created_by=inst2_id,
            ),
        ])
        await session.flush()

        # Lesson Quiz attempt for TOAN10
        session.add(
            QuizAttempt(
                attempt_id="ATT-GB-1",
                enrollment_id="ENR-10-1",
                quiz_id="QUIZ-T10-1",
                attempt_number=1,
                score=Decimal("8.50"),
                max_score=Decimal("10.00"),
                is_passed=True,
                started_at=datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc),
                submitted_at=datetime(2026, 11, 20, 8, 12, tzinfo=timezone.utc),
            )
        )

        # Mock Exam template + submitted session for TOAN12
        session.add(
            MockExamTemplate(
                exam_id="MOCK-TOAN12-1",
                course_id="TOAN12",
                grade_level="12",
                exam_type="thpt_qg_2025",
                title="Đề thi thử THPT QG 2025 - Toán 12 Số 1",
                subject_code="TOAN",
                duration_minutes=90,
                part1_count=0,
                part2_count=0,
                part3_count=1,
                scoring_rules_json={"part1": 0.25, "part2": [0.1, 0.25, 0.5, 1.0], "part3": 0.5},
                max_violations=3,
                is_published=True,
                created_by=inst1_id,
            )
        )
        await session.flush()
        session.add(
            MockExamQuestion(
                exam_id="MOCK-TOAN12-1",
                question_id="GB-12-SA",
                part_number=3,
                order_index=1,
                points_weight=Decimal("10.00"),
                track_tag="common",
            )
        )
        session.add(
            MockExamSession(
                session_id="ES-GB-1",
                exam_id="MOCK-TOAN12-1",
                student_id=stu12_id,
                enrollment_id="ENR-12-1",
                question_order_json=["GB-12-SA"],
                option_shuffle_json={},
                draft_answers_json={"GB-12-SA": "8"},
                status="submitted",
                violation_count=1,
                started_at=datetime(2026, 11, 21, 9, 0, tzinfo=timezone.utc),
                expires_at=datetime(2026, 11, 21, 10, 30, tzinfo=timezone.utc),
                submitted_at=datetime(2026, 11, 21, 9, 45, tzinfo=timezone.utc),
                total_score=Decimal("9.25"),
                score_breakdown_json={"part3": 9.25},
            )
        )
        await session.commit()

    async def override_get_db():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db

    tokens = {
        "inst1": create_access_token(inst1_id, "gv_toan@thpt.edu.vn", ["instructor"]),
        "inst2": create_access_token(inst2_id, "gv_ly@thpt.edu.vn", ["instructor"]),
        "stu10": create_access_token(stu10_id, "hs10@hs.thpt.edu.vn", ["student"]),
        "stu12": create_access_token(stu12_id, "hs12@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, tokens

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_instructor_sees_live_practice_mock_exam_and_quiz_scores(gradebook_client):
    ac, tokens = gradebook_client

    # 1. Student 10A1 starts a 2-question practice session in TOAN10 and submits both answers
    # Without explicitly hitting /finish, completing the last answer auto-completes the session!
    start_res = await ac.post(
        "/api/v1/practice/sessions",
        headers={"Authorization": f"Bearer {tokens['stu10']}"},
        json={"mode": "standard", "course_id": "TOAN10", "grade_level": "10", "limit": 2},
    )
    assert start_res.status_code in (200, 201)
    sess_id = start_res.json()["session_id"]

    # Check MC question correctly (1.00 pt)
    c1 = await ac.post(
        f"/api/v1/practice/sessions/{sess_id}/check",
        headers={"Authorization": f"Bearer {tokens['stu10']}"},
        json={"question_id": "GB-10-MC", "answer": "A"},
    )
    assert c1.status_code == 200

    # Check TF4 question with 2/4 statements right -> partial score 0.25 pt
    c2 = await ac.post(
        f"/api/v1/practice/sessions/{sess_id}/check",
        headers={"Authorization": f"Bearer {tokens['stu10']}"},
        json={
            "question_id": "GB-10-TF",
            "answer": {"a": True, "b": True, "c": False, "d": False},
        },
    )
    assert c2.status_code == 200

    # 2. Student 12A1 starts an "all-courses" (course_id=None) practice in Grade 12 and answers 1 TOAN12 question
    start12 = await ac.post(
        "/api/v1/practice/sessions",
        headers={"Authorization": f"Bearer {tokens['stu12']}"},
        json={"mode": "standard", "course_id": None, "grade_level": "12", "limit": 5},
    )
    assert start12.status_code in (200, 201)
    sess12_id = start12.json()["session_id"]
    c12 = await ac.post(
        f"/api/v1/practice/sessions/{sess12_id}/check",
        headers={"Authorization": f"Bearer {tokens['stu12']}"},
        json={"question_id": "GB-12-SA", "answer": "8"},
    )
    assert c12.status_code == 200

    # 3. Instructor 1 (TOAN10 + TOAN12) immediately fetches unified gradebook
    gb = await ac.get(
        "/api/v1/portal/instructor/gradebook",
        headers={"Authorization": f"Bearer {tokens['inst1']}"},
    )
    assert gb.status_code == 200
    payload = gb.json()
    items = payload["items"]
    categories = {row["category"] for row in items}
    assert {"practice", "mock_exam", "lesson_quiz"} <= categories

    # Verify TOAN10 practice row: (1.00 + 0.25) / 2 * 10 = 6.25, auto-completed!
    prac10 = next(r for r in items if r["record_id"] == sess_id)
    assert prac10["course_id"] == "TOAN10"
    assert prac10["grade_level"] == "10"
    assert prac10["student_code"] == "HS26-10A1-001"
    assert prac10["score_10"] == pytest.approx(6.25, abs=0.01)
    assert prac10["correct_count"] == 1
    assert prac10["total_questions"] == 2
    assert prac10["status"] == "completed"

    # Verify TOAN12 "all-courses" practice row was inferred for TOAN12 and NOT leaked from VATLY12
    prac12 = next(r for r in items if r["record_id"] == sess12_id)
    assert prac12["course_id"] == "TOAN12"
    assert prac12["grade_level"] == "12"
    assert all(r["course_id"] in ("TOAN10", "TOAN12") for r in items)

    # Verify Mock Exam row
    mock_row = next(r for r in items if r["record_id"] == "ES-GB-1")
    assert mock_row["category"] == "mock_exam"
    assert mock_row["score_10"] == pytest.approx(9.25, abs=0.01)
    assert mock_row["violation_count"] == 1
    assert mock_row["status"] == "submitted"

    # Verify Lesson Quiz row
    quiz_row = next(r for r in items if r["record_id"] == "ATT-GB-1")
    assert quiz_row["category"] == "lesson_quiz"
    assert quiz_row["score_10"] == pytest.approx(8.5, abs=0.01)
    assert quiz_row["grade_level"] == "10"

    # Check summary KPI block
    assert payload["summary"]["total_records"] == len(items)
    assert payload["summary"]["practice_count"] == 2
    assert payload["summary"]["exam_count"] >= 2


@pytest.mark.asyncio
async def test_instructor_gradebook_filters_and_rbac(gradebook_client):
    ac, tokens = gradebook_client

    # Filter by grade_level=12 and category=mock_exam
    res = await ac.get(
        "/api/v1/portal/instructor/gradebook",
        headers={"Authorization": f"Bearer {tokens['inst1']}"},
        params={"grade_level": "12", "category": "mock_exam", "search": "Gia Bảo"},
    )
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["record_id"] == "ES-GB-1"

    # Student role must be rejected with 403
    stu_res = await ac.get(
        "/api/v1/portal/instructor/gradebook",
        headers={"Authorization": f"Bearer {tokens['stu10']}"},
    )
    assert stu_res.status_code == 403

    # Instructor 2 (VATLY12 only) asking explicitly for TOAN10 must receive 403
    cross_res = await ac.get(
        "/api/v1/portal/instructor/gradebook",
        headers={"Authorization": f"Bearer {tokens['inst2']}"},
        params={"course_id": "TOAN10"},
    )
    assert cross_res.status_code == 403

    # Instructor 2 querying unfiltered must NOT see TOAN10/TOAN12 scores
    own_res = await ac.get(
        "/api/v1/portal/instructor/gradebook",
        headers={"Authorization": f"Bearer {tokens['inst2']}"},
    )
    assert own_res.status_code == 200
    assert own_res.json()["items"] == []
