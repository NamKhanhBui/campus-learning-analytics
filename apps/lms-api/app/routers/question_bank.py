"""CRUD & Document-Import REST endpoints for GDPT 2018 Multi-Grade Question Bank."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, require_roles
from app.db.session import get_db
from app.models.exam_2025 import BankQuestion
from app.models.lms import Course, CourseVersion, Lesson, Module
from app.schemas.exam_2025 import (
    BankQuestionBulkCreate,
    BankQuestionCreate,
    BankQuestionListResponse,
    BankQuestionOut,
    BankQuestionUpdate,
)
from app.services.document_parser_2025 import extract_text_from_document, parse_vietnamese_questions
from app.services.exam_scoring_2025 import validate_question_payload

router = APIRouter(prefix="/question-bank", tags=["Question Bank 2025"])
STAFF_ROLES = require_roles("instructor", "admin")


def infer_grade_from_course_id(course_id: str) -> str:
    for g in ("10", "11", "12"):
        if course_id.endswith(g):
            return g
    return "12"


async def assert_course_staff_access(
    db: AsyncSession,
    course_id: str,
    current_user: CurrentUser,
) -> Course:
    """Ensure the course exists and caller is either admin or the assigned instructor."""
    course = await db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy môn học.")
    if "admin" not in current_user.roles and course.instructor_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không được phân công quản lý ngân hàng câu hỏi của môn học này.",
        )
    return course


async def _validate_module_and_lesson_scope(
    db: AsyncSession,
    *,
    course_id: str,
    module_id: str | None,
    lesson_id: str | None,
) -> tuple[str | None, str | None]:
    """Validate that optional module_id and lesson_id belong to course_id."""
    eff_module_id = module_id
    if lesson_id:
        row = (
            await db.execute(
                select(Lesson, Module.module_id, CourseVersion.course_id)
                .join(Module, Module.module_id == Lesson.module_id)
                .join(CourseVersion, CourseVersion.course_version_id == Module.course_version_id)
                .where(Lesson.lesson_id == lesson_id)
            )
        ).first()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bài học.")
        if row[2] != course_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Bài học không thuộc môn học đã chọn.",
            )
        if eff_module_id and eff_module_id != row[1]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Bài học không thuộc chương đã chọn.",
            )
        eff_module_id = row[1]
    elif eff_module_id:
        mod_row = (
            await db.execute(
                select(Module, CourseVersion.course_id)
                .join(CourseVersion, CourseVersion.course_version_id == Module.course_version_id)
                .where(Module.module_id == eff_module_id)
            )
        ).first()
        if mod_row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy chương học.")
        if mod_row[1] != course_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Chương học không thuộc môn học đã chọn.",
            )
    return eff_module_id, lesson_id


async def create_bank_questions_batch(
    db: AsyncSession,
    *,
    course_id: str,
    grade_level: str | None,
    module_id: str | None,
    lesson_id: str | None,
    questions_data: list[dict[str, Any]],
    created_by: uuid.UUID,
) -> list[BankQuestion]:
    """Shared validated batch creator for both Bulk Practice API and Document Exam Upload."""
    eff_module_id, eff_lesson_id = await _validate_module_and_lesson_scope(
        db, course_id=course_id, module_id=module_id, lesson_id=lesson_id
    )
    eff_grade = grade_level or infer_grade_from_course_id(course_id)

    created_rows: list[BankQuestion] = []
    for item in questions_data:
        try:
            validate_question_payload(
                item["question_format"],
                item["metadata_json"],
                item["answer_key_json"],
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

        qid = f"BQ-{course_id}-{uuid.uuid4().hex[:8].upper()}"
        row = BankQuestion(
            question_id=qid,
            course_id=course_id,
            grade_level=eff_grade,
            module_id=eff_module_id,
            lesson_id=eff_lesson_id,
            topic=item.get("topic") or "Chuyên đề trọng tâm",
            difficulty=item.get("difficulty") or "recognition",
            question_format=item["question_format"],
            track_tag=item.get("track_tag") or "common",
            stem=item["stem"],
            metadata_json=item["metadata_json"],
            answer_key_json=item["answer_key_json"],
            explanation=item.get("explanation") or "Theo hướng dẫn đáp án chuẩn GDPT 2018.",
            created_by=created_by,
            is_active=True,
        )
        db.add(row)
        created_rows.append(row)

    await db.flush()
    return created_rows


@router.get("", response_model=BankQuestionListResponse)
async def list_bank_questions(
    course_id: str | None = None,
    grade_level: str | None = Query(default=None, pattern="^(10|11|12)$"),
    module_id: str | None = None,
    lesson_id: str | None = None,
    question_format: str | None = Query(default=None, pattern="^(multiple_choice|true_false_4|short_answer)$"),
    difficulty: str | None = Query(default=None, pattern="^(recognition|comprehension|application|high_application)$"),
    topic: str | None = None,
    include_inactive: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> BankQuestionListResponse:
    stmt = select(BankQuestion).join(Course, Course.course_id == BankQuestion.course_id)

    if "admin" not in current_user.roles:
        stmt = stmt.where(Course.instructor_id == current_user.user_id)

    if course_id:
        await assert_course_staff_access(db, course_id, current_user)
        stmt = stmt.where(BankQuestion.course_id == course_id)
    if grade_level:
        stmt = stmt.where(BankQuestion.grade_level == grade_level)
    if module_id:
        stmt = stmt.where(BankQuestion.module_id == module_id)
    if lesson_id:
        stmt = stmt.where(BankQuestion.lesson_id == lesson_id)
    if question_format:
        stmt = stmt.where(BankQuestion.question_format == question_format)
    if difficulty:
        stmt = stmt.where(BankQuestion.difficulty == difficulty)
    if topic:
        stmt = stmt.where(BankQuestion.topic.ilike(f"%{topic}%"))
    if not include_inactive:
        stmt = stmt.where(BankQuestion.is_active.is_(True))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int((await db.execute(count_stmt)).scalar_one() or 0)

    rows = (
        await db.execute(
            stmt.order_by(BankQuestion.created_at.desc(), BankQuestion.question_id).limit(limit).offset(offset)
        )
    ).scalars().all()
    return BankQuestionListResponse(
        total=total,
        items=[BankQuestionOut.model_validate(r) for r in rows],
    )


@router.post("", response_model=BankQuestionOut, status_code=status.HTTP_201_CREATED)
async def create_bank_question(
    payload: BankQuestionCreate,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> BankQuestionOut:
    await assert_course_staff_access(db, payload.course_id, current_user)
    created = await create_bank_questions_batch(
        db,
        course_id=payload.course_id,
        grade_level=payload.grade_level,
        module_id=payload.module_id,
        lesson_id=payload.lesson_id,
        questions_data=[payload.model_dump()],
        created_by=current_user.user_id,
    )
    await db.commit()
    await db.refresh(created[0])
    return BankQuestionOut.model_validate(created[0])


@router.post("/bulk", status_code=status.HTTP_201_CREATED)
async def bulk_create_bank_questions(
    payload: BankQuestionBulkCreate,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create multiple practice questions bound to a course/chapter/lesson at once."""
    await assert_course_staff_access(db, payload.course_id, current_user)
    created = await create_bank_questions_batch(
        db,
        course_id=payload.course_id,
        grade_level=payload.grade_level,
        module_id=payload.module_id,
        lesson_id=payload.lesson_id,
        questions_data=[q.model_dump() for q in payload.questions],
        created_by=current_user.user_id,
    )
    await db.commit()
    for row in created:
        await db.refresh(row)
    return {
        "created_count": len(created),
        "question_ids": [r.question_id for r in created],
        "items": [BankQuestionOut.model_validate(r).model_dump() for r in created],
    }


