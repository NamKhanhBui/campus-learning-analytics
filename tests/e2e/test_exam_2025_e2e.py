"""End-to-end verification of Grades 10-12 Practice, Interactive Video, Mock Exams & Anti-AI-Slop UI Rules."""

from __future__ import annotations

import re
import sys
import uuid
from datetime import date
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
    MockExamTemplate,
    VideoCheckpoint,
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
    VideoAsset,
)
from database.seeds.seed_exam_2025 import build_seed_dataset  # noqa: E402


def test_new_exam_2025_and_video_ui_files_exist_and_follow_design_rules() -> None:
    """Verify all Phase 2 & 3 Next.js pages/components exist and pass .antigravity/rules.md checks."""
    web_src = ROOT_DIR / "apps" / "lms-web" / "src"
    required_files = [
        web_src / "components" / "exam" / "question-renderer-2025.tsx",
        web_src / "components" / "student" / "video-lesson-player.tsx",
        web_src / "components" / "instructor" / "video-checkpoint-panel.tsx",
        web_src / "components" / "layout" / "user-profile-modal.tsx",
        web_src / "components" / "auth" / "login-form.tsx",
        web_src / "components" / "ui" / "page-header.tsx",
        web_src / "components" / "home" / "nk-homepage.tsx",
        web_src / "components" / "home" / "home-data.ts",
        web_src / "components" / "home" / "home.css",
        web_src / "app" / "page.tsx",
        web_src / "lib" / "use-exam-proctoring.ts",
        web_src / "app" / "student" / "practice" / "page.tsx",
        web_src / "app" / "student" / "mock-exams" / "page.tsx",
        web_src / "app" / "student" / "mock-exams" / "[sessionId]" / "page.tsx",
        web_src / "app" / "instructor" / "exams" / "page.tsx",
        web_src / "app" / "instructor" / "grades" / "page.tsx",
    ]
    emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
    forbidden = ["bg-gradient-", "from-purple", "to-purple", "shadow-lg", "shadow-xl", "dark:"]

    for fpath in required_files:
        assert fpath.exists(), f"Missing frontend deliverable: {fpath}"
        content = fpath.read_text(encoding="utf-8")
        assert not emoji_re.search(content), f"Emoji found in {fpath}"
        for pat in forbidden:
            assert pat not in content, f"Forbidden design pattern '{pat}' found in {fpath}"

    # Verify horizontal navbar, stylized NK monogram logo, NK LEARNING title, and footer
    nk_brand = (web_src / "components" / "layout" / "nk-brand.tsx").read_text(encoding="utf-8")
    assert "NK LEARNING" in nk_brand
    assert "<svg" in nk_brand

    app_shell = (web_src / "components" / "layout" / "app-shell.tsx").read_text(encoding="utf-8")
    assert "Học qua Video" in app_shell
    assert "Luyện tập" in app_shell
    assert "Luyện thi" in app_shell
    assert "<header" in app_shell
    assert "<footer" in app_shell
    assert "NkBrandLogo" in app_shell
    assert "hotro@nklearning.edu.vn" in app_shell
    assert '"/student/learn"' in app_shell
    assert "/student/practice" in app_shell
    assert "/student/mock-exams" in app_shell
    assert "/instructor/exams" in app_shell
    assert "/instructor/grades" in app_shell
    assert "Bảng điểm" in app_shell
    assert "aria-current" in app_shell
    assert "bg-[#1E3A8A] text-white" in app_shell
    # Ensure no cross-portal switcher buttons exist and header navigation does not overlap
    assert "Cổng Học sinh" not in app_shell
    assert "Cổng Giáo viên" not in app_shell
    assert "Sang Cổng" not in app_shell
    assert "shrink-0" in app_shell
    assert "whitespace-nowrap" in app_shell
    assert "UserProfileModal" in app_shell
    assert "Xem thông tin tài khoản" in app_shell

    login_form_tsx = (web_src / "components" / "auth" / "login-form.tsx").read_text(encoding="utf-8")
    assert "Đăng ký tài khoản" in login_form_tsx
    assert "Quên mật khẩu?" in login_form_tsx
    assert "Ghi nhớ tài khoản" in login_form_tsx
    assert "/auth/forgot-password" in login_form_tsx
    assert "/auth/reset-password" in login_form_tsx

    profile_modal_tsx = (web_src / "components" / "layout" / "user-profile-modal.tsx").read_text(encoding="utf-8")
    assert 'role="dialog"' in profile_modal_tsx
    assert "Thông tin tài khoản" in profile_modal_tsx
    assert "Đổi mật khẩu" in profile_modal_tsx
    assert "/auth/change-password" in profile_modal_tsx
    # Regression guard against infinite refreshMe / tab-reset loop on UserProfileModal & AppShell
    assert "[open, refreshMe, onClose]" not in profile_modal_tsx
    assert "}, [open]);" in profile_modal_tsx
    assert "closeProfile" in app_shell

    inst_students_tsx = (web_src / "app" / "instructor" / "students" / "page.tsx").read_text(encoding="utf-8")
    assert "userId" in inst_students_tsx

    # Verify Hallmark THPT Homepage: tokens, overflow-x: clip, subject picker & exam roadmap
    globals_css = (web_src / "app" / "globals.css").read_text(encoding="utf-8")
    assert globals_css.lstrip().startswith("/* Hallmark")
    assert "overflow-x: clip;" in globals_css
    assert "scroll-padding-top:" in globals_css
    assert "prefers-reduced-motion: reduce" in globals_css
    assert ":focus-visible" in globals_css

    input_tsx = (web_src / "components" / "ui" / "input.tsx").read_text(encoding="utf-8")
    assert "text-base" in input_tsx and "sm:text-sm" in input_tsx
    renderer_tsx = (web_src / "components" / "exam" / "question-renderer-2025.tsx").read_text(encoding="utf-8")
    assert "overflow-x-auto" in renderer_tsx
    assert "overscroll-contain" in app_shell
    assert "overscroll-contain" in profile_modal_tsx

    home_tsx = (web_src / "components" / "home" / "nk-homepage.tsx").read_text(encoding="utf-8")
    home_css = (web_src / "components" / "home" / "home.css").read_text(encoding="utf-8")
    assert "transition: all" not in home_css
    assert "Khối 10" not in home_css
    assert "#chon-mon" in home_tsx
    assert "#lo-trinh" in home_tsx
    assert "#cau-truc-2025" in home_tsx
    assert "Chọn khối lớp và môn học" in home_tsx
    assert "Lộ trình ôn thi ba chặng" in home_tsx
    assert 'data-slot="hero"' in home_tsx
    assert re.findall(r"#[0-9a-fA-F]{3,8}", home_tsx) == []
    assert re.findall(r"#[0-9a-fA-F]{3,8}", home_css) == []
    assert "·" not in home_tsx

    grades_tsx = (web_src / "app" / "instructor" / "grades" / "page.tsx").read_text(encoding="utf-8")
    assert "/portal/instructor/gradebook" in grades_tsx
    assert "Làm mới ngay" in grades_tsx
    assert "15000" in grades_tsx
    assert "#15803D" not in grades_tsx

    # Cross-page design tokens, color hygiene & PageHeader unification across Student + Instructor portals
    globals_lower = globals_css.lower()
    for required_token in (
        "--color-accent: #1e3a8a;",
        "--color-accent-border: #bfdbfe;",
        "--color-success: #047857;",
        "--color-success-bg: #ecfdf5;",
        "--color-success-border: #a7f3d0;",
        "--color-warning: #b45309;",
        "--color-warning-border: #fde68a;",
        "--color-danger: #b91c1c;",
        "--color-danger-border: #fecaca;",
        "--shadow-card:",
    ):
        assert required_token in globals_lower, f"Missing :root token '{required_token}' in lms-web/globals.css"

    for fpath in web_src.rglob("*.tsx"):
        txt = fpath.read_text(encoding="utf-8")
        lower_txt = txt.lower()
        for off_green in ("#15803d", "#f0fdf4", "#bbf7d0", "#065f46"):
            assert off_green not in lower_txt, f"Off-token green '{off_green}' in {fpath}"
        assert "uppercase tracking-wide" not in txt, f"Tracked-caps class in {fpath}"
        assert "transition-all" not in txt, f"transition-all in {fpath}"

    for rel_page in (
        "app/student/courses/page.tsx",
        "app/student/practice/page.tsx",
        "app/student/mock-exams/page.tsx",
        "app/instructor/curriculum/page.tsx",
        "app/instructor/exams/page.tsx",
        "app/instructor/grades/page.tsx",
        "app/instructor/students/page.tsx",
    ):
        p_txt = (web_src / rel_page).read_text(encoding="utf-8")
        assert "<PageHeader" in p_txt, f"Missing PageHeader in {rel_page}"
        assert "max-w-7xl space-y-6" in p_txt, f"Expected max-w-7xl space-y-6 container in {rel_page}"

    for focused_page in (
        "app/student/learn/[courseVersionId]/page.tsx",
        "app/student/mock-exams/[sessionId]/page.tsx",
        "app/student/quiz/[quizId]/page.tsx",
    ):
        f_txt = (web_src / focused_page).read_text(encoding="utf-8")
        assert "<h1" in f_txt, f"Missing semantic <h1> in {focused_page}"
        assert "max-w-7xl" in f_txt, f"Expected max-w-7xl container in {focused_page}"

    # Verify Practice Arena supports module/lesson filtering, 4 difficulty levels, and instant auto-check
    practice_tsx = (web_src / "app" / "student" / "practice" / "page.tsx").read_text(encoding="utf-8")
    assert "Nhận biết" in practice_tsx
    assert "Thông hiểu" in practice_tsx
    assert "Vận dụng" in practice_tsx
    assert "Vận dụng cao" in practice_tsx
    assert "handleAnswerChangeAndInstantCheck" in practice_tsx

    # Verify Mock Exam Room displays a Modal Confirmation Popup before transitioning to score screen
    exam_room_tsx = (web_src / "app" / "student" / "mock-exams" / "[sessionId]" / "page.tsx").read_text(encoding="utf-8")
    assert 'role="dialog"' in exam_room_tsx
    assert 'aria-modal="true"' in exam_room_tsx
    assert "Xác nhận nộp bài thi" in exam_room_tsx

    # Verify Instructor Exams Portal supports Chapter/Lesson Practice + Manual & Word/PDF import
    inst_exams_tsx = (web_src / "app" / "instructor" / "exams" / "page.tsx").read_text(encoding="utf-8")
    assert "Cách 1: Gõ tay từng câu" in inst_exams_tsx
    assert "Cách 2: Nhập file Word / PDF" in inst_exams_tsx
    assert "Cách 2: Tải lên file Word / PDF" in inst_exams_tsx
    assert "/question-bank/import/parse-document" in inst_exams_tsx
    assert "/question-bank/bulk" in inst_exams_tsx
    assert "/mock-exams/import-document" in inst_exams_tsx
    assert "Gắn vào Chương" in inst_exams_tsx
    assert "Gắn vào Bài học" in inst_exams_tsx


