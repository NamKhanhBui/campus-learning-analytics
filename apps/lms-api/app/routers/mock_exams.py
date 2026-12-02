"""Multi-Grade (10, 11, 12) Mock Exam, Midterm/Semester/THPT-2025 & Anti-Cheating Proctoring API."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user, require_roles
from app.db.session import get_db
from app.models.exam_2025 import (
    BankQuestion,
    ExamViolation,
    MockExamQuestion,
    MockExamSession,
    MockExamTemplate,
)
from app.models.lms import Course, Enrollment, Lesson, StudentProfile, User
from app.routers.practice import _detect_student_grade, sanitize_student_question
from app.routers.question_bank import assert_course_staff_access, create_bank_questions_batch
from app.schemas.exam_2025 import (
    ExamViolationReport,
    MockExamCreateRequest,
    MockExamDraftRequest,
    MockExamStartRequest,
    MockExamSubmitRequest,
)
from app.services.document_parser_2025 import extract_text_from_document, parse_vietnamese_questions
from app.services.exam_scoring_2025 import grade_mock_exam
from app.services.outbox import add_outbox_event, resolve_student_identifier

router = APIRouter(prefix="/mock-exams", tags=["Mock Exams & Proctoring"])
STAFF_ROLES = require_roles("instructor", "admin")


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _subject_code_from_course(course_id: str) -> str:
    for prefix in ("TOAN", "VAN", "ANH", "SU", "LY", "HOA", "SINH", "TIN", "GDKTPL"):
        if course_id.startswith(prefix):
            return prefix
    return "TOAN"


async def _load_template_items(db: AsyncSession, exam_id: str) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(MockExamQuestion, BankQuestion)
            .join(BankQuestion, BankQuestion.question_id == MockExamQuestion.question_id)
            .where(MockExamQuestion.exam_id == exam_id)
            .order_by(MockExamQuestion.part_number.asc(), MockExamQuestion.order_index.asc())
        )
    ).all()
    items: list[dict[str, Any]] = []
    for mq, bq in rows:
        items.append({
            "question_id": bq.question_id,
            "part_number": mq.part_number,
            "order_index": mq.order_index,
            "points_weight": mq.points_weight,
            "track_tag": mq.track_tag,
            "question_format": bq.question_format,
            "metadata_json": bq.metadata_json,
            "answer_key_json": bq.answer_key_json,
            "explanation": bq.explanation,
            "model": bq,
        })
    return items


def _build_session_questions_view(
    items_by_qid: dict[str, dict[str, Any]],
    question_order: list[str],
    option_shuffle: dict[str, list[str]],
) -> list[dict[str, Any]]:
    ordered_views: list[dict[str, Any]] = []
    for qid in question_order:
        it = items_by_qid.get(qid)
        if not it:
            continue
        bq: BankQuestion = it["model"]
        q_dict = sanitize_student_question(bq, part_number=it["part_number"])
        q_dict["points_weight"] = float(it["points_weight"])
        if bq.question_format == "multiple_choice" and qid in option_shuffle:
            opts_by_key = {o["key"]: o for o in q_dict["metadata"].get("options", [])}
            shuffled_opts = [opts_by_key[k] for k in option_shuffle[qid] if k in opts_by_key]
            if shuffled_opts:
                q_dict["metadata"] = {**q_dict["metadata"], "options": shuffled_opts}
        ordered_views.append(q_dict)
    return ordered_views


async def _finalize_exam_session(
    db: AsyncSession,
    sess: MockExamSession,
    tpl: MockExamTemplate,
    target_status: str,
    now_utc: datetime,
    require_explicit_track: bool = True,
) -> MockExamSession:
    items = await _load_template_items(db, tpl.exam_id)
    has_tracks = any(it["track_tag"] != "common" for it in items)
    selected_track = sess.selected_track
    if has_tracks and selected_track not in ("cs_track", "applied_track"):
        if require_explicit_track:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Thí sinh cần chọn phân ban Tin học (cs_track hoặc applied_track) trước khi nộp bài.",
            )
        selected_track = "cs_track"
        sess.selected_track = selected_track

    try:
        graded = grade_mock_exam(items, sess.draft_answers_json or {}, selected_track=selected_track)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    sess.status = target_status
    sess.submitted_at = now_utc
    sess.total_score = graded["total_score"]
    sess.score_breakdown_json = {
        "max_score": float(graded["max_score"]),
        "part_scores": {k: float(v) for k, v in graded["part_scores"].items()},
        "per_question": graded["per_question"],
    }

    # Optional Outbox integration matching DATA_CONTRACTS.md (schemaVersion = "1.0.0")
    if tpl.lesson_id:
        enrollment: Enrollment | None = None
        if sess.enrollment_id:
            enrollment = await db.get(Enrollment, sess.enrollment_id)
        if enrollment is None:
            enrollment = (
                await db.execute(
                    select(Enrollment)
                    .where(
                        Enrollment.student_id == sess.student_id,
                        Enrollment.course_id == tpl.course_id,
                        Enrollment.status == "active",
                    )
                    .order_by(Enrollment.enrolled_at.desc())
                )
            ).scalars().first()
        lesson = await db.get(Lesson, tpl.lesson_id)
        if enrollment is not None and lesson is not None:
            student_code = await resolve_student_identifier(db, sess.student_id)
            started_utc = _ensure_utc(sess.started_at)
            time_spent = max(0, int((now_utc - started_utc).total_seconds()))
            await add_outbox_event(
                db,
                enrollment=enrollment,
                student_code=student_code,
                lesson_id=lesson.lesson_id,
                event_type="assessment_submitted",
                payload={
                    "attemptId": sess.session_id,
                    "score": float(graded["total_score"]),
                    "maxScore": float(graded["max_score"]),
                    "timeSpentSeconds": time_spent,
                },
                client_timestamp=now_utc,
                server_now=now_utc,
            )

    await db.commit()
    await db.refresh(sess)
    return sess


async def _serialize_session_response(db: AsyncSession, sess: MockExamSession, tpl: MockExamTemplate) -> dict[str, Any]:
    items = await _load_template_items(db, tpl.exam_id)
    items_by_qid = {it["question_id"]: it for it in items}
    questions_view = _build_session_questions_view(
        items_by_qid,
        list(sess.question_order_json or []),
        dict(sess.option_shuffle_json or {}),
    )
    now_utc = datetime.now(timezone.utc)
    expires_utc = _ensure_utc(sess.expires_at)
    remaining_seconds = max(0, int((expires_utc - now_utc).total_seconds())) if sess.status == "in_progress" else 0

    payload: dict[str, Any] = {
        "session_id": sess.session_id,
        "exam_id": tpl.exam_id,
        "exam_title": tpl.title,
        "course_id": tpl.course_id,
        "grade_level": tpl.grade_level,
        "exam_type": tpl.exam_type,
        "subject_code": tpl.subject_code,
        "duration_minutes": tpl.duration_minutes,
        "requires_track_selection": any(it["track_tag"] != "common" for it in items),
        "selected_track": sess.selected_track,
        "status": sess.status,
        "violation_count": sess.violation_count,
        "max_violations": tpl.max_violations,
        "started_at": _ensure_utc(sess.started_at).isoformat(),
        "expires_at": expires_utc.isoformat(),
        "remaining_seconds": remaining_seconds,
        "draft_answers": dict(sess.draft_answers_json or {}),
        "questions": questions_view,
    }

    if sess.status != "in_progress":
        v_rows = (
            await db.execute(
                select(ExamViolation)
                .where(ExamViolation.session_id == sess.session_id)
                .order_by(ExamViolation.occurred_at.asc())
            )
        ).scalars().all()
        payload["submitted_at"] = _ensure_utc(sess.submitted_at).isoformat() if sess.submitted_at else None
        payload["total_score"] = float(sess.total_score) if sess.total_score is not None else 0.0
        payload["score_breakdown"] = sess.score_breakdown_json
        payload["violations"] = [
            {
                "violation_id": v.violation_id,
                "violation_type": v.violation_type,
                "detail_json": v.detail_json,
                "occurred_at": _ensure_utc(v.occurred_at).isoformat(),
            }
            for v in v_rows
        ]
    return payload


@router.get("")
async def list_mock_exams(
    grade_level: str | None = Query(default=None, pattern="^(10|11|12)$"),
    exam_type: str | None = Query(default=None, pattern="^(midterm|semester|thpt_qg_2025)$"),
    course_id: str | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    suggested_grade = await _detect_student_grade(db, current_user.user_id)
    stmt = (
        select(MockExamTemplate, Course.course_name)
        .join(Course, Course.course_id == MockExamTemplate.course_id)
        .where(MockExamTemplate.is_published.is_(True))
    )
    if grade_level:
        stmt = stmt.where(MockExamTemplate.grade_level == grade_level)
    if exam_type:
        stmt = stmt.where(MockExamTemplate.exam_type == exam_type)
    if course_id:
        stmt = stmt.where(MockExamTemplate.course_id == course_id)

    tpl_rows = (
        await db.execute(
            stmt.order_by(MockExamTemplate.grade_level.desc(), MockExamTemplate.exam_type, MockExamTemplate.exam_id)
        )
    ).all()

    sess_rows = (
        await db.execute(
            select(MockExamSession)
            .where(MockExamSession.student_id == current_user.user_id)
            .order_by(MockExamSession.started_at.desc())
        )
    ).scalars().all()
    sess_by_exam: dict[str, list[MockExamSession]] = {}
    for s in sess_rows:
        sess_by_exam.setdefault(s.exam_id, []).append(s)

    items = []
    for tpl, cname in tpl_rows:
        my_sessions = sess_by_exam.get(tpl.exam_id, [])
        active_sess = next((s for s in my_sessions if s.status == "in_progress"), None)
        scores = [float(s.total_score) for s in my_sessions if s.total_score is not None]
        items.append({
            "exam_id": tpl.exam_id,
            "course_id": tpl.course_id,
            "course_name": cname,
            "grade_level": tpl.grade_level,
            "exam_type": tpl.exam_type,
            "semester_term": tpl.semester_term,
            "title": tpl.title,
            "subject_code": tpl.subject_code,
            "duration_minutes": tpl.duration_minutes,
            "part1_count": tpl.part1_count,
            "part2_count": tpl.part2_count,
            "part3_count": tpl.part3_count,
            "max_violations": tpl.max_violations,
            "attempts_count": len(my_sessions),
            "best_score": max(scores) if scores else None,
            "in_progress_session_id": active_sess.session_id if active_sess else None,
            "latest_session_id": my_sessions[0].session_id if my_sessions else None,
        })

    return {
        "suggested_grade": suggested_grade,
        "items": items,
    }


@router.get("/instructor/managed")
async def list_instructor_managed_exams(
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List exam templates managed by the current instructor (or all for admin) with session counts."""
    stmt = select(MockExamTemplate, Course.course_name).join(Course, Course.course_id == MockExamTemplate.course_id)
    if "admin" not in current_user.roles:
        stmt = stmt.where(Course.instructor_id == current_user.user_id)
    rows = (await db.execute(stmt.order_by(MockExamTemplate.created_at.desc(), MockExamTemplate.exam_id))).all()

    exam_ids = [t.exam_id for t, _ in rows]
    counts_map: dict[str, int] = {}
    if exam_ids:
        cnt_rows = (
            await db.execute(
                select(MockExamSession.exam_id, func.count(MockExamSession.session_id))
                .where(MockExamSession.exam_id.in_(exam_ids))
                .group_by(MockExamSession.exam_id)
            )
        ).all()
        counts_map = {eid: int(cnt) for eid, cnt in cnt_rows}

    return [
        {
            "exam_id": tpl.exam_id,
            "course_id": tpl.course_id,
            "course_name": cname,
            "grade_level": tpl.grade_level,
            "exam_type": tpl.exam_type,
            "semester_term": tpl.semester_term,
            "title": tpl.title,
            "duration_minutes": tpl.duration_minutes,
            "max_violations": tpl.max_violations,
            "sessions_count": counts_map.get(tpl.exam_id, 0),
        }
        for tpl, cname in rows
    ]


