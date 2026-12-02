"""TDD integration tests for Word (.docx) & PDF (.pdf) import, chapter/lesson practice authoring, and exam upload."""

from __future__ import annotations

import io
import sys
import uuid
from datetime import date
from pathlib import Path

import docx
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
from app.models.lms import Course, CourseVersion, Lesson, Module, Role, StudentProfile, User, UserRole  # noqa: E402
from app.services.document_parser_2025 import extract_text_from_document, parse_vietnamese_questions  # noqa: E402


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = docx.Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_simple_pdf_bytes(lines: list[str]) -> bytes:
    """Create a valid minimal text-extractable PDF 1.4 document using only Python stdlib."""
    escaped_ops = ["BT", "/F1 11 Tf", "50 750 Td", "14 TL"]
    for idx, line in enumerate(lines):
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx == 0:
            escaped_ops.append(f"({safe}) Tj")
        else:
            escaped_ops.append(f"T* ({safe}) Tj")
    escaped_ops.append("ET")
    stream_bytes = "\n".join(escaped_ops).encode("latin-1")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("ascii")
        + stream_bytes
        + b"\nendstream endobj\n",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def test_parse_docx_and_pdf_extracts_all_three_formats() -> None:
    docx_bytes = _make_docx_bytes([
        "PHẦN I. TRẮC NGHIỆM 4 LỰA CHỌN",
        "Câu 1 [Nhận biết]: Cho hàm số y = x^2 - 4x + 3. Hoành độ đỉnh bằng:",
        "A. 2   B. -2   C. 4   D. 1",
        "Đáp án: A",
        "Lời giải: x_I = -b/(2a) = 4/2 = 2.",
        "PHẦN II. TRẮC NGHIỆM ĐÚNG SAI",
        "Câu 2 [Thông hiểu]: Xét tính đúng sai của các mệnh đề sau:",
        "a) Số 2 là số nguyên tố chẵn duy nhất.",
        "b) Tổng hai số lẻ là một số lẻ.",
        "c) Phương trình x^2 = -1 vô nghiệm trên R.",
        "d) Đường tròn có vô số tâm.",
        "Đáp án: a-Đ, b-S, c-Đ, d-S",
        "PHẦN III. TRẢ LỜI NGẮN",
        "Câu 3 [Vận dụng cao]: Tính giá trị biểu thức 5/2 (nhập số thập phân):",
        "Đáp án: 2,5",
        "Lời giải: 5/2 = 2,5.",
    ])

    raw_text = extract_text_from_document("de_mau.docx", docx_bytes)
    parsed = parse_vietnamese_questions(raw_text, default_topic="Hàm số")
    assert len(parsed["warnings"]) == 0
    qs = parsed["questions"]
    assert len(qs) == 3
    assert qs[0]["question_format"] == "multiple_choice"
    assert qs[0]["difficulty"] == "recognition"
    assert qs[0]["answer_key_json"]["correct_key"] == "A"
    assert qs[1]["question_format"] == "true_false_4"
    assert qs[1]["difficulty"] == "comprehension"
    assert qs[1]["answer_key_json"]["statements"] == {"a": True, "b": False, "c": True, "d": False}
    assert qs[2]["question_format"] == "short_answer"
    assert qs[2]["difficulty"] == "high_application"
    assert "2,5" in qs[2]["answer_key_json"]["accepted_values"]

    # PDF round-trip via pypdf
    pdf_bytes = _make_simple_pdf_bytes([
        "Cau 1: Compute 2 + 3 =",
        "A. 4",
        "B. 5",
        "C. 6",
        "D. 7",
        "Dap an: B",
    ])
    pdf_text = extract_text_from_document("sample_quiz.pdf", pdf_bytes)
    pdf_parsed = parse_vietnamese_questions(pdf_text)
    assert len(pdf_parsed["questions"]) == 1
    assert pdf_parsed["questions"][0]["answer_key_json"]["correct_key"] == "B"

    with pytest.raises(ValueError, match="docx|pdf"):
        extract_text_from_document("legacy.doc", b"fake")


@pytest_asyncio.fixture()
async def upload_client(tmp_path: Path):
    db_file = tmp_path / "test_upload_2025.sqlite"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        for r in ("student", "instructor", "analyst", "data_ops", "admin"):
            session.add(Role(role_id=r, description=r))

        inst_id = uuid.uuid4()
        other_inst = uuid.uuid4()
        stu_id = uuid.uuid4()
        session.add_all([
            User(user_id=inst_id, email="gv.toan@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Toán"),
            User(user_id=other_inst, email="gv.khac@thpt.edu.vn", password_hash=hash_password("GiaoVien@2026"), full_name="GV Khác"),
            User(user_id=stu_id, email="hs10@hs.thpt.edu.vn", password_hash=hash_password("HocSinh@2026"), full_name="Học Sinh 10"),
        ])
        await session.flush()

        session.add_all([
            UserRole(user_id=inst_id, role_id="instructor"),
            UserRole(user_id=other_inst, role_id="instructor"),
            UserRole(user_id=stu_id, role_id="student"),
            StudentProfile(user_id=stu_id, student_code="HS26-10A1-001", cohort="K2026", major="Tự nhiên", class_name="10A1"),
            Course(course_id="TOAN10", course_name="Toán 10", instructor_id=inst_id, department="Toán", is_published=True),
            CourseVersion(course_version_id="TOAN10-2026-KNTT", course_id="TOAN10", version_label="KNTT", effective_from=date(2026, 9, 5), is_active=True),
            Module(module_id="MOD-T10-C1", course_version_id="TOAN10-2026-KNTT", title="Chương 1: Mệnh đề", order_index=1),
            Lesson(lesson_id="LES-T10-B1", module_id="MOD-T10-C1", title="Bài 1: Mệnh đề toán học", lesson_type="video", order_index=1, is_mandatory=True),
        ])
        await session.commit()

    async def override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    tokens = {
        "inst": create_access_token(inst_id, "gv.toan@thpt.edu.vn", ["instructor"]),
        "other": create_access_token(other_inst, "gv.khac@thpt.edu.vn", ["instructor"]),
        "stu": create_access_token(stu_id, "hs10@hs.thpt.edu.vn", ["student"]),
    }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tokens

    app.dependency_overrides.clear()
    await engine.dispose()


