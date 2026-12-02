"""Integration tests for Multi-Grade (10, 11, 12) Practice Arena API (Task 4)."""

from __future__ import annotations

import sys
import uuid
from datetime import date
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
from app.models.exam_2025 import BankQuestion  # noqa: E402
from app.models.lms import Course, CourseVersion, Module, Role, StudentProfile, User, UserRole  # noqa: E402


@pytest_asyncio.fixture()
async def practice_client(tmp_path: Path):
    db_file = tmp_path / "test_practice.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst_id = uuid.uuid4()
        stu1_id = uuid.uuid4()
        stu2_id = uuid.uuid4()
        session.add_all([
            User(user_id=inst_id, email="gv@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Toán"),
            User(user_id=stu1_id, email="hs10@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Nguyễn An (10A1)"),
            User(user_id=stu2_id, email="hs12@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Trần Bình (12A1)"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=inst_id, role_id="instructor"),
            UserRole(user_id=stu1_id, role_id="student"),
            UserRole(user_id=stu2_id, role_id="student"),
            StudentProfile(user_id=stu1_id, student_code="HS26-10A1-001", cohort="K2026", major="Tự nhiên", class_name="10A1"),
            StudentProfile(user_id=stu2_id, student_code="HS26-12A1-001", cohort="K2024", major="Tự nhiên", class_name="12A1"),
            Course(course_id="TOAN10", course_name="Toán 10", instructor_id=inst_id, department="Toán", is_published=True),
            Course(course_id="TOAN12", course_name="Toán 12", instructor_id=inst_id, department="Toán", is_published=True),
            CourseVersion(course_version_id="TOAN10-2026-KNTT", course_id="TOAN10", version_label="KNTT", effective_from=date(2026, 9, 5), is_active=True),
            Module(module_id="MOD-T10-BAI1", course_version_id="TOAN10-2026-KNTT", title="Bài 1: Tập hợp", order_index=1),
        ])
        await session.flush()

        # Seed Grade 10 & Grade 12 questions covering all 3 formats + module + 4 difficulty levels
        session.add_all([
            BankQuestion(
                question_id="PR-10-MC",
                course_id="TOAN10",
                grade_level="10",
                module_id="MOD-T10-BAI1",
                topic="Tập hợp",
                difficulty="recognition",
                question_format="multiple_choice",
                track_tag="common",
                stem="Giao của {1,2} và {2,3} là:",
                metadata_json={"options": [{"key": k, "text": t} for k, t in zip(("A", "B", "C", "D"), ("{2}", "{1}", "{3}", "{1,2,3}"))]},
                answer_key_json={"correct_key": "A"},
                explanation="Phần tử chung duy nhất là 2.",
                created_by=inst_id,
            ),
            BankQuestion(
                question_id="PR-10-TF",
                course_id="TOAN10",
                grade_level="10",
                module_id=None,
                topic="Hàm số bậc hai",
                difficulty="comprehension",
                question_format="true_false_4",
                track_tag="common",
                stem="Cho y = x^2 - 2x + 1:",
                metadata_json={"statements": [{"key": k, "text": f"Ý {k}"} for k in ("a", "b", "c", "d")]},
                answer_key_json={"statements": {"a": True, "b": False, "c": True, "d": False}},
                explanation="y = (x - 1)^2 có đỉnh (1; 0).",
                created_by=inst_id,
            ),
            BankQuestion(
                question_id="PR-10-HA",
                course_id="TOAN10",
                grade_level="10",
                module_id="MOD-T10-BAI1",
                topic="Tập hợp",
                difficulty="high_application",
                question_format="multiple_choice",
                track_tag="common",
                stem="Số tập con của tập gồm 3 phần tử là:",
                metadata_json={"options": [{"key": k, "text": t} for k, t in zip(("A", "B", "C", "D"), ("8", "6", "4", "3"))]},
                answer_key_json={"correct_key": "A"},
                explanation="2^3 = 8 tập con.",
                created_by=inst_id,
            ),
            BankQuestion(
                question_id="PR-12-SA",
                course_id="TOAN12",
                grade_level="12",
                topic="Tích phân",
                difficulty="application",
                question_format="short_answer",
                track_tag="common",
                stem="Giá trị -5/2 viết dạng thập phân:",
                metadata_json={"unit": "", "max_length": 4},
                answer_key_json={"accepted_values": ["-2,5", "-2.5"], "numeric_tolerance": 0.0},
                explanation="-5/2 = -2,5.",
                created_by=inst_id,
            ),
        ])
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    tokens = {
        "stu1": create_access_token(stu1_id, "hs10@hs.thpt.edu.vn", ["student"]),
        "stu2": create_access_token(stu2_id, "hs12@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tokens

    app.dependency_overrides.clear()
    await engine.dispose()


async def test_practice_filters_instant_check_and_wrong_retry(practice_client) -> None:
    client, tokens = practice_client
    h1 = {"Authorization": f"Bearer {tokens['stu1']}"}
    h2 = {"Authorization": f"Bearer {tokens['stu2']}"}

    # 1. Filters detect grade 10 student's suggested grade & list courses + modules across grades
    r_filt = await client.get("/api/v1/practice/filters?grade_level=10", headers=h1)
    assert r_filt.status_code == 200
    fjson = r_filt.json()
    assert fjson["suggested_grade"] == "10"
    assert any(c["course_id"] == "TOAN10" and c["question_count"] == 3 for c in fjson["courses"])
    assert any(m["module_id"] == "MOD-T10-BAI1" and m["question_count"] == 2 for m in fjson["modules"])

    # Filter by module_id AND difficulty ('high_application')
    r_mod_ha = await client.post(
        "/api/v1/practice/sessions",
        headers=h1,
        json={"grade_level": "10", "course_id": "TOAN10", "module_id": "MOD-T10-BAI1", "difficulty": "high_application"},
    )
    assert r_mod_ha.status_code == 201
    assert [q["question_id"] for q in r_mod_ha.json()["questions"]] == ["PR-10-HA"]

    # 2. Start Grade 10 session on recognition + comprehension (2 questions): NO answer_key_json or explanation leaked
    r_start = await client.post(
        "/api/v1/practice/sessions",
        headers=h1,
        json={"grade_level": "10", "course_id": "TOAN10", "mode": "standard", "limit": 10},
    )
    assert r_start.status_code == 201
    sdata = r_start.json()
    sid = sdata["session_id"]
    assert sdata["total_questions"] == 3
    for q in sdata["questions"]:
        assert "answer_key_json" not in q
        assert "explanation" not in q

    # 3. Check wrong on PR-10-MC and partial (3/4 -> 0.50) on PR-10-TF
    r_chk1 = await client.post(
        f"/api/v1/practice/sessions/{sid}/check",
        headers=h1,
        json={"question_id": "PR-10-MC", "answer": "B"},
    )
    assert r_chk1.status_code == 200
    assert r_chk1.json()["is_correct"] is False
    assert r_chk1.json()["correct_answer"] == "A"
    assert "2" in r_chk1.json()["explanation"]

    r_chk2 = await client.post(
        f"/api/v1/practice/sessions/{sid}/check",
        headers=h1,
        json={"question_id": "PR-10-TF", "answer": {"a": True, "b": False, "c": True, "d": True}},
    )
    assert r_chk2.status_code == 200
    assert r_chk2.json()["partial_score"] == 0.5
    assert r_chk2.json()["is_correct"] is False  # only 3/4 correct

    # 4. Another student cannot access or submit to stu1's practice session (403 Forbidden)
    r_other = await client.post(
        f"/api/v1/practice/sessions/{sid}/check",
        headers=h2,
        json={"question_id": "PR-10-MC", "answer": "A"},
    )
    assert r_other.status_code == 403

    # 5. Finish summary
    r_fin = await client.post(f"/api/v1/practice/sessions/{sid}/finish", headers=h1)
    assert r_fin.status_code == 200
    assert r_fin.json()["total_questions"] == 3

    # 6. Start wrong_retry session -> only pulls wrong questions, then answering correctly clears wrong_count!
    r_retry = await client.post(
        "/api/v1/practice/sessions",
        headers=h1,
        json={"grade_level": "10", "course_id": "TOAN10", "mode": "wrong_retry", "limit": 10},
    )
    assert r_retry.status_code == 201
    retry_qs = r_retry.json()["questions"]
    assert {q["question_id"] for q in retry_qs} == {"PR-10-MC", "PR-10-TF"}

    retry_sid = r_retry.json()["session_id"]
    await client.post(
        f"/api/v1/practice/sessions/{retry_sid}/check",
        headers=h1,
        json={"question_id": "PR-10-MC", "answer": "A"},
    )
    r_filt_after = await client.get("/api/v1/practice/filters?grade_level=10", headers=h1)
    # Only PR-10-TF remains wrong now (PR-10-MC's latest answer is True)
    assert r_filt_after.json()["total_wrong_questions"] == 1

    # 7. Grade 12 short_answer accepts comma format "-2,5"
    r_s12 = await client.post(
        "/api/v1/practice/sessions",
        headers=h2,
        json={"grade_level": "12", "course_id": "TOAN12", "question_format": "short_answer"},
    )
    assert r_s12.status_code == 201
    s12_id = r_s12.json()["session_id"]
    r_sa = await client.post(
        f"/api/v1/practice/sessions/{s12_id}/check",
        headers=h2,
        json={"question_id": "PR-12-SA", "answer": "-2,5"},
    )
    assert r_sa.status_code == 200
    assert r_sa.json()["is_correct"] is True