@router.post("/import/parse-document")
async def parse_uploaded_question_document(
    course_id: str = Form(...),
    grade_level: str | None = Form(default=None),
    topic: str = Form(default="Chuyên đề GDPT 2018"),
    file: UploadFile = File(...),
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Parse a Word (.docx) or PDF (.pdf) file into validated question previews without mutating DB."""
    await assert_course_staff_access(db, course_id, current_user)
    raw_bytes = await file.read()
    try:
        raw_text = extract_text_from_document(file.filename or "", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    parsed = parse_vietnamese_questions(raw_text, default_topic=topic.strip() or "Chuyên đề GDPT 2018")
    return {
        "filename": file.filename,
        "course_id": course_id,
        "grade_level": grade_level or infer_grade_from_course_id(course_id),
        "total_parsed": len(parsed["questions"]),
        "questions": parsed["questions"],
        "warnings": parsed["warnings"],
    }


@router.patch("/{question_id}", response_model=BankQuestionOut)
async def update_bank_question(
    question_id: str,
    payload: BankQuestionUpdate,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> BankQuestionOut:
    row = await db.get(BankQuestion, question_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy câu hỏi.")

    await assert_course_staff_access(db, row.course_id, current_user)

    updates = payload.model_dump(exclude_unset=True)
    new_meta = updates.get("metadata_json", row.metadata_json)
    new_key = updates.get("answer_key_json", row.answer_key_json)

    try:
        validate_question_payload(row.question_format, new_meta, new_key)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    for field, val in updates.items():
        setattr(row, field, val)

    await db.commit()
    await db.refresh(row)
    return BankQuestionOut.model_validate(row)


@router.delete("/{question_id}")
async def delete_bank_question(
    question_id: str,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = await db.get(BankQuestion, question_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy câu hỏi.")

    await assert_course_staff_access(db, row.course_id, current_user)
    row.is_active = False
    await db.commit()
    return {"status": "deleted", "question_id": question_id}