async def _build_exam_template_from_questions(
    db: AsyncSession,
    *,
    course_id: str,
    grade_level: str,
    exam_type: str,
    semester_term: str | None,
    title: str,
    duration_minutes: int,
    max_violations: int,
    selected_qs: list[BankQuestion],
    created_by: uuid.UUID,
) -> dict[str, Any]:
    part_map = {"multiple_choice": 1, "true_false_4": 2, "short_answer": 3}
    selected_qs = sorted(selected_qs, key=lambda q: (part_map[q.question_format], q.question_id))

    p1 = [q for q in selected_qs if q.question_format == "multiple_choice"]
    p2 = [q for q in selected_qs if q.question_format == "true_false_4"]
    p3 = [q for q in selected_qs if q.question_format == "short_answer"]

    total_units = Decimal(len(p1)) * Decimal("0.25") + Decimal(len(p2)) * Decimal("1.00") + Decimal(len(p3)) * Decimal("0.50")
    scale = Decimal("10.00") / total_units if total_units > 0 else Decimal("1.00")

    def _w(base: Decimal) -> Decimal:
        return (base * scale).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    w1, w2, w3 = _w(Decimal("0.25")), _w(Decimal("1.00")), _w(Decimal("0.50"))
    ex_id = f"EX-{course_id}-{uuid.uuid4().hex[:6].upper()}"
    tpl = MockExamTemplate(
        exam_id=ex_id,
        course_id=course_id,
        grade_level=grade_level,
        exam_type=exam_type,
        semester_term=semester_term,
        title=title,
        subject_code=_subject_code_from_course(course_id),
        duration_minutes=duration_minutes,
        part1_count=len(p1),
        part2_count=len(p2),
        part3_count=len(p3),
        scoring_rules_json={
            "part1_point": str(w1),
            "part2_point": str(w2),
            "part3_point": str(w3),
            "part2_selected_count": len(p2),
        },
        max_violations=max_violations,
        is_published=True,
        created_by=created_by,
    )
    db.add(tpl)
    await db.flush()

    for idx, q in enumerate(selected_qs, start=1):
        pn = part_map[q.question_format]
        pw = w1 if pn == 1 else (w2 if pn == 2 else w3)
        db.add(
            MockExamQuestion(
                exam_id=ex_id,
                question_id=q.question_id,
                part_number=pn,
                order_index=idx,
                points_weight=pw,
                track_tag=q.track_tag,
            )
        )

    await db.commit()
    return {
        "exam_id": tpl.exam_id,
        "title": tpl.title,
        "course_id": tpl.course_id,
        "grade_level": tpl.grade_level,
        "exam_type": tpl.exam_type,
        "duration_minutes": tpl.duration_minutes,
        "max_violations": tpl.max_violations,
        "part1_count": tpl.part1_count,
        "part2_count": tpl.part2_count,
        "part3_count": tpl.part3_count,
        "total_questions": len(selected_qs),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_mock_exam_template(
    payload: MockExamCreateRequest,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await assert_course_staff_access(db, payload.course_id, current_user)
    if payload.exam_type == "thpt_qg_2025" and payload.grade_level != "12":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Kỳ thi thử THPT Quốc gia 2025 chỉ áp dụng cho khối lớp 12.",
        )

    q_stmt = select(BankQuestion).where(
        BankQuestion.course_id == payload.course_id,
        BankQuestion.is_active.is_(True),
    )
    if payload.question_ids:
        q_stmt = q_stmt.where(BankQuestion.question_id.in_(payload.question_ids))
    selected_qs = list((await db.execute(q_stmt.order_by(BankQuestion.question_id))).scalars().all())
    if not selected_qs:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Ngân hàng câu hỏi của môn học này chưa có câu hỏi khả dụng để tạo đề.",
        )

    return await _build_exam_template_from_questions(
        db,
        course_id=payload.course_id,
        grade_level=payload.grade_level,
        exam_type=payload.exam_type,
        semester_term=payload.semester_term,
        title=payload.title,
        duration_minutes=payload.duration_minutes,
        max_violations=payload.max_violations,
        selected_qs=selected_qs,
        created_by=current_user.user_id,
    )


