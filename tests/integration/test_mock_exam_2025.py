"""Integration tests for Multi-Grade (10-12) Mock Exam & THPT QG 2025 API (Task 8)."""

from __future__ import annotations

import sys
import uuid
from datetime import date, datetime, timedelta, timezone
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
    Role,
    StudentProfile,
    TelemetryEvent,
    User,
    UserRole,
)


@pytest_asyncio.fixture()
async def mock_exam_client(tmp_path: Path):
    db_file = tmp_path / "test_mock_exam.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst_id = uuid.uuid4()
        stu10_id = uuid.uuid4()
        stu12_id = uuid.uuid4()

        session.add_all([
            User(user_id=inst_id, email="gv@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Toán-Tin"),
            User(user_id=stu10_id, email="hs10@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Học Sinh 10"),
            User(user_id=stu12_id, email="hs12@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Học Sinh 12"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=inst_id, role_id="instructor"),
            UserRole(user_id=stu10_id, role_id="student"),
            UserRole(user_id=stu12_id, role_id="student"),
            StudentProfile(user_id=stu10_id, student_code="HS26-10A1-001", cohort="K2026", major="Tự nhiên", class_name="10A1"),
            StudentProfile(user_id=stu12_id, student_code="HS26-12A1-001", cohort="K2024", major="Tự nhiên", class_name="12A1"),
            Course(course_id="TOAN10", course_name="Toán 10", instructor_id=inst_id, department="Toán - Tin", is_published=True),
            Course(course_id="TOAN12", course_name="Toán 12", instructor_id=inst_id, department="Toán - Tin", is_published=True),
            Course(course_id="TIN12", course_name="Tin học 12", instructor_id=inst_id, department="Toán - Tin", is_published=True),
            CourseVersion(course_version_id="TOAN12-2026-KNTT", course_id="TOAN12", version_label="KNTT", effective_from=date(2026, 9, 5), is_active=True),
            Module(module_id="MOD-T12-1", course_version_id="TOAN12-2026-KNTT", title="Chương 1", order_index=1),
            Lesson(lesson_id="LES-T12-EX", module_id="MOD-T12-1", title="Đánh giá cuối kỳ", lesson_type="quiz", order_index=1, is_mandatory=True),
            Enrollment(enrollment_id="ENR-T12-01", student_id=stu12_id, course_id="TOAN12", course_version_id="TOAN12-2026-KNTT", status="active"),
        ])
        await session.flush()

        # Grade 10 Midterm Mini-Exam (4 P.I * 1.0 + 2 P.II * 2.0 + 2 P.III * 1.0 = 10.0)
        # Grade 12 THPT QG Math Mini-Pool (4 P.I * 0.25 + 1 P.II * 1.00 + 2 P.III * 0.50 = 3.00 scale or exact 12/4/6)
        # Let's test exact 10.00 Math 10 Midterm (16*0.25 + 3*1.00 + 6*0.50) AND Tin 12 Track Selection!
        t10_questions = []
        for i in range(1, 17):
            t10_questions.append(BankQuestion(
                question_id=f"T10-P1-{i:02d}", course_id="TOAN10", grade_level="10",
                topic="Hàm số", difficulty="recognition", question_format="multiple_choice",
                stem=f"Toán 10 P1 #{i}",
                metadata_json={"options": [{"key": k, "text": f"{k}{i}"} for k in ("A", "B", "C", "D")]},
                answer_key_json={"correct_key": "A"}, explanation=f"Giải P1 #{i}", created_by=inst_id,
            ))
        for i in range(1, 4):
            t10_questions.append(BankQuestion(
                question_id=f"T10-P2-{i:02d}", course_id="TOAN10", grade_level="10",
                topic="Mệnh đề", difficulty="comprehension", question_format="true_false_4",
                stem=f"Toán 10 P2 #{i}",
                metadata_json={"statements": [{"key": k, "text": f"Ý {k}"} for k in ("a", "b", "c", "d")]},
                answer_key_json={"statements": {"a": True, "b": False, "c": True, "d": False}},
                explanation=f"Giải P2 #{i}", created_by=inst_id,
            ))
        for i in range(1, 7):
            t10_questions.append(BankQuestion(
                question_id=f"T10-P3-{i:02d}", course_id="TOAN10", grade_level="10",
                topic="Tổ hợp", difficulty="application", question_format="short_answer",
                stem=f"Toán 10 P3 #{i}",
                metadata_json={"unit": "", "max_length": 4},
                answer_key_json={"accepted_values": ["2,5", "2.5"], "numeric_tolerance": 0.0},
                explanation=f"Giải P3 #{i}", created_by=inst_id,
            ))

        t12_q = BankQuestion(
            question_id="T12-MC-01", course_id="TOAN12", grade_level="12",
            topic="Giải tích", difficulty="recognition", question_format="multiple_choice",
            stem="Đạo hàm của x^2 là:",
            metadata_json={"options": [{"key": k, "text": t} for k, t in zip(("A", "B", "C", "D"), ("2x", "x", "2", "x^3"))]},
            answer_key_json={"correct_key": "A"}, explanation="2x", created_by=inst_id,
        )

        # Tin học 12 track-enabled mini-exam: 4 P.I * 0.25? Let's make 16 P.I * 0.25? No: 24*0.25 + 4*1.00?
        # Even simpler for test: 4 P.I (weight 1.50 = 6.00) + 6 P.II (2 common + 2 cs + 2 applied, weight 1.00 -> chosen 4 = 4.00 => 10.00!)
        tin_questions = []
        for i in range(1, 5):
            tin_questions.append(BankQuestion(
                question_id=f"TIN-P1-{i:02d}", course_id="TIN12", grade_level="12",
                topic="AI", difficulty="recognition", question_format="multiple_choice",
                stem=f"Tin P1 #{i}",
                metadata_json={"options": [{"key": k, "text": f"{k}{i}"} for k in ("A", "B", "C", "D")]},
                answer_key_json={"correct_key": "A"}, explanation="Đáp án A", created_by=inst_id,
            ))
        for idx, track in enumerate(("common", "common", "cs_track", "cs_track", "applied_track", "applied_track"), start=1):
            tin_questions.append(BankQuestion(
                question_id=f"TIN-P2-{idx:02d}", course_id="TIN12", grade_level="12",
                topic="Tin học", difficulty="application", question_format="true_false_4", track_tag=track,
                stem=f"Tin P2 ({track}) #{idx}",
                metadata_json={"statements": [{"key": k, "text": f"Ý {k}"} for k in ("a", "b", "c", "d")]},
                answer_key_json={"statements": {"a": True, "b": True, "c": False, "d": False}},
                explanation="a, b đúng", created_by=inst_id,
            ))

        session.add_all(t10_questions + [t12_q] + tin_questions)
        await session.flush()

        tpl10 = MockExamTemplate(
            exam_id="EX-T10-GK1", course_id="TOAN10", grade_level="10", exam_type="midterm", semester_term="GK1",
            title="Toán 10 — Giữa kỳ 1", subject_code="TOAN", duration_minutes=45,
            part1_count=16, part2_count=3, part3_count=6,
            scoring_rules_json={"part1_point": "0.25", "part2_point": "1.00", "part3_point": "0.50", "part2_selected_count": 3},
            max_violations=3, is_published=True, created_by=inst_id,
        )
        tpl12 = MockExamTemplate(
            exam_id="EX-T12-QG", course_id="TOAN12", grade_level="12", exam_type="thpt_qg_2025", semester_term="THPT_QG",
            title="Toán 12 — Thi thử THPT QG 2025", subject_code="TOAN", duration_minutes=90,
            part1_count=1, part2_count=0, part3_count=0,
            scoring_rules_json={"part1_point": "10.00", "part2_point": "0", "part3_point": "0", "part2_selected_count": 0},
            max_violations=3, is_published=True, lesson_id="LES-T12-EX", created_by=inst_id,
        )
        tpl_tin = MockExamTemplate(
            exam_id="EX-TIN12-QG", course_id="TIN12", grade_level="12", exam_type="thpt_qg_2025", semester_term="THPT_QG",
            title="Tin học 12 — Thi thử THPT QG 2025", subject_code="TIN", duration_minutes=50,
            part1_count=4, part2_count=6, part3_count=0,
            scoring_rules_json={"part1_point": "1.50", "part2_point": "1.00", "part3_point": "0", "part2_selected_count": 4},
            max_violations=3, is_published=True, created_by=inst_id,
        )
        session.add_all([tpl10, tpl12, tpl_tin])
        await session.flush()

        mq_rows = []
        ord_i = 0
        for q in t10_questions:
            ord_i += 1
            part = 1 if q.question_format == "multiple_choice" else (2 if q.question_format == "true_false_4" else 3)
            wt = Decimal("0.25") if part == 1 else (Decimal("1.00") if part == 2 else Decimal("0.50"))
            mq_rows.append(MockExamQuestion(exam_id="EX-T10-GK1", question_id=q.question_id, part_number=part, order_index=ord_i, points_weight=wt, track_tag="common"))

        mq_rows.append(MockExamQuestion(exam_id="EX-T12-QG", question_id="T12-MC-01", part_number=1, order_index=1, points_weight=Decimal("10.00"), track_tag="common"))

        for ord_t, q in enumerate(tin_questions, start=1):
            part = 1 if q.question_format == "multiple_choice" else 2
            wt = Decimal("1.50") if part == 1 else Decimal("1.00")
            mq_rows.append(MockExamQuestion(exam_id="EX-TIN12-QG", question_id=q.question_id, part_number=part, order_index=ord_t, points_weight=wt, track_tag=q.track_tag))

        session.add_all(mq_rows)
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    tokens = {
        "inst": create_access_token(inst_id, "gv@thpt.edu.vn", ["instructor"]),
        "stu10": create_access_token(stu10_id, "hs10@hs.thpt.edu.vn", ["student"]),
        "stu12": create_access_token(stu12_id, "hs12@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tokens, factory

    app.dependency_overrides.clear()
    await engine.dispose()


async def test_mock_exam_filter_resume_tin_track_and_outbox(mock_exam_client) -> None:
    client, tokens, factory = mock_exam_client
    inst_h = {"Authorization": f"Bearer {tokens['inst']}"}
    h10 = {"Authorization": f"Bearer {tokens['stu10']}"}
    h12 = {"Authorization": f"Bearer {tokens['stu12']}"}

    # 1. Cannot create thpt_qg_2025 for Grade 10 (422)
    r_bad_qg = await client.post(
        "/api/v1/mock-exams",
        headers=inst_h,
        json={
            "course_id": "TOAN10",
            "grade_level": "10",
            "exam_type": "thpt_qg_2025",
            "title": "Sai chuẩn lớp 10",
            "duration_minutes": 45,
        },
    )
    assert r_bad_qg.status_code == 422

    # 2. Grade 10 student lists Midterm exams for Grade 10
    r_list_10 = await client.get("/api/v1/mock-exams?grade_level=10&exam_type=midterm", headers=h10)
    assert r_list_10.status_code == 200
    assert r_list_10.json()["suggested_grade"] == "10"
    assert [e["exam_id"] for e in r_list_10.json()["items"]] == ["EX-T10-GK1"]

    # 3. Start Grade 10 Midterm -> answer key omitted; draft + F5 resume preserves order & answers
    r_start10 = await client.post("/api/v1/mock-exams/EX-T10-GK1/start", headers=h10, json={})
    assert r_start10.status_code == 200
    s10 = r_start10.json()
    sid10 = s10["session_id"]
    assert s10["status"] == "in_progress"
    assert len(s10["questions"]) == 25
    assert "answer_key_json" not in s10["questions"][0]
    assert "explanation" not in s10["questions"][0]

    # Save draft answers for all 25 questions
    draft_10 = {}
    for q in s10["questions"]:
        if q["question_format"] == "multiple_choice":
            draft_10[q["question_id"]] = "A"
        elif q["question_format"] == "true_false_4":
            draft_10[q["question_id"]] = {"a": True, "b": False, "c": True, "d": False}
        else:
            draft_10[q["question_id"]] = "2,5"

    r_draft = await client.put(f"/api/v1/mock-exams/sessions/{sid10}/draft", headers=h10, json={"answers": draft_10})
    assert r_draft.status_code == 200

    # Simulate F5 refresh: calling /start again returns EXACT same session_id, order & saved draft!
    r_resume = await client.post("/api/v1/mock-exams/EX-T10-GK1/start", headers=h10, json={})
    assert r_resume.json()["session_id"] == sid10
    assert [q["question_id"] for q in r_resume.json()["questions"]] == [q["question_id"] for q in s10["questions"]]
    assert len(r_resume.json()["draft_answers"]) == 25

    # Submit Grade 10 Midterm -> perfect 10.00
    r_sub10 = await client.post(f"/api/v1/mock-exams/sessions/{sid10}/submit", headers=h10, json={})
    assert r_sub10.status_code == 200
    assert r_sub10.json()["status"] == "submitted"
    assert r_sub10.json()["total_score"] == 10.0

    # 4. Grade 12 Tin học track selection
    r_tin_start = await client.post("/api/v1/mock-exams/EX-TIN12-QG/start", headers=h12, json={})
    tin_sid = r_tin_start.json()["session_id"]
    # Missing selected_track -> 422 on submit
    r_tin_no_track = await client.post(f"/api/v1/mock-exams/sessions/{tin_sid}/submit", headers=h12, json={"answers": {}})
    assert r_tin_no_track.status_code == 422

    tin_ans = {f"TIN-P1-{i:02d}": "A" for i in range(1, 5)}
    for idx in (1, 2, 3, 4):  # 2 common + 2 cs_track
        tin_ans[f"TIN-P2-{idx:02d}"] = {"a": True, "b": True, "c": False, "d": False}
    r_tin_sub = await client.post(
        f"/api/v1/mock-exams/sessions/{tin_sid}/submit",
        headers=h12,
        json={"selected_track": "cs_track", "answers": tin_ans},
    )
    assert r_tin_sub.status_code == 200
    assert r_tin_sub.json()["total_score"] == 10.0

    # 5. Linked Outbox assessment_submitted + Server timeout ignores late answers
    r_t12_start = await client.post("/api/v1/mock-exams/EX-T12-QG/start", headers=h12, json={"enrollment_id": "ENR-T12-01"})
    t12_sid = r_t12_start.json()["session_id"]
    # Save WRONG answer 'B' in draft BEFORE timeout
    await client.put(f"/api/v1/mock-exams/sessions/{t12_sid}/draft", headers=h12, json={"answers": {"T12-MC-01": "B"}})

    # Expire session in DB past server deadline
    async with factory() as s:
        sess_obj = await s.get(MockExamSession, t12_sid)
        sess_obj.expires_at = datetime.now(timezone.utc) - timedelta(seconds=30)
        await s.commit()

    # Student tries to cheat by sending correct answer 'A' after expires_at
    r_late_sub = await client.post(
        f"/api/v1/mock-exams/sessions/{t12_sid}/submit",
        headers=h12,
        json={"answers": {"T12-MC-01": "A"}},
    )
    assert r_late_sub.status_code == 200
    assert r_late_sub.json()["status"] == "auto_submitted_timeout"
    assert r_late_sub.json()["total_score"] == 0.0  # Graded strictly from pre-expiry draft 'B'!

    # Check Outbox emitted schemaVersion = "1.0.0" assessment_submitted cleanly
    async with factory() as s:
        ev = (await s.execute(select(TelemetryEvent).where(TelemetryEvent.lesson_id == "LES-T12-EX"))).scalar_one()
        assert ev.event_type == "assessment_submitted"
        assert ev.schema_version == "1.0.0"
        assert ev.payload["maxScore"] == 10.0
