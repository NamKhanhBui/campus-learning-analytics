"""Interactive in-video checkpoint endpoints (Prep-style) across Grades 10-12."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user, require_roles
from app.db.session import get_db
from app.models.exam_2025 import BankQuestion, VideoCheckpoint, VideoCheckpointAttempt
from app.models.lms import CourseVersion, Lesson, Module, VideoAsset
from app.routers.practice import sanitize_student_question
from app.routers.question_bank import assert_course_staff_access
from app.schemas.exam_2025 import (
    VideoCheckpointAttemptRequest,
    VideoCheckpointCreate,
    VideoCheckpointUpdate,
)
from app.services.exam_scoring_2025 import score_question_2025

router = APIRouter(prefix="/video-checkpoints", tags=["Video Interactive Checkpoints"])
STAFF_ROLES = require_roles("instructor", "admin")


async def _resolve_video_and_course(db: AsyncSession, video_id: str) -> tuple[VideoAsset, str]:
    row = (
        await db.execute(
            select(VideoAsset, CourseVersion.course_id)
            .join(Lesson, Lesson.lesson_id == VideoAsset.lesson_id)
            .join(Module, Module.module_id == Lesson.module_id)
            .join(CourseVersion, CourseVersion.course_version_id == Module.course_version_id)
            .where(VideoAsset.video_id == video_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy video bài giảng.")
    return row[0], row[1]


async def fetch_checkpoints_for_videos(
    db: AsyncSession,
    video_ids: list[str],
    student_id: uuid.UUID,
    include_staff_answers: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Load ordered interactive checkpoints & student progress for a set of videos."""
    if not video_ids:
        return {}

    cp_rows = (
        await db.execute(
            select(VideoCheckpoint, BankQuestion)
            .join(BankQuestion, BankQuestion.question_id == VideoCheckpoint.question_id)
            .where(VideoCheckpoint.video_id.in_(video_ids), VideoCheckpoint.is_active.is_(True))
            .order_by(VideoCheckpoint.trigger_seconds.asc(), VideoCheckpoint.order_index.asc())
        )
    ).all()

    cp_ids = [cp.checkpoint_id for cp, _ in cp_rows]
    attempts_map: dict[str, VideoCheckpointAttempt] = {}
    if cp_ids and not include_staff_answers:
        att_rows = (
            await db.execute(
                select(VideoCheckpointAttempt).where(
                    VideoCheckpointAttempt.checkpoint_id.in_(cp_ids),
                    VideoCheckpointAttempt.student_id == student_id,
                )
            )
        ).scalars().all()
        attempts_map = {a.checkpoint_id: a for a in att_rows}

    result: dict[str, list[dict[str, Any]]] = {}
    for cp, q in cp_rows:
        att = attempts_map.get(cp.checkpoint_id)
        q_payload = sanitize_student_question(q)
        review_payload: dict[str, Any] | None = None

        if include_staff_answers:
            q_payload["answer_key_json"] = q.answer_key_json
            q_payload["explanation"] = q.explanation
        elif att is not None:
            graded = score_question_2025(
                question_format=q.question_format,
                metadata=q.metadata_json,
                answer_key=q.answer_key_json,
                submitted_answer=att.last_answer_json.get("answer"),
                weight=Decimal("1.00"),
            )
            review_payload = {
                "is_correct": att.is_correct,
                "score_awarded": float(att.score_awarded),
                "correct_answer": graded["correct_answer"],
                "explanation": q.explanation,
            }

        result.setdefault(cp.video_id, []).append({
            "checkpoint_id": cp.checkpoint_id,
            "video_id": cp.video_id,
            "question_id": cp.question_id,
            "trigger_seconds": cp.trigger_seconds,
            "is_required": cp.is_required,
            "retry_allowed": cp.retry_allowed,
            "order_index": cp.order_index,
            "completed": att is not None,
            "last_is_correct": att.is_correct if att is not None else None,
            "attempts_count": att.attempts_count if att is not None else 0,
            "last_answer": att.last_answer_json.get("answer") if att is not None else None,
            "question": q_payload,
            "review": review_payload,
        })

    return result