@router.post("/import-document", status_code=status.HTTP_201_CREATED)
async def import_mock_exam_from_document(
    course_id: str = Form(...),
    grade_level: str = Form(...),
    exam_type: str = Form(...),
    title: str = Form(...),
    duration_minutes: int = Form(45),
    max_violations: int = Form(3),
    semester_term: str | None = Form(default=None),
    module_id: str | None = Form(default=None),
    lesson_id: str | None = Form(default=None),
    topic: str = Form(default="Đề thi tải lên từ tệp"),
    file: UploadFile = File(...),
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Parse a Word (.docx) or PDF (.pdf) exam file and immediately publish a Mock Exam template."""
    await assert_course_staff_access(db, course_id, current_user)
    if grade_level not in ("10", "11", "12"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Khối lớp phải là 10, 11 hoặc 12.")
    if exam_type not in ("midterm", "semester", "thpt_qg_2025"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Loại kỳ thi không hợp lệ.")
    if exam_type == "thpt_qg_2025" and grade_level != "12":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Kỳ thi thử THPT Quốc gia 2025 chỉ áp dụng cho khối lớp 12.",
        )

    raw_bytes = await file.read()
    try:
        raw_text = extract_text_from_document(file.filename or "", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    parsed = parse_vietnamese_questions(raw_text, default_topic=topic.strip() or "Đề thi tải lên từ tệp")
    if not parsed["questions"]:
        detail_msg = parsed["warnings"][0] if parsed["warnings"] else "Không tìm thấy câu hỏi hợp lệ trong tệp."
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail_msg)

    created_qs = await create_bank_questions_batch(
        db,
        course_id=course_id,
        grade_level=grade_level,
        module_id=module_id or None,
        lesson_id=lesson_id or None,
        questions_data=parsed["questions"],
        created_by=current_user.user_id,
    )
    result = await _build_exam_template_from_questions(
        db,
        course_id=course_id,
        grade_level=grade_level,
        exam_type=exam_type,
        semester_term=semester_term,
        title=title.strip(),
        duration_minutes=duration_minutes,
        max_violations=max_violations,
        selected_qs=created_qs,
        created_by=current_user.user_id,
    )
    result["warnings"] = parsed["warnings"]
    return result


@router.post("/{exam_id}/start")
async def start_or_resume_mock_exam(
    exam_id: str,
    payload: MockExamStartRequest | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tpl = await db.get(MockExamTemplate, exam_id)
    if tpl is None or not tpl.is_published:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề thi.")

    now_utc = datetime.now(timezone.utc)
    existing = (
        await db.execute(
            select(MockExamSession)
            .where(
                MockExamSession.exam_id == exam_id,
                MockExamSession.student_id == current_user.user_id,
                MockExamSession.status == "in_progress",
            )
            .order_by(MockExamSession.started_at.desc())
        )
    ).scalars().first()

    if existing is not None:
        if now_utc <= _ensure_utc(existing.expires_at):
            return await _serialize_session_response(db, existing, tpl)
        await _finalize_exam_session(
            db, existing, tpl, "auto_submitted_timeout", _ensure_utc(existing.expires_at), require_explicit_track=False
        )

    items = await _load_template_items(db, exam_id)
    if not items:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Đề thi chưa có câu hỏi.")

    # Shuffle deterministically within each part so Part I -> Part II -> Part III stays structured
    part_buckets: dict[int, list[dict[str, Any]]] = {1: [], 2: [], 3: []}
    for it in items:
        part_buckets.setdefault(it["part_number"], []).append(it)

    question_order: list[str] = []
    option_shuffle: dict[str, list[str]] = {}
    for p_num in (1, 2, 3):
        bucket = part_buckets.get(p_num, [])
        if p_num == 2:
            common_b = [x for x in bucket if x["track_tag"] == "common"]
            track_b = [x for x in bucket if x["track_tag"] != "common"]
            random.shuffle(common_b)
            track_b.sort(key=lambda x: (x["track_tag"], x["order_index"]))
            ordered_p = common_b + track_b
        else:
            random.shuffle(bucket)
            ordered_p = bucket

        for it in ordered_p:
            qid = it["question_id"]
            question_order.append(qid)
            if it["question_format"] == "multiple_choice":
                keys = ["A", "B", "C", "D"]
                random.shuffle(keys)
                option_shuffle[qid] = keys

    enr_id = payload.enrollment_id if payload else None
    sid = f"EXS-{uuid.uuid4().hex[:12].upper()}"
    expires_at = now_utc + timedelta(minutes=tpl.duration_minutes)

    sess = MockExamSession(
        session_id=sid,
        exam_id=exam_id,
        student_id=current_user.user_id,
        enrollment_id=enr_id,
        question_order_json=question_order,
        option_shuffle_json=option_shuffle,
        draft_answers_json={},
        status="in_progress",
        violation_count=0,
        started_at=now_utc,
        expires_at=expires_at,
    )
    db.add(sess)
    await db.commit()
    await db.refresh(sess)
    return await _serialize_session_response(db, sess, tpl)


@router.get("/sessions/{session_id}")
async def get_mock_exam_session(
    session_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    sess = await db.get(MockExamSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên làm bài.")
    tpl = await db.get(MockExamTemplate, sess.exam_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề thi.")

    if sess.student_id != current_user.user_id:
        is_staff = bool(current_user.roles & {"instructor", "admin"})
        if not is_staff:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền xem phiên làm bài này.")
        await assert_course_staff_access(db, tpl.course_id, current_user)

    now_utc = datetime.now(timezone.utc)
    if sess.status == "in_progress" and now_utc > _ensure_utc(sess.expires_at):
        await _finalize_exam_session(db, sess, tpl, "auto_submitted_timeout", now_utc, require_explicit_track=False)

    return await _serialize_session_response(db, sess, tpl)


@router.put("/sessions/{session_id}/draft")
async def save_mock_exam_draft(
    session_id: str,
    payload: MockExamDraftRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    sess = await db.get(MockExamSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên làm bài.")
    if sess.student_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền chỉnh sửa phiên làm bài này.")
    if sess.status != "in_progress":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Phiên làm bài đã kết thúc hoặc đã bị thu bài.")

    tpl = await db.get(MockExamTemplate, sess.exam_id)
    assert tpl is not None
    now_utc = datetime.now(timezone.utc)
    if now_utc > _ensure_utc(sess.expires_at):
        await _finalize_exam_session(db, sess, tpl, "auto_submitted_timeout", now_utc, require_explicit_track=False)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Đã hết thời gian làm bài; hệ thống đã khóa bài tự động.")

    merged = dict(sess.draft_answers_json or {})
    merged.update(payload.answers)
    sess.draft_answers_json = merged
    if payload.selected_track is not None:
        sess.selected_track = payload.selected_track

    await db.commit()
    return {
        "session_id": session_id,
        "saved_count": len(merged),
        "remaining_seconds": max(0, int((_ensure_utc(sess.expires_at) - now_utc).total_seconds())),
    }


@router.post("/sessions/{session_id}/submit")
async def submit_mock_exam(
    session_id: str,
    payload: MockExamSubmitRequest | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    sess = await db.get(MockExamSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên làm bài.")
    if sess.student_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền nộp bài cho phiên này.")
    tpl = await db.get(MockExamTemplate, sess.exam_id)
    assert tpl is not None

    if sess.status != "in_progress":
        return await _serialize_session_response(db, sess, tpl)

    now_utc = datetime.now(timezone.utc)
    if now_utc > _ensure_utc(sess.expires_at):
        # Strictly grade only pre-deadline saved draft_answers_json, ignore late payload
        await _finalize_exam_session(db, sess, tpl, "auto_submitted_timeout", now_utc, require_explicit_track=False)
    else:
        if payload:
            if payload.answers:
                merged = dict(sess.draft_answers_json or {})
                merged.update(payload.answers)
                sess.draft_answers_json = merged
            if payload.selected_track is not None:
                sess.selected_track = payload.selected_track
        await _finalize_exam_session(db, sess, tpl, "submitted", now_utc, require_explicit_track=True)

    return await _serialize_session_response(db, sess, tpl)


@router.post("/sessions/{session_id}/violations")
async def report_exam_violation(
    session_id: str,
    payload: ExamViolationReport,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    # Lock session row with SELECT ... FOR UPDATE (row lock on Postgres; serialized on SQLite)
    sess = (
        await db.execute(
            select(MockExamSession)
            .where(MockExamSession.session_id == session_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên làm bài.")
    if sess.student_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền thao tác phiên này.")

    tpl = await db.get(MockExamTemplate, sess.exam_id)
    assert tpl is not None
    now_utc = datetime.now(timezone.utc)

    if sess.status != "in_progress":
        return {
            "session_id": session_id,
            "status": sess.status,
            "violation_count": sess.violation_count,
            "max_violations": tpl.max_violations,
            "auto_submitted": True,
            "total_score": float(sess.total_score) if sess.total_score is not None else 0.0,
        }

    db.add(
        ExamViolation(
            session_id=session_id,
            violation_type=payload.violation_type,
            detail_json=payload.detail_json,
            occurred_at=now_utc,
        )
    )
    sess.violation_count += 1

    auto_submitted = False
    if sess.violation_count >= tpl.max_violations:
        auto_submitted = True
        await _finalize_exam_session(
            db, sess, tpl, "auto_submitted_violation", now_utc, require_explicit_track=False
        )
    else:
        await db.commit()
        await db.refresh(sess)

    return {
        "session_id": session_id,
        "status": sess.status,
        "violation_count": sess.violation_count,
        "max_violations": tpl.max_violations,
        "auto_submitted": auto_submitted,
        "total_score": float(sess.total_score) if sess.total_score is not None else None,
    }


@router.get("/{exam_id}/sessions")
async def list_exam_sessions_for_proctor(
    exam_id: str,
    current_user: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tpl = await db.get(MockExamTemplate, exam_id)
    if tpl is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề thi.")
    await assert_course_staff_access(db, tpl.course_id, current_user)

    rows = (
        await db.execute(
            select(MockExamSession, User.full_name, StudentProfile.student_code, StudentProfile.class_name)
            .join(User, User.user_id == MockExamSession.student_id)
            .outerjoin(StudentProfile, StudentProfile.user_id == MockExamSession.student_id)
            .where(MockExamSession.exam_id == exam_id)
            .order_by(MockExamSession.started_at.desc())
        )
    ).all()

    sess_ids = [s.session_id for s, _, _, _ in rows]
    viol_by_sess: dict[str, list[dict[str, Any]]] = {}
    if sess_ids:
        v_rows = (
            await db.execute(
                select(ExamViolation)
                .where(ExamViolation.session_id.in_(sess_ids))
                .order_by(ExamViolation.occurred_at.asc())
            )
        ).scalars().all()
        for v in v_rows:
            viol_by_sess.setdefault(v.session_id, []).append({
                "violation_id": v.violation_id,
                "violation_type": v.violation_type,
                "detail_json": v.detail_json,
                "occurred_at": _ensure_utc(v.occurred_at).isoformat(),
            })

    return {
        "exam_id": tpl.exam_id,
        "title": tpl.title,
        "course_id": tpl.course_id,
        "max_violations": tpl.max_violations,
        "sessions": [
            {
                "session_id": s.session_id,
                "student_code": scode or str(s.student_id),
                "full_name": fname,
                "class_name": cname or "—",
                "status": s.status,
                "violation_count": s.violation_count,
                "total_score": float(s.total_score) if s.total_score is not None else None,
                "started_at": _ensure_utc(s.started_at).isoformat(),
                "submitted_at": _ensure_utc(s.submitted_at).isoformat() if s.submitted_at else None,
                "violations": viol_by_sess.get(s.session_id, []),
            }
            for s, fname, scode, cname in rows
        ],
    }
