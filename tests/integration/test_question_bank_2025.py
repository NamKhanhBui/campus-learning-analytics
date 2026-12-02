"""Integration & RBAC tests for Grade 10-12 Question Bank CRUD API (Task 3)."""

from __future__ import annotations

import os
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
from app.models.lms import Course, CourseVersion, Role, StudentProfile, User, UserRole  # noqa: E402


@pytest_asyncio.fixture()
async def bank_client(tmp_path: Path):
    db_file = tmp_path / "test_bank.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for role_id in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=role_id, description=role_id))

        admin_id = uuid.uuid4()
        inst_math_id = uuid.uuid4()
        inst_phys_id = uuid.uuid4()
        stu_id = uuid.uuid4()

        session.add_all([
            User(user_id=admin_id, email="admin@thpt.edu.vn", password_hash=hash_password("QuanTri@2026"), full_name="Admin"),
            User(user_id=inst_math_id, email="gv.toan@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Toán"),
            User(user_id=inst_phys_id, email="gv.ly@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Lý"),
            User(user_id=stu_id, email="hs@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Học Sinh 10"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=admin_id, role_id="admin"),
            UserRole(user_id=inst_math_id, role_id="instructor"),
            UserRole(user_id=inst_phys_id, role_id="instructor"),
            UserRole(user_id=stu_id, role_id="student"),
            StudentProfile(
                user_id=stu_id,
                student_code="HS26-10A1-001",
                cohort="K2026",
                major="Tự nhiên",
                class_name="10A1",
            ),
            Course(course_id="TOAN10", course_name="Toán 10", instructor_id=inst_math_id, department="Toán - Tin", is_published=True),
            Course(course_id="TOAN12", course_name="Toán 12", instructor_id=inst_math_id, department="Toán - Tin", is_published=True),
            Course(course_id="LY11", course_name="Vật lý 11", instructor_id=inst_phys_id, department="KHTN", is_published=True),
            CourseVersion(course_version_id="TOAN10-2026-KNTT", course_id="TOAN10", version_label="KNTT", effective_from=date(2026, 9, 5), is_active=True),
        ])
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    tokens = {
        "admin": create_access_token(admin_id, "admin@thpt.edu.vn", ["admin"]),
        "inst_math": create_access_token(inst_math_id, "gv.toan@thpt.edu.vn", ["instructor"]),
        "inst_phys": create_access_token(inst_phys_id, "gv.ly@thpt.edu.vn", ["instructor"]),
        "student": create_access_token(stu_id, "hs@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tokens

    app.dependency_overrides.clear()
    await engine.dispose()


async def test_question_bank_rbac_validation_and_crud(bank_client) -> None:
    client, tokens = bank_client
    math_headers = {"Authorization": f"Bearer {tokens['inst_math']}"}
    phys_headers = {"Authorization": f"Bearer {tokens['inst_phys']}"}
    stu_headers = {"Authorization": f"Bearer {tokens['student']}"}

    # 1. Student is forbidden from reading or mutating question-bank admin endpoints (protects answer_key_json)
    r_stu_list = await client.get("/api/v1/question-bank", headers=stu_headers)
    assert r_stu_list.status_code == 403
    r_stu_post = await client.post("/api/v1/question-bank", headers=stu_headers, json={})
    assert r_stu_post.status_code == 403

    # 2. Instructor creates Part I (Grade 10), Part II (Grade 12), Part III (Grade 12) in own courses
    q_mc = {
        "course_id": "TOAN10",
        "grade_level": "10",
        "topic": "Mệnh đề tập hợp",
        "difficulty": "recognition",
        "question_format": "multiple_choice",
        "stem": "Số phần tử của tập A = {1, 3, 5} là:",
        "metadata_json": {"options": [{"key": k, "text": txt} for k, txt in zip(("A", "B", "C", "D"), ("3", "2", "4", "1"))]},
        "answer_key_json": {"correct_key": "A"},
        "explanation": "Tập A gồm 3 phần tử.",
    }
    r_mc = await client.post("/api/v1/question-bank", headers=math_headers, json=q_mc)
    assert r_mc.status_code == 201, r_mc.text
    mc_id = r_mc.json()["question_id"]

    q_tf = {
        "course_id": "TOAN12",
        "grade_level": "12",
        "topic": "Khảo sát hàm số",
        "difficulty": "comprehension",
        "question_format": "true_false_4",
        "stem": "Cho y = x^2 - 2x. Xét các mệnh đề:",
        "metadata_json": {"statements": [{"key": k, "text": f"Ý {k}"} for k in ("a", "b", "c", "d")]},
        "answer_key_json": {"statements": {"a": True, "b": False, "c": True, "d": False}},
        "explanation": "y' = 2x - 2.",
    }
    r_tf = await client.post("/api/v1/question-bank", headers=math_headers, json=q_tf)
    assert r_tf.status_code == 201

    q_sa = {
        "course_id": "TOAN12",
        "grade_level": "12",
        "topic": "Tích phân",
        "difficulty": "application",
        "question_format": "short_answer",
        "stem": "Tính 5/2 theo số thập phân:",
        "metadata_json": {"unit": "", "max_length": 4},
        "answer_key_json": {"accepted_values": ["2,5", "2.5"], "numeric_tolerance": 0.0},
        "explanation": "5/2 = 2,5.",
    }
    r_sa = await client.post("/api/v1/question-bank", headers=math_headers, json=q_sa)
    assert r_sa.status_code == 201

    # 3. Instructor from Physics cannot create or edit Math questions (403 Forbidden)
    r_cross = await client.post("/api/v1/question-bank", headers=phys_headers, json=q_mc)
    assert r_cross.status_code == 403
    r_cross_patch = await client.patch(f"/api/v1/question-bank/{mc_id}", headers=phys_headers, json={"topic": "Hack"})
    assert r_cross_patch.status_code == 403

    # 4. Validation errors return 422
    bad_tf = {
        **q_tf,
        "metadata_json": {"statements": [{"key": "a", "text": "1"}, {"key": "b", "text": "2"}]},
    }
    r_bad_tf = await client.post("/api/v1/question-bank", headers=math_headers, json=bad_tf)
    assert r_bad_tf.status_code == 422

    bad_sa = {**q_sa, "answer_key_json": {"accepted_values": ["12345"]}}
    r_bad_sa = await client.post("/api/v1/question-bank", headers=math_headers, json=bad_sa)
    assert r_bad_sa.status_code == 422

    # 5. Filtering by grade_level=10 vs grade_level=12 and question_format
    r_list_10 = await client.get("/api/v1/question-bank?grade_level=10", headers=math_headers)
    assert r_list_10.status_code == 200
    assert len(r_list_10.json()["items"]) == 1
    assert r_list_10.json()["items"][0]["course_id"] == "TOAN10"

    r_list_12_sa = await client.get("/api/v1/question-bank?grade_level=12&question_format=short_answer", headers=math_headers)
    assert r_list_12_sa.status_code == 200
    assert len(r_list_12_sa.json()["items"]) == 1

    # 6. Patch and soft-delete by owning instructor
    r_patch = await client.patch(f"/api/v1/question-bank/{mc_id}", headers=math_headers, json={"topic": "Tập hợp số thực"})
    assert r_patch.status_code == 200
    assert r_patch.json()["topic"] == "Tập hợp số thực"

    r_del = await client.delete(f"/api/v1/question-bank/{mc_id}", headers=math_headers)
    assert r_del.status_code == 200
    r_list_10_after = await client.get("/api/v1/question-bank?grade_level=10", headers=math_headers)
    assert len(r_list_10_after.json()["items"]) == 0
