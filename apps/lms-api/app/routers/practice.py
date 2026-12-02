"""Independent Multi-Grade (10, 11, 12) Practice Arena REST endpoints."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user
from app.db.session import get_db
from app.models.exam_2025 import BankQuestion, PracticeAnswer, PracticeSession
from app.models.lms import Course, CourseVersion, Lesson, Module, StudentProfile
from app.schemas.exam_2025 import (
    BankQuestionStudentView,
    PracticeCheckRequest,
    PracticeSessionCreate,
)
from app.services.exam_scoring_2025 import score_question_2025

router = APIRouter(prefix="/practice", tags=["Practice Arena"])


def sanitize_student_question(q: BankQuestion, part_number: int | None = None) -> dict[str, Any]:
    """Strip answer keys and explanations before serving a question to a learner."""
    return BankQuestionStudentView(
        question_id=q.question_id,
        course_id=q.course_id,
        grade_level=q.grade_level,
        topic=q.topic,
        difficulty=q.difficulty,
        question_format=q.question_format,
        track_tag=q.track_tag,
        stem=q.stem,
        metadata=q.metadata_json,
        part_number=part_number,
    ).model_dump()


async def _get_latest_wrong_question_ids(db: AsyncSession, student_id: uuid.UUID) -> set[str]:
    rows = (
        await db.execute(
            select(PracticeAnswer.question_id, PracticeAnswer.is_correct)
            .join(PracticeSession, PracticeSession.session_id == PracticeAnswer.session_id)
            .where(PracticeSession.student_id == student_id)
            .order_by(PracticeAnswer.answered_at.asc(), PracticeAnswer.id.asc())
        )
    ).all()
    latest_status: dict[str, bool] = {}
    for qid, is_corr in rows:
        latest_status[qid] = bool(is_corr)
    return {qid for qid, ok in latest_status.items() if not ok}


async def _detect_student_grade(db: AsyncSession, user_id: uuid.UUID) -> str | None:
    profile = await db.get(StudentProfile, user_id)
    if profile is None or not profile.class_name:
        return None
    for g in ("10", "11", "12"):
        if profile.class_name.startswith(g):
            return g
    return None


@router.get("/filters")
async def get_practice_filters(
    grade_level: str | None = Query(default=None, pattern="^(10|11|12)$"),
    course_id: str | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    suggested_grade = await _detect_student_grade(db, current_user.user_id)
    wrong_ids = await _get_latest_wrong_question_ids(db, current_user.user_id)

    q_stmt = (
        select(
            BankQuestion.course_id,
            Course.course_name,
            BankQuestion.grade_level,
            func.count(BankQuestion.question_id),
        )
        .join(Course, Course.course_id == BankQuestion.course_id)
        .where(BankQuestion.is_active.is_(True))
    )
    if grade_level:
        q_stmt = q_stmt.where(BankQuestion.grade_level == grade_level)
    q_stmt = q_stmt.group_by(BankQuestion.course_id, Course.course_name, BankQuestion.grade_level)
    course_rows = (await db.execute(q_stmt.order_by(BankQuestion.grade_level, BankQuestion.course_id))).all()

    wrong_by_course: dict[str, int] = {}
    if wrong_ids:
        w_rows = (
            await db.execute(
                select(BankQuestion.course_id, func.count(BankQuestion.question_id))
                .where(BankQuestion.question_id.in_(wrong_ids), BankQuestion.is_active.is_(True))
                .group_by(BankQuestion.course_id)
            )
        ).all()
        wrong_by_course = {cid: int(cnt) for cid, cnt in w_rows}

    topic_stmt = select(BankQuestion.topic).where(BankQuestion.is_active.is_(True)).distinct()
    if grade_level:
        topic_stmt = topic_stmt.where(BankQuestion.grade_level == grade_level)
    if course_id:
        topic_stmt = topic_stmt.where(BankQuestion.course_id == course_id)
    topics = sorted((await db.execute(topic_stmt)).scalars().all())

    mod_stmt = (
        select(
            Module.module_id,
            Module.title,
            CourseVersion.course_id,
            func.count(BankQuestion.question_id),
        )
        .join(CourseVersion, CourseVersion.course_version_id == Module.course_version_id)
        .join(BankQuestion, BankQuestion.module_id == Module.module_id)
        .where(BankQuestion.is_active.is_(True))
    )
    if grade_level:
        mod_stmt = mod_stmt.where(BankQuestion.grade_level == grade_level)
    if course_id:
        mod_stmt = mod_stmt.where(BankQuestion.course_id == course_id)
    mod_rows = (
        await db.execute(
            mod_stmt.group_by(Module.module_id, Module.title, CourseVersion.course_id).order_by(Module.module_id)
        )
    ).all()

    les_stmt = (
        select(
            Lesson.lesson_id,
            Lesson.title,
            Lesson.module_id,
            CourseVersion.course_id,
            func.count(BankQuestion.question_id),
        )
        .join(Module, Module.module_id == Lesson.module_id)
        .join(CourseVersion, CourseVersion.course_version_id == Module.course_version_id)
        .join(BankQuestion, BankQuestion.lesson_id == Lesson.lesson_id)
        .where(BankQuestion.is_active.is_(True))
    )
    if grade_level:
        les_stmt = les_stmt.where(BankQuestion.grade_level == grade_level)
    if course_id:
        les_stmt = les_stmt.where(BankQuestion.course_id == course_id)
    les_rows = (
        await db.execute(
            les_stmt.group_by(Lesson.lesson_id, Lesson.title, Lesson.module_id, CourseVersion.course_id).order_by(Lesson.lesson_id)
        )
    ).all()

    return {
        "suggested_grade": suggested_grade,
        "total_wrong_questions": len(wrong_ids),
        "courses": [
            {
                "course_id": cid,
                "course_name": cname,
                "grade_level": g,
                "question_count": int(cnt),
                "wrong_count": wrong_by_course.get(cid, 0),
            }
            for cid, cname, g, cnt in course_rows
        ],
        "modules": [
            {
                "module_id": mid,
                "title": mtitle,
                "course_id": mcid,
                "question_count": int(mcnt),
            }
            for mid, mtitle, mcid, mcnt in mod_rows
        ],
        "lessons": [
            {
                "lesson_id": lid,
                "title": ltitle,
                "module_id": lmid,
                "course_id": lcid,
                "question_count": int(lcnt),
            }
            for lid, ltitle, lmid, lcid, lcnt in les_rows
        ],
        "topics": topics,
    }


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_practice_session(
    payload: PracticeSessionCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(BankQuestion).where(BankQuestion.is_active.is_(True))
    if payload.grade_level:
        stmt = stmt.where(BankQuestion.grade_level == payload.grade_level)
    if payload.course_id:
        stmt = stmt.where(BankQuestion.course_id == payload.course_id)
    if payload.module_id:
        stmt = stmt.where(BankQuestion.module_id == payload.module_id)
    if payload.lesson_id:
        stmt = stmt.where(BankQuestion.lesson_id == payload.lesson_id)
    if payload.topic:
        stmt = stmt.where(BankQuestion.topic == payload.topic)
    if payload.difficulty:
        stmt = stmt.where(BankQuestion.difficulty == payload.difficulty)
    if payload.question_format:
        stmt = stmt.where(BankQuestion.question_format == payload.question_format)

    if payload.mode == "wrong_retry":
        wrong_ids = await _get_latest_wrong_question_ids(db, current_user.user_id)
        if not wrong_ids:
            pool: list[BankQuestion] = []
        else:
            stmt = stmt.where(BankQuestion.question_id.in_(wrong_ids))
            pool = list((await db.execute(stmt.order_by(BankQuestion.question_id))).scalars().all())
    else:
        pool = list((await db.execute(stmt.order_by(BankQuestion.question_id))).scalars().all())

    if len(pool) > payload.limit:
        pool = random.sample(pool, payload.limit)
    else:
        random.shuffle(pool)

    q_ids = [q.question_id for q in pool]
    sid = f"PRAC-{uuid.uuid4().hex[:12].upper()}"
    sess = PracticeSession(
        session_id=sid,
        student_id=current_user.user_id,
        course_id=payload.course_id,
        grade_level=payload.grade_level,
        mode=payload.mode,
        filter_json=payload.model_dump(),
        question_ids_json=q_ids,
        total_questions=len(q_ids),
        correct_count=0,
    )
    db.add(sess)
    await db.commit()

    return {
        "session_id": sid,
        "mode": payload.mode,
        "total_questions": len(q_ids),
        "questions": [sanitize_student_question(q) for q in pool],
    }


@router.post("/sessions/{session_id}/check")
async def check_practice_answer(
    session_id: str,
    payload: PracticeCheckRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    sess = await db.get(PracticeSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên luyện tập.")
    if sess.student_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền truy cập phiên luyện tập này.")
    if payload.question_id not in (sess.question_ids_json or []):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Câu hỏi không thuộc phiên luyện tập hiện tại.")

    q = await db.get(BankQuestion, payload.question_id)
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy câu hỏi.")

    graded = score_question_2025(
        question_format=q.question_format,
        metadata=q.metadata_json,
        answer_key=q.answer_key_json,
        submitted_answer=payload.answer,
        weight=Decimal("1.00"),
    )

    existing = (
        await db.execute(
            select(PracticeAnswer).where(
                PracticeAnswer.session_id == session_id,
                PracticeAnswer.question_id == q.question_id,
            )
        )
    ).scalar_one_or_none()
    now_utc = datetime.now(timezone.utc)
    if existing is None:
        db.add(
            PracticeAnswer(
                session_id=session_id,
                question_id=q.question_id,
                submitted_answer_json={"answer": payload.answer},
                is_correct=graded["is_correct"],
                partial_score=graded["score"],
                answered_at=now_utc,
            )
        )
    else:
        existing.submitted_answer_json = {"answer": payload.answer}
        existing.is_correct = graded["is_correct"]
        existing.partial_score = graded["score"]
        existing.answered_at = now_utc

    await db.flush()
    answers_in_sess = (
        await db.execute(select(PracticeAnswer).where(PracticeAnswer.session_id == session_id))
    ).scalars().all()
    sess.correct_count = sum(1 for a in answers_in_sess if a.is_correct)
    if sess.total_questions > 0 and len(answers_in_sess) >= sess.total_questions and sess.completed_at is None:
        sess.completed_at = now_utc
    await db.commit()

    return {
        "session_id": session_id,
        "question_id": q.question_id,
        "is_correct": graded["is_correct"],
        "partial_score": float(graded["score"]),
        "max_score": float(graded["max_score"]),
        "hits": graded["hits"],
        "correct_answer": graded["correct_answer"],
        "explanation": q.explanation,
        "correct_count": sess.correct_count,
        "answered_count": len(answers_in_sess),
        "total_questions": sess.total_questions,
    }


@router.post("/sessions/{session_id}/finish")
async def finish_practice_session(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    sess = await db.get(PracticeSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên luyện tập.")
    if sess.student_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền truy cập phiên luyện tập này.")

    if sess.completed_at is None:
        sess.completed_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(sess)

    rows = (
        await db.execute(
            select(PracticeAnswer, BankQuestion)
            .join(BankQuestion, BankQuestion.question_id == PracticeAnswer.question_id)
            .where(PracticeAnswer.session_id == session_id)
        )
    ).all()

    by_format: dict[str, dict[str, int]] = {}
    by_topic: dict[str, dict[str, int]] = {}
    for ans, q in rows:
        fmt_stat = by_format.setdefault(q.question_format, {"total": 0, "correct": 0})
        fmt_stat["total"] += 1
        if ans.is_correct:
            fmt_stat["correct"] += 1

        top_stat = by_topic.setdefault(q.topic, {"total": 0, "correct": 0})
        top_stat["total"] += 1
        if ans.is_correct:
            top_stat["correct"] += 1

    total = sess.total_questions or len(sess.question_ids_json or [])
    accuracy = round((sess.correct_count / total) * 100, 2) if total > 0 else 0.0

    return {
        "session_id": session_id,
        "total_questions": total,
        "answered_count": len(rows),
        "correct_count": sess.correct_count,
        "accuracy_pct": accuracy,
        "completed_at": sess.completed_at.isoformat() if sess.completed_at else None,
        "by_format": by_format,
        "by_topic": by_topic,
    }
