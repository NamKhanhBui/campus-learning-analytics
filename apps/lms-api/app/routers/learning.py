"""Learning activity endpoints with atomic ACID Outbox Pattern."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user
from app.db.session import get_db
from app.models.lms import (
    AttemptAnswer,
    Enrollment,
    Lesson,
    LessonProgress,
    Module,
    Question,
    QuestionOption,
    Quiz,
    QuizAttempt,
    TelemetryEvent,
    VideoAsset,
)
from app.schemas.lms import (
    CompleteLessonRequest,
    LearningActionResponse,
    OpenLessonRequest,
    QuizSubmitRequest,
    QuizSubmitResponse,
    VideoProgressRequest,
)
from app.services.outbox import (
    add_outbox_event,
    normalize_event_timestamp,
    resolve_student_identifier,
)

router = APIRouter(prefix="/learning", tags=["Learning Actions & Outbox"])

OPTION_LABELS = ("A", "B", "C", "D", "E", "F")


async def _validate_enrollment_and_lesson(
    db: AsyncSession,
    enrollment_id: str,
    lesson_id: str,
    current_user: CurrentUser,
) -> tuple[Enrollment, Lesson]:
    enrollment = await db.get(Enrollment, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lượt đăng ký")

    if enrollment.student_id != current_user.user_id and "admin" not in current_user.roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền thao tác trên lượt đăng ký này")

    lesson = await db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bài học")

    module = await db.get(Module, lesson.module_id)
    if module is None or module.course_version_id != enrollment.course_version_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bài học không thuộc phiên bản chương trình của lượt đăng ký",
        )
    return enrollment, lesson


async def _get_or_create_progress(
    db: AsyncSession,
    enrollment_id: str,
    lesson_id: str,
) -> LessonProgress:
    progress = await db.scalar(
        select(LessonProgress).where(
            LessonProgress.enrollment_id == enrollment_id,
            LessonProgress.lesson_id == lesson_id,
        )
    )
    if progress is None:
        progress = LessonProgress(
            enrollment_id=enrollment_id,
            lesson_id=lesson_id,
            status="not_started",
            watch_time_seconds=0,
        )
        db.add(progress)
    return progress


@router.post("/lessons/{lesson_id}/open", response_model=LearningActionResponse)
async def open_lesson(
    lesson_id: str,
    payload: OpenLessonRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LearningActionResponse:
    enrollment, _ = await _validate_enrollment_and_lesson(db, payload.enrollment_id, lesson_id, current_user)
    if payload.event_id:
        existing_ev = await db.get(TelemetryEvent, payload.event_id)
        if existing_ev is not None:
            prog = await _get_or_create_progress(db, enrollment.enrollment_id, lesson_id)
            return LearningActionResponse(
                enrollment_id=enrollment.enrollment_id,
                lesson_id=lesson_id,
                lesson_status=prog.status,
                event_id=existing_ev.event_id,
                event_timestamp=existing_ev.event_timestamp,
            )

    student_code = await resolve_student_identifier(db, enrollment.student_id)
    server_now = datetime.now(timezone.utc)

    progress = await _get_or_create_progress(db, enrollment.enrollment_id, lesson_id)
    if progress.status == "not_started":
        progress.status = "in_progress"

    event = await add_outbox_event(
        db,
        enrollment=enrollment,
        student_code=student_code,
        lesson_id=lesson_id,
        event_type="lesson_opened",
        payload={"device": payload.device, "referrer": payload.referrer},
        client_timestamp=payload.client_timestamp,
        server_now=server_now,
        event_id=payload.event_id,
    )
    await db.commit()
    return LearningActionResponse(
        enrollment_id=enrollment.enrollment_id,
        lesson_id=lesson_id,
        lesson_status=progress.status,
        event_id=event.event_id,
        event_timestamp=event.event_timestamp,
    )


@router.post("/lessons/{lesson_id}/video-progress", response_model=LearningActionResponse)
async def record_video_progress(
    lesson_id: str,
    payload: VideoProgressRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LearningActionResponse:
    enrollment, lesson = await _validate_enrollment_and_lesson(db, payload.enrollment_id, lesson_id, current_user)
    if lesson.lesson_type != "video":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bài học không phải dạng video")

    if payload.event_id:
        existing_ev = await db.get(TelemetryEvent, payload.event_id)
        if existing_ev is not None:
            prog = await _get_or_create_progress(db, enrollment.enrollment_id, lesson_id)
            return LearningActionResponse(
                enrollment_id=enrollment.enrollment_id,
                lesson_id=lesson_id,
                lesson_status=prog.status,
                event_id=existing_ev.event_id,
                event_timestamp=existing_ev.event_timestamp,
            )

    video = await db.scalar(select(VideoAsset).where(VideoAsset.lesson_id == lesson_id))
    if video is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bài học chưa có tài nguyên video")

    if payload.position_from_seconds > payload.position_to_seconds or payload.position_to_seconds > float(video.duration_seconds):
        raise HTTPException(
            status_code=422,
            detail="Khoảng vị trí video vượt quá thời lượng hợp lệ",
        )

    student_code = await resolve_student_identifier(db, enrollment.student_id)
    server_now = datetime.now(timezone.utc)

    progress = await _get_or_create_progress(db, enrollment.enrollment_id, lesson_id)
    if progress.status == "not_started":
        progress.status = "in_progress"
    progress.watch_time_seconds += int(round(payload.played_seconds))

    event = await add_outbox_event(
        db,
        enrollment=enrollment,
        student_code=student_code,
        lesson_id=lesson_id,
        event_type="video_progress",
        payload={
            "videoId": video.video_id,
            "sessionId": payload.session_id,
            "positionFromSeconds": float(payload.position_from_seconds),
            "positionToSeconds": float(payload.position_to_seconds),
            "playedSeconds": float(payload.played_seconds),
        },
        client_timestamp=payload.client_timestamp,
        server_now=server_now,
        event_id=payload.event_id,
    )
    await db.commit()
    return LearningActionResponse(
        enrollment_id=enrollment.enrollment_id,
        lesson_id=lesson_id,
        lesson_status=progress.status,
        event_id=event.event_id,
        event_timestamp=event.event_timestamp,
    )


@router.post("/quizzes/{quiz_id}/submit", response_model=QuizSubmitResponse)
async def submit_quiz(
    quiz_id: str,
    payload: QuizSubmitRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QuizSubmitResponse:
    quiz = await db.get(Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bài kiểm tra")

    enrollment, lesson = await _validate_enrollment_and_lesson(db, payload.enrollment_id, quiz.lesson_id, current_user)

    existing_attempts = await db.scalar(
        select(func.count(QuizAttempt.attempt_id)).where(
            QuizAttempt.enrollment_id == enrollment.enrollment_id,
            QuizAttempt.quiz_id == quiz_id,
        )
    )
    attempt_count = int(existing_attempts or 0)
    if attempt_count >= quiz.max_attempts:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Đã vượt quá số lần làm bài tối đa ({quiz.max_attempts} lần)",
        )

    questions = (
        await db.execute(select(Question).where(Question.quiz_id == quiz_id).order_by(Question.order_index))
    ).scalars().all()
    if not questions:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Đề kiểm tra chưa có câu hỏi")

    question_ids = {q.question_id for q in questions}
    options = (
        await db.execute(select(QuestionOption).where(QuestionOption.question_id.in_(question_ids)))
    ).scalars().all()
    options_by_id = {o.option_id: o for o in options}

    submitted_map: dict[str, tuple[str, str | None]] = {}
    for item in payload.answers:
        if item.question_id not in question_ids:
            raise HTTPException(status_code=422, detail=f"Câu hỏi {item.question_id} không thuộc đề")
        opt = options_by_id.get(item.selected_option_id)
        if opt is None or opt.question_id != item.question_id:
            raise HTTPException(status_code=422, detail=f"Lựa chọn {item.selected_option_id} không hợp lệ")
        submitted_map[item.question_id] = (item.selected_option_id, item.event_id)

    if payload.event_id:
        existing_ev = await db.get(TelemetryEvent, payload.event_id)
        if existing_ev is not None:
            att_id = existing_ev.payload.get("attemptId")
            existing_att = await db.get(QuizAttempt, att_id) if att_id else None
            if existing_att is not None:
                ans_rows = (
                    await db.execute(select(AttemptAnswer).where(AttemptAnswer.attempt_id == existing_att.attempt_id))
                ).scalars().all()
                return QuizSubmitResponse(
                    attempt_id=existing_att.attempt_id,
                    attempt_number=existing_att.attempt_number,
                    score=existing_att.score,
                    max_score=existing_att.max_score,
                    is_passed=existing_att.is_passed,
                    correct_count=sum(1 for a in ans_rows if a.is_correct),
                    total_questions=len(questions),
                )

    student_code = await resolve_student_identifier(db, enrollment.student_id)
    server_now = datetime.now(timezone.utc)
    submitted_ts = normalize_event_timestamp(payload.client_timestamp, server_now)
    started_ts = normalize_event_timestamp(payload.started_at, submitted_ts)

    attempt_number = attempt_count + 1
    attempt_id = f"att-{uuid.uuid4().hex[:16]}"

    correct_count = 0
    for q in questions:
        pair = submitted_map.get(q.question_id)
        if pair is not None and options_by_id[pair[0]].is_correct:
            correct_count += 1

    total_questions = len(questions)
    pct = (correct_count / total_questions) * 100.0
    max_score = Decimal("10.00")
    score = Decimal(f"{(correct_count / total_questions) * 10.0:.2f}")
    is_passed = pct >= float(quiz.pass_percentage)
    time_spent = max(0, int((submitted_ts - started_ts).total_seconds()))

    attempt = QuizAttempt(
        attempt_id=attempt_id,
        enrollment_id=enrollment.enrollment_id,
        quiz_id=quiz_id,
        attempt_number=attempt_number,
        score=score,
        max_score=max_score,
        is_passed=is_passed,
        started_at=started_ts,
        submitted_at=submitted_ts,
    )
    db.add(attempt)

    # Ghi attempt_answers và phát question_answered cho từng câu đã trả lời
    for q_id, (sel_id, q_event_id) in submitted_map.items():
        opt = options_by_id[sel_id]
        db.add(
            AttemptAnswer(
                attempt_id=attempt_id,
                question_id=q_id,
                selected_option_id=sel_id,
                is_correct=opt.is_correct,
            )
        )
        label = OPTION_LABELS[opt.order_index - 1] if 1 <= opt.order_index <= len(OPTION_LABELS) else str(opt.order_index)
        await add_outbox_event(
            db,
            enrollment=enrollment,
            student_code=student_code,
            lesson_id=lesson.lesson_id,
            event_type="question_answered",
            payload={
                "attemptId": attempt_id,
                "questionId": q_id,
                "selectedAnswer": label,
                "isCorrect": bool(opt.is_correct),
            },
            client_timestamp=submitted_ts,
            server_now=server_now,
            event_id=q_event_id,
        )

    await add_outbox_event(
        db,
        enrollment=enrollment,
        student_code=student_code,
        lesson_id=lesson.lesson_id,
        event_type="assessment_submitted",
        payload={
            "attemptId": attempt_id,
            "score": float(score),
            "maxScore": float(max_score),
            "timeSpentSeconds": time_spent,
        },
        client_timestamp=submitted_ts,
        server_now=server_now,
        event_id=payload.event_id,
    )

    if is_passed:
        progress = await _get_or_create_progress(db, enrollment.enrollment_id, lesson.lesson_id)
        if progress.status != "completed":
            progress.status = "completed"
            progress.completed_at = submitted_ts
            await add_outbox_event(
                db,
                enrollment=enrollment,
                student_code=student_code,
                lesson_id=lesson.lesson_id,
                event_type="lesson_completed",
                payload={"completionTrigger": "quiz_passed"},
                client_timestamp=submitted_ts,
                server_now=server_now,
            )

    await db.commit()
    return QuizSubmitResponse(
        attempt_id=attempt_id,
        attempt_number=attempt_number,
        score=score,
        max_score=max_score,
        is_passed=is_passed,
        correct_count=correct_count,
        total_questions=total_questions,
    )


@router.post("/lessons/{lesson_id}/complete", response_model=LearningActionResponse)
async def complete_lesson(
    lesson_id: str,
    payload: CompleteLessonRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LearningActionResponse:
    enrollment, _ = await _validate_enrollment_and_lesson(db, payload.enrollment_id, lesson_id, current_user)
    if payload.event_id:
        existing_ev = await db.get(TelemetryEvent, payload.event_id)
        if existing_ev is not None:
            prog = await _get_or_create_progress(db, enrollment.enrollment_id, lesson_id)
            return LearningActionResponse(
                enrollment_id=enrollment.enrollment_id,
                lesson_id=lesson_id,
                lesson_status=prog.status,
                event_id=existing_ev.event_id,
                event_timestamp=existing_ev.event_timestamp,
            )

    student_code = await resolve_student_identifier(db, enrollment.student_id)
    server_now = datetime.now(timezone.utc)
    completed_ts = normalize_event_timestamp(payload.client_timestamp, server_now)

    progress = await _get_or_create_progress(db, enrollment.enrollment_id, lesson_id)
    progress.status = "completed"
    if progress.completed_at is None:
        progress.completed_at = completed_ts

    event = await add_outbox_event(
        db,
        enrollment=enrollment,
        student_code=student_code,
        lesson_id=lesson_id,
        event_type="lesson_completed",
        payload={"completionTrigger": payload.completion_trigger},
        client_timestamp=payload.client_timestamp,
        server_now=server_now,
        event_id=payload.event_id,
    )
    await db.commit()
    return LearningActionResponse(
        enrollment_id=enrollment.enrollment_id,
        lesson_id=lesson_id,
        lesson_status=progress.status,
        event_id=event.event_id,
        event_timestamp=event.event_timestamp,
    )
