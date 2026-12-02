"""Read & curriculum management endpoints for LMS Web (Student & Instructor portals)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user, require_roles
from app.db.session import get_db
from app.models.exam_2025 import (
    BankQuestion,
    MockExamSession,
    MockExamTemplate,
    PracticeAnswer,
    PracticeSession,
)
from app.models.lms import (
    Course,
    CourseVersion,
    Enrollment,
    Lesson,
    LessonProgress,
    Module,
    Question,
    QuestionOption,
    Quiz,
    QuizAttempt,
    StudentProfile,
    User,
    VideoAsset,
)

router = APIRouter(prefix="/portal", tags=["LMS Web Portal"])

MANDATORY_PREFIXES = ("TOAN", "VAN", "ANH", "SU")


def _course_category(course_id: str, course_name: str) -> str:
    if "Chuyên đề" in course_name:
        return "Chuyên đề học tập"
    if any(course_id.startswith(p) for p in MANDATORY_PREFIXES):
        return "Môn bắt buộc"
    return "Môn lựa chọn"


@router.get("/student/courses")
async def get_student_courses(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Return enrolled courses for the logged-in student with textbook version & mandatory lesson progress."""
    enrollments = (
        await db.execute(
            select(Enrollment)
            .where(Enrollment.student_id == current_user.user_id)
            .order_by(Enrollment.course_id)
        )
    ).scalars().all()

    if not enrollments:
        return []

    course_ids = {e.course_id for e in enrollments}
    version_ids = {e.course_version_id for e in enrollments}
    enrollment_ids = {e.enrollment_id for e in enrollments}

    courses = {
        c.course_id: c
        for c in (await db.execute(select(Course).where(Course.course_id.in_(course_ids)))).scalars().all()
    }
    versions = {
        v.course_version_id: v
        for v in (await db.execute(select(CourseVersion).where(CourseVersion.course_version_id.in_(version_ids)))).scalars().all()
    }
    modules = (
        await db.execute(select(Module).where(Module.course_version_id.in_(version_ids)))
    ).scalars().all()
    mod_to_ver = {m.module_id: m.course_version_id for m in modules}

    lessons = (
        await db.execute(select(Lesson).where(Lesson.module_id.in_(mod_to_ver.keys())))
    ).scalars().all() if mod_to_ver else []

    lessons_by_ver: dict[str, list[Lesson]] = {}
    for l in lessons:
        cv_id = mod_to_ver[l.module_id]
        lessons_by_ver.setdefault(cv_id, []).append(l)

    progress_rows = (
        await db.execute(
            select(LessonProgress).where(LessonProgress.enrollment_id.in_(enrollment_ids))
        )
    ).scalars().all()
    completed_by_enr: dict[str, set[str]] = {}
    for p in progress_rows:
        if p.status == "completed":
            completed_by_enr.setdefault(p.enrollment_id, set()).add(p.lesson_id)

    result = []
    for enr in enrollments:
        c = courses.get(enr.course_id)
        v = versions.get(enr.course_version_id)
        if not c or not v:
            continue
        ver_lessons = lessons_by_ver.get(enr.course_version_id, [])
        mandatory_ids = {l.lesson_id for l in ver_lessons if l.is_mandatory}
        done_ids = completed_by_enr.get(enr.enrollment_id, set())
        done_mandatory = len(mandatory_ids & done_ids)

        result.append({
            "enrollment_id": enr.enrollment_id,
            "course_id": c.course_id,
            "course_name": c.course_name,
            "department": c.department,
            "category": _course_category(c.course_id, c.course_name),
            "course_version_id": v.course_version_id,
            "version_label": v.version_label,
            "effective_from": v.effective_from.isoformat(),
            "completed_mandatory": done_mandatory,
            "total_mandatory": len(mandatory_ids),
            "completed_total": len(done_ids),
            "total_lessons": len(ver_lessons),
            "status": enr.status,
        })
    return result


