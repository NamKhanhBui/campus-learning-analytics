"""End-to-end tests for Phase B1.2 (Student Learning Flow -> Outbox -> data/raw/ batch & UI Rules Audit)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "apps" / "lms-api"))
sys.path.insert(0, str(ROOT_DIR))

from app.core.security import hash_password  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.lms import Role, StudentProfile, TelemetryEvent, User, UserRole  # noqa: E402
from database.exports.export_outbox import write_bronze_batch_atomic  # noqa: E402


@pytest_asyncio.fixture()
async def e2e_session_factory(tmp_path: Path):
    db_file = tmp_path / "e2e_b1_2.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for role_id in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=role_id, description=role_id))

        inst_id = uuid.uuid4()
        stu_id = uuid.uuid4()
        session.add_all([
            User(user_id=inst_id, email="gv.toan01@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="Thầy Trần Đức Minh"),
            User(user_id=stu_id, email="hs26-12a1-001@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Nguyễn Minh Quân"),
        ])
        await session.flush()
        session.add_all([
            UserRole(user_id=inst_id, role_id="instructor"),
            UserRole(user_id=stu_id, role_id="student"),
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
        yield factory, {"inst_id": inst_id, "stu_id": stu_id}
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


def test_anti_ai_slop_rules_and_sdk_contract() -> None:
    """Audit all lms-web files against .antigravity/rules.md and Telemetry SDK requirements."""
    web_src = ROOT_DIR / "apps" / "lms-web" / "src"
    files = list(web_src.rglob("*.ts")) + list(web_src.rglob("*.tsx")) + list(web_src.rglob("*.css"))
    assert len(files) >= 18

    emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
    forbidden_patterns = [
        "bg-gradient-",
        "from-purple",
        "to-purple",
        "from-indigo",
        "from-violet",
        "rounded-2xl",
        "rounded-3xl",
        "shadow-lg",
        "shadow-xl",
        "shadow-2xl",
        "dark:",
    ]

    for f in files:
        content = f.read_text(encoding="utf-8")
        assert not emoji_re.search(content), f"Emoji found in {f}"
        for pat in forbidden_patterns:
            assert pat not in content, f"Forbidden Anti-AI-Slop token '{pat}' found in {f}"

    layout_tsx = (web_src / "app" / "layout.tsx").read_text(encoding="utf-8")
    assert "Be_Vietnam_Pro" in layout_tsx
    assert "JetBrains_Mono" in layout_tsx
    assert "#FAFAFA" in layout_tsx

    app_shell = (web_src / "components" / "layout" / "app-shell.tsx").read_text(encoding="utf-8")
    assert "<header" in app_shell
    assert "<footer" in app_shell
    assert "NkBrandLogo" in app_shell
    assert "strokeWidth={1.5}" in app_shell

    sdk_client = (web_src / "lib" / "telemetry-sdk" / "client.ts").read_text(encoding="utf-8")
    for ev_type in ("lesson_opened", "video_progress", "question_answered", "assessment_submitted", "lesson_completed"):
        assert ev_type in sdk_client
    assert 'schemaVersion: "1.0.0"' in sdk_client
    assert "submitQuizWithTelemetry" in sdk_client

    quiz_page = (web_src / "app" / "student" / "quiz" / "[quizId]" / "page.tsx").read_text(encoding="utf-8")
    assert "handleSelectOption" in quiz_page
    assert "submitQuizWithTelemetry" in quiz_page


@pytest.mark.asyncio
async def test_student_learning_flow_to_raw_batch_export(e2e_session_factory) -> None:
    """E2E: Student login -> Courses -> Watch video (heartbeat + idempotent retry) -> Submit quiz -> Export data/raw/."""
    factory, ids = e2e_session_factory
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Instructor sets up TOAN12 (Kết nối tri thức) + video + 2-question quiz + enrollment
        inst_res = await client.post("/api/v1/auth/login", json={"email": "gv.toan01@thpt.edu.vn", "password": "GiaoVien@2026"})
        assert inst_res.status_code == 200
        inst_h = {"Authorization": f"Bearer {inst_res.json()['access_token']}"}

        await client.post("/api/v1/courses", json={
            "course_id": "TOAN12",
            "course_name": "Toán 12 — Giải tích & Hình học Không gian Oxyz",
            "instructor_id": str(ids["inst_id"]),
            "department": "Tổ Toán - Tin",
            "is_published": True,
        }, headers=inst_h)
        await client.post("/api/v1/course-versions", json={
            "course_version_id": "TOAN12-2026-KNTT",
            "course_id": "TOAN12",
            "version_label": "Kết nối tri thức",
            "effective_from": "2026-09-05",
            "is_active": True,
        }, headers=inst_h)
        await client.post("/api/v1/modules", json={
            "module_id": "MOD-E2E-01",
            "course_version_id": "TOAN12-2026-KNTT",
            "title": "Chương 1: Ứng dụng đạo hàm",
            "order_index": 1,
        }, headers=inst_h)
        await client.post("/api/v1/lessons", json={
            "lesson_id": "LES-E2E-VID",
            "module_id": "MOD-E2E-01",
            "title": "Bài giảng 1: Tính đơn điệu của hàm số",
            "lesson_type": "video",
            "order_index": 1,
            "is_mandatory": True,
        }, headers=inst_h)
        await client.post("/api/v1/video-assets", json={
            "video_id": "VID-E2E-01",
            "lesson_id": "LES-E2E-VID",
            "duration_seconds": 600,
            "stream_url": "https://cdn.thpt.edu.vn/streams/toan12-01.m3u8",
        }, headers=inst_h)
        await client.post("/api/v1/lessons", json={
            "lesson_id": "LES-E2E-QZ",
            "module_id": "MOD-E2E-01",
            "title": "Kiểm tra thường xuyên Chương 1",
            "lesson_type": "quiz",
            "order_index": 2,
            "is_mandatory": True,
        }, headers=inst_h)
        await client.post("/api/v1/quizzes", json={
            "quiz_id": "QZ-E2E-01",
            "lesson_id": "LES-E2E-QZ",
            "title": "Kiểm tra thường xuyên Toán 12",
            "time_limit_minutes": 15,
            "pass_percentage": 50,
            "max_attempts": 3,
        }, headers=inst_h)
        await client.post("/api/v1/questions", json={
            "question_id": "Q-E2E-01",
            "quiz_id": "QZ-E2E-01",
            "content": "Giá trị cực đại của y = x^3 - 3x + 2 bằng bao nhiêu?",
            "order_index": 1,
        }, headers=inst_h)
        await client.post("/api/v1/question-options", json={
            "option_id": "OPT-E2E-1A",
            "question_id": "Q-E2E-01",
            "content": "4",
            "is_correct": True,
            "order_index": 1,
        }, headers=inst_h)
        await client.post("/api/v1/question-options", json={
            "option_id": "OPT-E2E-1B",
            "question_id": "Q-E2E-01",
            "content": "0",
            "is_correct": False,
            "order_index": 2,
        }, headers=inst_h)
        await client.post("/api/v1/enrollments", json={
            "enrollment_id": "ENR-E2E-001",
            "student_id": str(ids["stu_id"]),
            "course_id": "TOAN12",
            "course_version_id": "TOAN12-2026-KNTT",
        }, headers=inst_h)

        # 2. Student logs in and opens Student Portal courses
        stu_res = await client.post("/api/v1/auth/login", json={"email": "hs26-12a1-001@hs.thpt.edu.vn", "password": "HocSinh@2026"})
        assert stu_res.status_code == 200
        stu_h = {"Authorization": f"Bearer {stu_res.json()['access_token']}"}

        # Student forbidden from instructor student roster
        assert (await client.get("/api/v1/portal/instructor/students", headers=stu_h)).status_code == 403

        courses_before = (await client.get("/api/v1/portal/student/courses", headers=stu_h)).json()
        assert len(courses_before) == 1
        assert courses_before[0]["completed_mandatory"] == 0
        assert courses_before[0]["total_mandatory"] == 2
        assert courses_before[0]["version_label"] == "Kết nối tri thức"

        # 3. Student loads lesson tree and watches video (open + 2 heartbeats + idempotent offline retry + complete)
        tree = (await client.get("/api/v1/portal/course-versions/TOAN12-2026-KNTT/tree", headers=stu_h)).json()
        assert len(tree["modules"][0]["lessons"]) == 2

        open_ev_id = f"evt-{uuid.uuid4()}"
        assert (await client.post("/api/v1/learning/lessons/LES-E2E-VID/open", json={
            "event_id": open_ev_id,
            "enrollment_id": "ENR-E2E-001",
            "device": "desktop",
            "referrer": "course_outline",
        }, headers=stu_h)).status_code == 200

        vp_ev_1 = f"evt-{uuid.uuid4()}"
        vp_payload_1 = {
            "event_id": vp_ev_1,
            "enrollment_id": "ENR-E2E-001",
            "session_id": "sess-e2e-01",
            "position_from_seconds": 0.0,
            "position_to_seconds": 60.0,
            "played_seconds": 60.0,
        }
        assert (await client.post("/api/v1/learning/lessons/LES-E2E-VID/video-progress", json=vp_payload_1, headers=stu_h)).status_code == 200
        # Idempotent offline retry with identical event_id must NOT duplicate row or watch_time
        assert (await client.post("/api/v1/learning/lessons/LES-E2E-VID/video-progress", json=vp_payload_1, headers=stu_h)).status_code == 200

        assert (await client.post("/api/v1/learning/lessons/LES-E2E-VID/complete", json={
            "event_id": f"evt-{uuid.uuid4()}",
            "enrollment_id": "ENR-E2E-001",
            "completion_trigger": "video_finished",
        }, headers=stu_h)).status_code == 200

        # 4. Student opens quiz (is_correct hidden) and clicks "Nộp bài" -> emits question_answered + assessment_submitted + lesson_completed
        quiz_take = (await client.get("/api/v1/portal/quizzes/QZ-E2E-01/take?enrollment_id=ENR-E2E-001", headers=stu_h)).json()
        assert all(opt["is_correct"] is None for opt in quiz_take["questions"][0]["options"])

        submit_res = await client.post("/api/v1/learning/quizzes/QZ-E2E-01/submit", json={
            "event_id": f"evt-{uuid.uuid4()}",
            "enrollment_id": "ENR-E2E-001",
            "started_at": (datetime.now(timezone.utc) - timedelta(minutes=3)).isoformat(),
            "answers": [{"question_id": "Q-E2E-01", "selected_option_id": "OPT-E2E-1A", "event_id": f"evt-{uuid.uuid4()}"}],
        }, headers=stu_h)
        assert submit_res.status_code == 200
        assert submit_res.json()["is_passed"] is True

        # Verify student courses now show 2/2 mandatory lessons completed, and instructor roster shows 100.00%
        courses_after = (await client.get("/api/v1/portal/student/courses", headers=stu_h)).json()
        assert courses_after[0]["completed_mandatory"] == 2

        roster = (await client.get("/api/v1/portal/instructor/students?grade=12&class_name=12A1", headers=inst_h)).json()
        assert roster["total_returned"] == 1
        assert roster["items"][0]["progress_pct"] == 100.0

    # 5. Export Outbox events to data/raw/ and verify all 5 eventTypes + SHA-256 manifest
    async with factory() as session:
        events = (await session.execute(select(TelemetryEvent).order_by(TelemetryEvent.created_at))).scalars().all()
        assert len(events) == 6  # lesson_opened, video_progress (deduped!), lesson_completed, question_answered, assessment_submitted, lesson_completed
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

    raw_dir = ROOT_DIR / "data" / "raw"
    batch_id = "e2e_b1_2_verified"
    target_dir = raw_dir / f"batch_{batch_id}"
    if target_dir.exists():
        shutil.rmtree(target_dir)

    manifest = write_bronze_batch_atomic(raw_rows, raw_dir=raw_dir, batch_id=batch_id)
    events_file = target_dir / "events.jsonl"
    manifest_file = target_dir / "manifest.json"
    assert events_file.exists() and manifest_file.exists()

    raw_bytes = events_file.read_bytes()
    assert hashlib.sha256(raw_bytes).hexdigest() == manifest["checksum"]

    exported_events = [json.loads(line) for line in raw_bytes.decode("utf-8").strip().splitlines()]
    assert {e["eventType"] for e in exported_events} == {
        "lesson_opened",
        "video_progress",
        "question_answered",
        "assessment_submitted",
        "lesson_completed",
    }
    assert all(e["schemaVersion"] == "1.0.0" and e["studentId"] == "HS26-12A1-001" for e in exported_events)