async def test_instructor_bulk_practice_by_chapter_lesson_and_exam_upload(upload_client) -> None:
    client, tokens = upload_client
    inst_h = {"Authorization": f"Bearer {tokens['inst']}"}
    other_h = {"Authorization": f"Bearer {tokens['other']}"}
    stu_h = {"Authorization": f"Bearer {tokens['stu']}"}

    docx_bytes = _make_docx_bytes([
        "Câu 1 [Nhận biết]: Phủ định của mệnh đề 'Mọi x thuộc R, x^2 >= 0' là:",
        "A. Tồn tại x thuộc R để x^2 < 0",
        "B. Tồn tại x thuộc R để x^2 <= 0",
        "C. Mọi x thuộc R, x^2 < 0",
        "D. Không có x thuộc R",
        "Đáp án: A",
        "Câu 2 [Vận dụng]: Số nghiệm nguyên dương nhỏ hơn 5 của bất phương trình là:",
        "Đáp án: 4",
    ])

    # 1. Preview parse from .docx (no DB mutation)
    r_prev = await client.post(
        "/api/v1/question-bank/import/parse-document",
        headers=inst_h,
        data={"course_id": "TOAN10", "grade_level": "10", "topic": "Bài 1: Mệnh đề"},
        files={"file": ("bai_tap_chuong_1.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert r_prev.status_code == 200, r_prev.text
    assert r_prev.json()["total_parsed"] == 2

    # 2. Bulk save questions bound directly to module_id (Chương 1) & lesson_id (Bài 1)
    r_bulk = await client.post(
        "/api/v1/question-bank/bulk",
        headers=inst_h,
        json={
            "course_id": "TOAN10",
            "grade_level": "10",
            "module_id": "MOD-T10-C1",
            "lesson_id": "LES-T10-B1",
            "questions": r_prev.json()["questions"],
        },
    )
    assert r_bulk.status_code == 201, r_bulk.text
    assert r_bulk.json()["created_count"] == 2

    # Cross-instructor blocked (403)
    r_cross = await client.post(
        "/api/v1/question-bank/bulk",
        headers=other_h,
        json={
            "course_id": "TOAN10",
            "grade_level": "10",
            "questions": r_prev.json()["questions"],
        },
    )
    assert r_cross.status_code == 403

    # 3. Student sees lessons + modules in Practice filters and can practice by lesson_id
    r_filt = await client.get("/api/v1/practice/filters?grade_level=10&course_id=TOAN10", headers=stu_h)
    assert r_filt.status_code == 200
    assert any(l["lesson_id"] == "LES-T10-B1" and l["question_count"] == 2 for l in r_filt.json()["lessons"])

    r_prac = await client.post(
        "/api/v1/practice/sessions",
        headers=stu_h,
        json={"grade_level": "10", "course_id": "TOAN10", "module_id": "MOD-T10-C1", "lesson_id": "LES-T10-B1"},
    )
    assert r_prac.status_code == 201
    assert r_prac.json()["total_questions"] == 2

    # 4. Upload PDF exam directly to Mock Exams (Midterm Grade 10) -> Student can take it!
    pdf_bytes = _make_simple_pdf_bytes([
        "Cau 1: Compute 10 - 3 =",
        "A. 6",
        "B. 7",
        "C. 8",
        "D. 9",
        "Dap an: B",
    ])
    r_ex_up = await client.post(
        "/api/v1/mock-exams/import-document",
        headers=inst_h,
        data={
            "course_id": "TOAN10",
            "grade_level": "10",
            "exam_type": "midterm",
            "title": "Đề Giữa kỳ Toán 10 (Từ PDF)",
            "duration_minutes": "45",
            "max_violations": "3",
        },
        files={"file": ("de_gk1_toan10.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_ex_up.status_code == 201, r_ex_up.text
    ex_id = r_ex_up.json()["exam_id"]
    assert r_ex_up.json()["total_questions"] == 1

    r_start = await client.post(f"/api/v1/mock-exams/{ex_id}/start", headers=stu_h, json={})
    assert r_start.status_code == 200
    assert len(r_start.json()["questions"]) == 1