@router.get("/course-versions/{course_version_id}/tree")
async def get_course_version_tree(
    course_version_id: str,
    enrollment_id: str | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return full curriculum tree (modules -> lessons -> video/quiz) + student progress."""
    version = await db.get(CourseVersion, course_version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên bản môn học")
    course = await db.get(Course, version.course_id)

    enr: Enrollment | None = None
    if enrollment_id:
        enr = await db.get(Enrollment, enrollment_id)
    elif "student" in current_user.roles:
        enr = await db.scalar(
            select(Enrollment).where(
                Enrollment.student_id == current_user.user_id,
                Enrollment.course_version_id == course_version_id,
            )
        )

    modules = (
        await db.execute(
            select(Module)
            .where(Module.course_version_id == course_version_id)
            .order_by(Module.order_index)
        )
    ).scalars().all()
    mod_ids = [m.module_id for m in modules]

    lessons = (
        await db.execute(
            select(Lesson)
            .where(Lesson.module_id.in_(mod_ids))
            .order_by(Lesson.order_index)
        )
    ).scalars().all() if mod_ids else []
    lesson_ids = [l.lesson_id for l in lessons]

    videos = {
        v.lesson_id: v
        for v in (
            await db.execute(select(VideoAsset).where(VideoAsset.lesson_id.in_(lesson_ids)))
        ).scalars().all()
    } if lesson_ids else {}

    from app.routers.video_checkpoints import fetch_checkpoints_for_videos

    video_ids = [v.video_id for v in videos.values()]
    is_staff = bool(current_user.roles & {"instructor", "admin"})
    checkpoints_by_video = await fetch_checkpoints_for_videos(
        db,
        video_ids,
        current_user.user_id,
        include_staff_answers=is_staff,
    )

    quizzes = {
        q.lesson_id: q
        for q in (
            await db.execute(select(Quiz).where(Quiz.lesson_id.in_(lesson_ids)))
        ).scalars().all()
    } if lesson_ids else {}

    progress_map: dict[str, LessonProgress] = {}
    if enr is not None:
        p_rows = (
            await db.execute(select(LessonProgress).where(LessonProgress.enrollment_id == enr.enrollment_id))
        ).scalars().all()
        progress_map = {p.lesson_id: p for p in p_rows}

    lessons_by_mod: dict[str, list[dict]] = {}
    for l in lessons:
        vid = videos.get(l.lesson_id)
        qz = quizzes.get(l.lesson_id)
        prog = progress_map.get(l.lesson_id)
        lessons_by_mod.setdefault(l.module_id, []).append({
            "lesson_id": l.lesson_id,
            "module_id": l.module_id,
            "title": l.title,
            "lesson_type": l.lesson_type,
            "order_index": l.order_index,
            "is_mandatory": l.is_mandatory,
            "video": {
                "video_id": vid.video_id,
                "duration_seconds": vid.duration_seconds,
                "stream_url": vid.stream_url,
                "checkpoints": checkpoints_by_video.get(vid.video_id, []),
            } if vid else None,
            "quiz": {
                "quiz_id": qz.quiz_id,
                "title": qz.title,
                "time_limit_minutes": qz.time_limit_minutes,
                "pass_percentage": qz.pass_percentage,
                "max_attempts": qz.max_attempts,
            } if qz else None,
            "progress_status": prog.status if prog else "not_started",
            "watch_time_seconds": prog.watch_time_seconds if prog else 0,
        })

    return {
        "course": {
            "course_id": course.course_id if course else version.course_id,
            "course_name": course.course_name if course else "",
            "department": course.department if course else "",
        },
        "version": {
            "course_version_id": version.course_version_id,
            "version_label": version.version_label,
            "effective_from": version.effective_from.isoformat(),
            "is_active": version.is_active,
        },
        "enrollment_id": enr.enrollment_id if enr else None,
        "modules": [
            {
                "module_id": m.module_id,
                "title": m.title,
                "order_index": m.order_index,
                "lessons": lessons_by_mod.get(m.module_id, []),
            }
            for m in modules
        ],
    }


@router.get("/quizzes/{quiz_id}/take")
async def get_quiz_for_taking(
    quiz_id: str,
    enrollment_id: str | None = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return quiz questions and options (stripping is_correct for students)."""
    quiz = await db.get(Quiz, quiz_id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề kiểm tra")

    is_staff = bool(current_user.roles.intersection({"admin", "instructor"}))
    attempts_used = 0
    if enrollment_id:
        attempts = (
            await db.execute(
                select(QuizAttempt).where(
                    QuizAttempt.enrollment_id == enrollment_id,
                    QuizAttempt.quiz_id == quiz_id,
                )
            )
        ).scalars().all()
        attempts_used = len(attempts)

    questions = (
        await db.execute(
            select(Question).where(Question.quiz_id == quiz_id).order_by(Question.order_index)
        )
    ).scalars().all()
    q_ids = [q.question_id for q in questions]
    options = (
        await db.execute(
            select(QuestionOption)
            .where(QuestionOption.question_id.in_(q_ids))
            .order_by(QuestionOption.order_index)
        )
    ).scalars().all() if q_ids else []

    opts_by_q: dict[str, list[dict]] = {}
    for o in options:
        opts_by_q.setdefault(o.question_id, []).append({
            "option_id": o.option_id,
            "content": o.content,
            "order_index": o.order_index,
            "is_correct": o.is_correct if is_staff else None,
        })

    return {
        "quiz_id": quiz.quiz_id,
        "lesson_id": quiz.lesson_id,
        "title": quiz.title,
        "time_limit_minutes": quiz.time_limit_minutes,
        "pass_percentage": quiz.pass_percentage,
        "max_attempts": quiz.max_attempts,
        "attempts_used": attempts_used,
        "questions": [
            {
                "question_id": q.question_id,
                "content": q.content,
                "question_type": q.question_type,
                "order_index": q.order_index,
                "options": opts_by_q.get(q.question_id, []),
            }
            for q in questions
        ],
    }


@router.get("/instructor/courses")
async def get_instructor_courses(
    current_user: CurrentUser = Depends(require_roles("instructor", "admin")),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Return courses managed by the logged-in instructor (or all courses for admin) with versions."""
    stmt = select(Course).order_by(Course.course_id)
    if "admin" not in current_user.roles:
        stmt = stmt.where(Course.instructor_id == current_user.user_id)
    courses = (await db.execute(stmt)).scalars().all()
    c_ids = [c.course_id for c in courses]
    versions = (
        await db.execute(
            select(CourseVersion)
            .where(CourseVersion.course_id.in_(c_ids))
            .order_by(CourseVersion.course_version_id)
        )
    ).scalars().all() if c_ids else []

    vers_by_course: dict[str, list[dict]] = {}
    for v in versions:
        vers_by_course.setdefault(v.course_id, []).append({
            "course_version_id": v.course_version_id,
            "version_label": v.version_label,
            "effective_from": v.effective_from.isoformat(),
            "is_active": v.is_active,
        })

    return [
        {
            "course_id": c.course_id,
            "course_name": c.course_name,
            "department": c.department,
            "is_published": c.is_published,
            "versions": vers_by_course.get(c.course_id, []),
        }
        for c in courses
    ]


@router.get("/instructor/students")
async def get_instructor_students(
    grade: str | None = Query(default=None, pattern="^(10|11|12)$"),
    class_name: str | None = None,
    major: str | None = None,
    course_id: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: CurrentUser = Depends(require_roles("instructor", "admin", "analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return student roster by class/grade/major with mandatory lesson completion progress."""
    stmt = (
        select(Enrollment, StudentProfile, User, Course)
        .join(StudentProfile, StudentProfile.user_id == Enrollment.student_id)
        .join(User, User.user_id == Enrollment.student_id)
        .join(Course, Course.course_id == Enrollment.course_id)
    )
    if "instructor" in current_user.roles and "admin" not in current_user.roles and "analyst" not in current_user.roles:
        stmt = stmt.where(Course.instructor_id == current_user.user_id)
    if grade:
        stmt = stmt.where(StudentProfile.class_name.startswith(grade))
    if class_name:
        stmt = stmt.where(StudentProfile.class_name == class_name)
    if major:
        stmt = stmt.where(StudentProfile.major == major)
    if course_id:
        stmt = stmt.where(Enrollment.course_id == course_id)

    rows = (
        await db.execute(
            stmt.order_by(StudentProfile.class_name, StudentProfile.student_code, Enrollment.course_id)
            .limit(limit)
            .offset(offset)
        )
    ).all()

    if not rows:
        return {"items": [], "total_returned": 0}

    enr_ids = {r[0].enrollment_id for r in rows}
    ver_ids = {r[0].course_version_id for r in rows}

    mods = (await db.execute(select(Module).where(Module.course_version_id.in_(ver_ids)))).scalars().all()
    mod_to_ver = {m.module_id: m.course_version_id for m in mods}
    lessons = (
        await db.execute(select(Lesson).where(Lesson.module_id.in_(mod_to_ver.keys()), Lesson.is_mandatory.is_(True)))
    ).scalars().all() if mod_to_ver else []

    mand_by_ver: dict[str, set[str]] = {}
    for l in lessons:
        mand_by_ver.setdefault(mod_to_ver[l.module_id], set()).add(l.lesson_id)

    prog_rows = (
        await db.execute(
            select(LessonProgress).where(
                LessonProgress.enrollment_id.in_(enr_ids),
                LessonProgress.status == "completed",
            )
        )
    ).scalars().all()
    done_by_enr: dict[str, set[str]] = {}
    for p in prog_rows:
        done_by_enr.setdefault(p.enrollment_id, set()).add(p.lesson_id)

    items = []
    for enr, sp, usr, crs in rows:
        mand_set = mand_by_ver.get(enr.course_version_id, set())
        done_cnt = len(mand_set & done_by_enr.get(enr.enrollment_id, set()))
        total_cnt = len(mand_set)
        items.append({
            "enrollment_id": enr.enrollment_id,
            "student_code": sp.student_code,
            "full_name": usr.full_name,
            "class_name": sp.class_name,
            "cohort": sp.cohort,
            "major": sp.major,
            "course_id": crs.course_id,
            "course_name": crs.course_name,
            "course_version_id": enr.course_version_id,
            "completed_mandatory": done_cnt,
            "total_mandatory": total_cnt,
            "progress_pct": round((done_cnt / total_cnt) * 100.0, 2) if total_cnt > 0 else None,
            "status": enr.status,
        })

    return {"items": items, "total_returned": len(items)}


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.fromtimestamp(0, tz=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _infer_grade(course_id: str, explicit_grade: str | None = None) -> str:
    if explicit_grade in ("10", "11", "12"):
        return explicit_grade
    for g in ("12", "11", "10"):
        if course_id.endswith(g) or f"{g}" in course_id:
            return g
    return "12"


@router.get("/instructor/gradebook")
async def get_instructor_gradebook(
    course_id: str | None = Query(default=None),
    grade_level: str | None = Query(default=None, pattern="^(10|11|12)$"),
    category: str = Query(default="all", pattern="^(all|practice|mock_exam|lesson_quiz)$"),
    search: str | None = Query(default=None),
    current_user: CurrentUser = Depends(require_roles("instructor", "admin", "analyst")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Unified live gradebook across Practice Sessions, Mock Exams, and Lesson Quizzes."""
    is_privileged = "admin" in current_user.roles or "analyst" in current_user.roles
    course_stmt = select(Course).order_by(Course.course_id)
    if not is_privileged:
        course_stmt = course_stmt.where(Course.instructor_id == current_user.user_id)
    allowed_list = (await db.execute(course_stmt)).scalars().all()
    allowed_courses = {c.course_id: c for c in allowed_list}

    if course_id is not None and course_id not in allowed_courses:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không phụ trách môn học này.",
        )

    target_course_ids = [course_id] if course_id else list(allowed_courses.keys())
    if not target_course_ids:
        return {
            "summary": {
                "total_records": 0,
                "practice_count": 0,
                "exam_count": 0,
                "avg_practice_score_10": None,
                "avg_exam_score_10": None,
                "violation_or_flagged_count": 0,
            },
            "items": [],
        }

    target_set = set(target_course_ids)
    unified_rows: list[tuple[datetime, dict]] = []

    # 1. Practice sessions + live partial_score calculation
    if category in ("all", "practice"):
        prac_rows = (
            await db.execute(
                select(PracticeSession, User, StudentProfile)
                .join(User, User.user_id == PracticeSession.student_id)
                .outerjoin(StudentProfile, StudentProfile.user_id == PracticeSession.student_id)
                .where(
                    PracticeSession.course_id.in_(target_course_ids)
                    | PracticeSession.course_id.is_(None)
                )
            )
        ).all()

        sess_ids = [ps.session_id for ps, _, _ in prac_rows]
        ans_by_sess: dict[str, list[tuple[PracticeAnswer, BankQuestion]]] = {}
        if sess_ids:
            ans_rows = (
                await db.execute(
                    select(PracticeAnswer, BankQuestion)
                    .join(BankQuestion, BankQuestion.question_id == PracticeAnswer.question_id)
                    .where(PracticeAnswer.session_id.in_(sess_ids))
                )
            ).all()
            for ans, q in ans_rows:
                ans_by_sess.setdefault(ans.session_id, []).append((ans, q))

        mode_labels = {
            "standard": "Luyện chuẩn",
            "speed": "Luyện tốc độ",
            "wrong_retry": "Ôn câu sai",
        }
        for ps, usr, sp in prac_rows:
            sess_ans = ans_by_sess.get(ps.session_id, [])
            if not sess_ans and ps.completed_at is None:
                continue

            eff_course_id = ps.course_id
            if eff_course_id is None and sess_ans:
                counts = Counter(q.course_id for _, q in sess_ans if q.course_id)
                if counts:
                    eff_course_id = counts.most_common(1)[0][0]
            if not eff_course_id or eff_course_id not in target_set:
                continue

            crs = allowed_courses[eff_course_id]
            total_q = ps.total_questions or len(ps.question_ids_json or [])
            sum_partial = sum(float(ans.partial_score or 0) for ans, _ in sess_ans)
            score_10 = round((sum_partial / max(total_q, 1)) * 10.0, 2) if total_q > 0 else 0.0
            is_done = ps.completed_at is not None or (total_q > 0 and len(sess_ans) >= total_q)
            ts = _ensure_utc(
                ps.completed_at
                or max((ans.answered_at for ans, _ in sess_ans), default=ps.started_at)
            )
            mode_label = mode_labels.get(ps.mode, "Luyện tập")
            unified_rows.append((
                ts,
                {
                    "record_id": ps.session_id,
                    "category": "practice",
                    "category_label": f"Luyện tập ({mode_label})",
                    "course_id": eff_course_id,
                    "course_name": crs.course_name,
                    "grade_level": _infer_grade(eff_course_id, ps.grade_level),
                    "title": f"{mode_label} - {crs.course_name} ({len(sess_ans)}/{total_q} câu)",
                    "student_code": sp.student_code if sp else "HS",
                    "full_name": usr.full_name,
                    "class_name": sp.class_name if sp else "-",
                    "score_10": score_10,
                    "max_score": 10.0,
                    "correct_count": ps.correct_count,
                    "answered_count": len(sess_ans),
                    "total_questions": total_q,
                    "status": "completed" if is_done else "in_progress",
                    "violation_count": 0,
                    "timestamp": ts.isoformat(),
                },
            ))

    # 2. Mock Exam sessions
    if category in ("all", "mock_exam"):
        mock_rows = (
            await db.execute(
                select(MockExamSession, MockExamTemplate, User, StudentProfile)
                .join(MockExamTemplate, MockExamTemplate.exam_id == MockExamSession.exam_id)
                .join(User, User.user_id == MockExamSession.student_id)
                .outerjoin(StudentProfile, StudentProfile.user_id == MockExamSession.student_id)
                .where(MockExamTemplate.course_id.in_(target_course_ids))
            )
        ).all()

        exam_type_labels = {
            "midterm": "Giữa kỳ",
            "semester": "Cuối kỳ",
            "thpt_qg_2025": "THPT QG 2025",
        }
        for ms, tpl, usr, sp in mock_rows:
            crs = allowed_courses[tpl.course_id]
            ts = _ensure_utc(ms.submitted_at or ms.started_at)
            total_q = (tpl.part1_count or 0) + (tpl.part2_count or 0) + (tpl.part3_count or 0)
            if total_q <= 0:
                total_q = len(ms.question_order_json or [])
            answered_cnt = len(ms.draft_answers_json or {})
            score_10 = round(float(ms.total_score), 2) if ms.total_score is not None else None
            et_label = exam_type_labels.get(tpl.exam_type, "Luyện thi")
            unified_rows.append((
                ts,
                {
                    "record_id": ms.session_id,
                    "category": "mock_exam",
                    "category_label": f"Luyện thi ({et_label})",
                    "course_id": tpl.course_id,
                    "course_name": crs.course_name,
                    "grade_level": _infer_grade(tpl.course_id, tpl.grade_level),
                    "title": tpl.title,
                    "student_code": sp.student_code if sp else "HS",
                    "full_name": usr.full_name,
                    "class_name": sp.class_name if sp else "-",
                    "score_10": score_10,
                    "max_score": 10.0,
                    "correct_count": None,
                    "answered_count": answered_cnt,
                    "total_questions": total_q,
                    "status": ms.status,
                    "violation_count": ms.violation_count,
                    "timestamp": ts.isoformat(),
                },
            ))

    # 3. Lesson Quiz attempts
    if category in ("all", "lesson_quiz"):
        quiz_rows = (
            await db.execute(
                select(QuizAttempt, Quiz, Lesson, CourseVersion, User, StudentProfile)
                .join(Quiz, Quiz.quiz_id == QuizAttempt.quiz_id)
                .join(Lesson, Lesson.lesson_id == Quiz.lesson_id)
                .join(Module, Module.module_id == Lesson.module_id)
                .join(CourseVersion, CourseVersion.course_version_id == Module.course_version_id)
                .join(Enrollment, Enrollment.enrollment_id == QuizAttempt.enrollment_id)
                .join(User, User.user_id == Enrollment.student_id)
                .outerjoin(StudentProfile, StudentProfile.user_id == Enrollment.student_id)
                .where(CourseVersion.course_id.in_(target_course_ids))
            )
        ).all()

        for att, quiz, lesson, cv, usr, sp in quiz_rows:
            crs = allowed_courses.get(cv.course_id)
            if crs is None:
                continue
            ts = _ensure_utc(att.submitted_at or att.started_at)
            max_s = float(att.max_score or 10)
            score_10 = (
                round((float(att.score) / max_s) * 10.0, 2)
                if att.score is not None and max_s > 0
                else None
            )
            status_val = (
                "passed"
                if att.is_passed
                else ("failed" if att.submitted_at is not None else "in_progress")
            )
            unified_rows.append((
                ts,
                {
                    "record_id": att.attempt_id,
                    "category": "lesson_quiz",
                    "category_label": "Kiểm tra bài học",
                    "course_id": cv.course_id,
                    "course_name": crs.course_name,
                    "grade_level": _infer_grade(cv.course_id),
                    "title": f"{quiz.title} (Lần {att.attempt_number})",
                    "student_code": sp.student_code if sp else "HS",
                    "full_name": usr.full_name,
                    "class_name": sp.class_name if sp else "-",
                    "score_10": score_10,
                    "max_score": 10.0,
                    "correct_count": None,
                    "answered_count": None,
                    "total_questions": None,
                    "status": status_val,
                    "violation_count": 0,
                    "timestamp": ts.isoformat(),
                },
            ))

    # Apply grade_level & search filters, then sort newest first
    q_search = search.strip().lower() if search else None
    filtered: list[dict] = []
    for _, item in sorted(unified_rows, key=lambda pair: pair[0], reverse=True):
        if grade_level and item["grade_level"] != grade_level:
            continue
        if q_search:
            haystack = (
                f"{item['full_name']} {item['student_code']} "
                f"{item['class_name']} {item['title']} {item['course_name']}"
            ).lower()
            if q_search not in haystack:
                continue
        filtered.append(item)

    prac_scores = [r["score_10"] for r in filtered if r["category"] == "practice" and r["score_10"] is not None]
    exam_scores = [
        r["score_10"]
        for r in filtered
        if r["category"] in ("mock_exam", "lesson_quiz") and r["score_10"] is not None
    ]
    flagged = sum(
        1
        for r in filtered
        if (r["violation_count"] or 0) > 0
        or r["status"] in ("auto_submitted_violation", "auto_submitted_timeout")
    )

    return {
        "summary": {
            "total_records": len(filtered),
            "practice_count": sum(1 for r in filtered if r["category"] == "practice"),
            "exam_count": sum(1 for r in filtered if r["category"] in ("mock_exam", "lesson_quiz")),
            "avg_practice_score_10": round(sum(prac_scores) / len(prac_scores), 2) if prac_scores else None,
            "avg_exam_score_10": round(sum(exam_scores) / len(exam_scores), 2) if exam_scores else None,
            "violation_or_flagged_count": flagged,
        },
        "items": filtered,
    }
