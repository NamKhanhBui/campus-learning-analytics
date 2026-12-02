"""Integration tests for self-registration, remember-me JWT, forgot/reset password, change password, and /auth/me profile."""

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

from app.core.security import decode_access_token, hash_password  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.lms import (  # noqa: E402
    Course,
    CourseVersion,
    InstructorProfile,
    Role,
    User,
    UserRole,
)


@pytest_asyncio.fixture()
async def auth_client(tmp_path: Path):
    db_file = tmp_path / "test_auth_flows.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst_id = uuid.uuid4()
        session.add(
            User(
                user_id=inst_id,
                email="gv.seed@thpt.edu.vn",
                password_hash=hash_password("GiaoVien@2026"),
                full_name="Cô Nguyễn Lan",
            )
        )
        await session.flush()
        session.add_all([
            UserRole(user_id=inst_id, role_id="instructor"),
            InstructorProfile(user_id=inst_id, faculty="Toán học", academic_title="Thạc sĩ"),
            Course(
                course_id="TOAN10",
                course_name="Toán 10",
                instructor_id=inst_id,
                department="Toán",
                is_published=True,
            ),
            Course(
                course_id="TOAN12",
                course_name="Toán 12",
                instructor_id=inst_id,
                department="Toán",
                is_published=True,
            ),
            CourseVersion(
                course_version_id="TOAN10-2026-KNTT",
                course_id="TOAN10",
                version_label="KNTT",
                effective_from=date(2026, 9, 5),
                is_active=True,
            ),
        ])
        await session.commit()

    async def override_get_db():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_self_register_student_auto_enrolls_and_blocks_admin(auth_client: AsyncClient):
    # Public self-registration MUST reject admin/staff roles
    bad_role = await auth_client.post(
        "/api/v1/auth/self-register",
        json={
            "email": "attacker@thpt.edu.vn",
            "password": "Password@123",
            "full_name": "Bad Actor",
            "role": "admin",
        },
    )
    assert bad_role.status_code == 422

    # Valid Grade 10 student registration succeeds & issues access token
    reg_res = await auth_client.post(
        "/api/v1/auth/self-register",
        json={
            "email": "hs.moi@hs.thpt.edu.vn",
            "password": "StudentPass@2026",
            "full_name": "Lê Hoàng Nam",
            "role": "student",
            "grade_level": "10",
            "class_name": "10A2",
            "major": "Tự nhiên",
        },
    )
    assert reg_res.status_code == 201
    token = reg_res.json()["access_token"]
    assert reg_res.json()["roles"] == ["student"]

    # Enriched /auth/me shows student_profile
    me_res = await auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    me = me_res.json()
    assert me["full_name"] == "Lê Hoàng Nam"
    assert me["student_profile"] is not None
    assert me["student_profile"]["class_name"] == "10A2"
    assert me["student_profile"]["student_code"].startswith("HS")

    # Student was auto-enrolled in Grade 10 published active course (TOAN10)
    courses_res = await auth_client.get(
        "/api/v1/portal/student/courses",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert courses_res.status_code == 200
    assert any(c["course_id"] == "TOAN10" for c in courses_res.json())

    # Duplicate email rejected cleanly with 409
    dup_res = await auth_client.post(
        "/api/v1/auth/self-register",
        json={
            "email": "hs.moi@hs.thpt.edu.vn",
            "password": "StudentPass@2026",
            "full_name": "Lê Hoàng Nam",
            "role": "student",
        },
    )
    assert dup_res.status_code == 409


@pytest.mark.asyncio
async def test_remember_me_forgot_reset_and_change_password(auth_client: AsyncClient):
    # 1. Remember me extends JWT lifetime vs standard login
    short_login = await auth_client.post(
        "/api/v1/auth/login",
        json={"email": "gv.seed@thpt.edu.vn", "password": "GiaoVien@2026", "remember_me": False},
    )
    assert short_login.status_code == 200
    long_login = await auth_client.post(
        "/api/v1/auth/login",
        json={"email": "gv.seed@thpt.edu.vn", "password": "GiaoVien@2026", "remember_me": True},
    )
    assert long_login.status_code == 200
    short_claims = decode_access_token(short_login.json()["access_token"])
    long_claims = decode_access_token(long_login.json()["access_token"])
    assert (long_claims["exp"] - long_claims["iat"]) > (short_claims["exp"] - short_claims["iat"])

    # Enriched /auth/me shows instructor_profile & assigned_courses
    me_inst = await auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {long_login.json()['access_token']}"},
    )
    assert me_inst.status_code == 200
    assert me_inst.json()["instructor_profile"]["faculty"] == "Toán học"
    assert set(me_inst.json()["assigned_courses"]) == {"TOAN10", "TOAN12"}

    # 2. Forgot password -> reset password -> single-use check
    unknown_fg = await auth_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "khongtontai@thpt.edu.vn"},
    )
    assert unknown_fg.status_code == 200
    assert unknown_fg.json()["reset_token"] is None

    fg_res = await auth_client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "gv.seed@thpt.edu.vn"},
    )
    assert fg_res.status_code == 200
    reset_token = fg_res.json()["reset_token"]
    assert reset_token

    reset_res = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={"reset_token": reset_token, "new_password": "NewResetPass@2026"},
    )
    assert reset_res.status_code == 200

    # Reusing same reset_token must fail
    reuse_res = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={"reset_token": reset_token, "new_password": "AnotherPass@2026"},
    )
    assert reuse_res.status_code == 400

    # Old password fails, new password works
    old_login = await auth_client.post(
        "/api/v1/auth/login",
        json={"email": "gv.seed@thpt.edu.vn", "password": "GiaoVien@2026"},
    )
    assert old_login.status_code == 401

    new_login = await auth_client.post(
        "/api/v1/auth/login",
        json={"email": "gv.seed@thpt.edu.vn", "password": "NewResetPass@2026"},
    )
    assert new_login.status_code == 200
    tok = new_login.json()["access_token"]

    # 3. Authenticated change password
    wrong_cp = await auth_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {tok}"},
        json={"current_password": "WrongPassword1", "new_password": "ChangedPass@2026"},
    )
    assert wrong_cp.status_code == 400

    ok_cp = await auth_client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {tok}"},
        json={"current_password": "NewResetPass@2026", "new_password": "ChangedPass@2026"},
    )
    assert ok_cp.status_code == 200

    final_login = await auth_client.post(
        "/api/v1/auth/login",
        json={"email": "gv.seed@thpt.edu.vn", "password": "ChangedPass@2026"},
    )
    assert final_login.status_code == 200