@router.get("/by-video/{video_id}")
async def list_video_checkpoints(
    video_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _, course_id = await _resolve_video_and_course(db, video_id)
    is_staff = bool(current_user.roles & {"instructor", "admin"})
    if is_staff:
        await assert_course_staff_access(db, course_id, current_user)
    grouped = await fetch_checkpoints_for_videos(
        db, [video_id], current_user.user_id, include_staff_answers=is_staff
    )
    return grouped.get(video_id, [])


@router.post("/by-video/{video_id}", status_code=status.HTTP_201_CREATED)
async def create_video_checkpoint(
    video_id: str,
    payload: VideoCheckpointCreate,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    video, course_id = await _resolve_video_and_course(db, video_id)
    await assert_course_staff_access(db, course_id, current_user)

    if payload.trigger_seconds >= video.duration_seconds:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Mốc thời gian phải nhỏ hơn thời lượng video ({video.duration_seconds} giây).",
        )

    question = await db.get(BankQuestion, payload.question_id)
    if question is None or not question.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy câu hỏi trong ngân hàng.")
    if question.course_id != course_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Câu hỏi gắn vào video phải thuộc cùng môn học.",
        )

    dup = (
        await db.execute(
            select(VideoCheckpoint).where(
                VideoCheckpoint.video_id == video_id,
                VideoCheckpoint.trigger_seconds == payload.trigger_seconds,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Video đã có điểm dừng bài tập tại mốc giây này.",
        )

    cp_id = f"VCP-{uuid.uuid4().hex[:10].upper()}"
    row = VideoCheckpoint(
        checkpoint_id=cp_id,
        video_id=video_id,
        question_id=payload.question_id,
        trigger_seconds=payload.trigger_seconds,
        is_required=payload.is_required,
        retry_allowed=payload.retry_allowed,
        order_index=payload.order_index,
        is_active=True,
    )
    db.add(row)
    await db.commit()

    grouped = await fetch_checkpoints_for_videos(
        db, [video_id], current_user.user_id, include_staff_answers=True
    )
    created = next(item for item in grouped[video_id] if item["checkpoint_id"] == cp_id)
    return created


@router.patch("/{checkpoint_id}")
async def update_video_checkpoint(
    checkpoint_id: str,
    payload: VideoCheckpointUpdate,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cp = await db.get(VideoCheckpoint, checkpoint_id)
    if cp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy điểm dừng video.")
    video, course_id = await _resolve_video_and_course(db, cp.video_id)
    await assert_course_staff_access(db, course_id, current_user)

    updates = payload.model_dump(exclude_unset=True)
    if "trigger_seconds" in updates:
        new_sec = updates["trigger_seconds"]
        if new_sec >= video.duration_seconds:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Mốc thời gian phải nhỏ hơn thời lượng video ({video.duration_seconds} giây).",
            )
        clash = (
            await db.execute(
                select(VideoCheckpoint).where(
                    VideoCheckpoint.video_id == cp.video_id,
                    VideoCheckpoint.trigger_seconds == new_sec,
                    VideoCheckpoint.checkpoint_id != checkpoint_id,
                )
            )
        ).scalar_one_or_none()
        if clash is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Mốc thời gian này đã tồn tại.")

    for k, v in updates.items():
        setattr(cp, k, v)
    await db.commit()

    grouped = await fetch_checkpoints_for_videos(
        db, [cp.video_id], current_user.user_id, include_staff_answers=True
    )
    for item in grouped.get(cp.video_id, []):
        if item["checkpoint_id"] == checkpoint_id:
            return item
    return {"checkpoint_id": checkpoint_id, "is_active": cp.is_active}


@router.delete("/{checkpoint_id}")
async def delete_video_checkpoint(
    checkpoint_id: str,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    cp = await db.get(VideoCheckpoint, checkpoint_id)
    if cp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy điểm dừng video.")
    _, course_id = await _resolve_video_and_course(db, cp.video_id)
    await assert_course_staff_access(db, course_id, current_user)

    await db.delete(cp)
    await db.commit()
    return {"status": "deleted", "checkpoint_id": checkpoint_id}


@router.post("/{checkpoint_id}/attempt")
async def attempt_video_checkpoint(
    checkpoint_id: str,
    payload: VideoCheckpointAttemptRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cp = await db.get(VideoCheckpoint, checkpoint_id)
    if cp is None or not cp.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy điểm dừng tương tác.")

    q = await db.get(BankQuestion, cp.question_id)
    if q is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy câu hỏi tương tác.")

    graded = score_question_2025(
        question_format=q.question_format,
        metadata=q.metadata_json,
        answer_key=q.answer_key_json,
        submitted_answer=payload.answer,
        weight=Decimal("1.00"),
    )

    now_utc = datetime.now(timezone.utc)
    att = (
        await db.execute(
            select(VideoCheckpointAttempt).where(
                VideoCheckpointAttempt.checkpoint_id == checkpoint_id,
                VideoCheckpointAttempt.student_id == current_user.user_id,
            )
        )
    ).scalar_one_or_none()

    if att is None:
        att = VideoCheckpointAttempt(
            attempt_id=f"VCA-{uuid.uuid4().hex[:12].upper()}",
            checkpoint_id=checkpoint_id,
            student_id=current_user.user_id,
            last_answer_json={"answer": payload.answer},
            is_correct=graded["is_correct"],
            score_awarded=graded["score"],
            attempts_count=1,
            completed_at=now_utc,
        )
        db.add(att)
    else:
        att.last_answer_json = {"answer": payload.answer}
        att.is_correct = graded["is_correct"]
        att.score_awarded = graded["score"]
        att.attempts_count += 1
        att.completed_at = now_utc

    await db.commit()
    await db.refresh(att)

    return {
        "checkpoint_id": checkpoint_id,
        "question_id": q.question_id,
        "is_correct": graded["is_correct"],
        "score_awarded": float(graded["score"]),
        "max_score": float(graded["max_score"]),
        "hits": graded["hits"],
        "correct_answer": graded["correct_answer"],
        "explanation": q.explanation,
        "retry_allowed": cp.retry_allowed,
        "attempts_count": att.attempts_count,
        "can_resume": True,
    }