@pytest_asyncio.fixture()
async def full_e2e_client(tmp_path: Path):
    db_file = tmp_path / "e2e_full_2025.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst_id = uuid.uuid4()
        stu12_id = uuid.uuid4()
        session.add_all([
            User(user_id=inst_id, email="gv@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="Thầy Toán"),
            User(user_id=stu12_id, email="hs12@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Học Sinh 12A1"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=inst_id, role_id="instructor"),
            UserRole(user_id=stu12_id, role_id="student"),
            StudentProfile(user_id=stu12_id, student_code="HS26-12A1-001", cohort="K2024", major="Tự nhiên", class_name="12A1"),
            Course(course_id="TOAN12", course_name="Toán 12", instructor_id=inst_id, department="Toán", is_published=True),
            CourseVersion(course_version_id="TOAN12-2026-KNTT", course_id="TOAN12", version_label="KNTT", effective_from=date(2026, 9, 5), is_active=True),
            Module(module_id="MOD-12-1", course_version_id="TOAN12-2026-KNTT", title="Giải tích 12", order_index=1),
            Lesson(lesson_id="LES-12-VID", module_id="MOD-12-1", title="Cực trị hàm số", lesson_type="video", order_index=1, is_mandatory=True),
            Lesson(lesson_id="LES-12-QZ", module_id="MOD-12-1", title="Thi thử Tổng hợp", lesson_type="quiz", order_index=2, is_mandatory=True),
            VideoAsset(video_id="VID-12-01", lesson_id="LES-12-VID", duration_seconds=600, stream_url="https://cdn.thpt.edu.vn/12.m3u8"),
            Enrollment(enrollment_id="ENR-12-001", student_id=stu12_id, course_id="TOAN12", course_version_id="TOAN12-2026-KNTT", status="active"),
        ])
        await session.flush()

        dataset = build_seed_dataset(
            {"TOAN12": {"course_name": "Toán 12", "instructor_id": inst_id}},
            {"TOAN12": "VID-12-01"},
            {"TOAN12": "LES-12-QZ"},
        )
        for q in dataset["bank_questions"]:
            session.add(BankQuestion(**q))
        await session.flush()
        for t in dataset["mock_exam_templates"]:
            session.add(MockExamTemplate(**t))
        await session.flush()
        for mq in dataset["mock_exam_questions"]:
            session.add(MockExamQuestion(**mq))
        for cp in dataset["video_checkpoints"]:
            session.add(VideoCheckpoint(**cp))
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    tokens = {
        "inst": create_access_token(inst_id, "gv@thpt.edu.vn", ["instructor"]),
        "stu": create_access_token(stu12_id, "hs12@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tokens, factory

    app.dependency_overrides.clear()
    await engine.dispose()


async def test_e2e_video_checkpoint_practice_mock_exam_to_outbox(full_e2e_client) -> None:
    """Exercise the seeded Grade 12 flow end-to-end: Video Checkpoint -> Practice -> THPT 2025 Mock Exam -> Outbox."""
    client, tokens, factory = full_e2e_client
    stu_h = {"Authorization": f"Bearer {tokens['stu']}"}
    inst_h = {"Authorization": f"Bearer {tokens['inst']}"}

    # 1. Open course tree & complete seeded Prep-style video checkpoint at 15s
    r_tree = await client.get("/api/v1/portal/course-versions/TOAN12-2026-KNTT/tree", headers=stu_h)
    assert r_tree.status_code == 200
    cps = r_tree.json()["modules"][0]["lessons"][0]["video"]["checkpoints"]
    assert len(cps) == 2
    cp1_id = cps[0]["checkpoint_id"]

    r_cp = await client.post(f"/api/v1/video-checkpoints/{cp1_id}/attempt", headers=stu_h, json={"answer": "A"})
    assert r_cp.status_code == 200
    assert r_cp.json()["can_resume"] is True

    # 2. Practice Arena session in Grade 12 Toán
    r_prac = await client.post(
        "/api/v1/practice/sessions",
        headers=stu_h,
        json={"grade_level": "12", "course_id": "TOAN12", "limit": 5},
    )
    assert r_prac.status_code == 201
    assert r_prac.json()["total_questions"] == 5

    # 3. Full Grade 12 THPT QG 2025 Mock Exam (22 questions = 12 + 4 + 6)
    r_start = await client.post("/api/v1/mock-exams/EX-TOAN12-THPT2025-01/start", headers=stu_h, json={})
    assert r_start.status_code == 200
    sess_id = r_start.json()["session_id"]
    assert len(r_start.json()["questions"]) == 22

    r_sub = await client.post(f"/api/v1/mock-exams/sessions/{sess_id}/submit", headers=stu_h, json={"answers": {}})
    assert r_sub.status_code == 200
    assert r_sub.json()["status"] == "submitted"

    # 4. Instructor can monitor the submitted exam session
    r_mon = await client.get("/api/v1/mock-exams/EX-TOAN12-THPT2025-01/sessions", headers=inst_h)
    assert r_mon.status_code == 200
    assert len(r_mon.json()["sessions"]) == 1

    # 5. Outbox received strictly valid schemaVersion 1.0.0 assessment_submitted
    async with factory() as s:
        evs = (await s.execute(select(TelemetryEvent))).scalars().all()
        assert len(evs) == 1
        assert evs[0].event_type == "assessment_submitted"
        assert evs[0].schema_version == "1.0.0"
        assert evs[0].payload["maxScore"] == 10.0
