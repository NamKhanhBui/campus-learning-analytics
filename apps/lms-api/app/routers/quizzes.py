"""CRUD REST endpoints for quizzes, questions, and question_options."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user, require_roles
from app.db.session import get_db
from app.models.lms import Lesson, Question, QuestionOption, Quiz
from app.schemas.lms import (
    QuestionCreate,
    QuestionOptionCreate,
    QuestionOptionOut,
    QuestionOptionUpdate,
    QuestionOut,
    QuestionUpdate,
    QuizCreate,
    QuizOut,
    QuizUpdate,
)

router = APIRouter(tags=["Quizzes & Question Bank"])
STAFF_ROLES = require_roles("admin", "instructor")


# --- Quizzes ---
@router.get("/quizzes", response_model=list[QuizOut])
async def list_quizzes(
    lesson_id: str | None = None,
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[QuizOut]:
    stmt = select(Quiz).order_by(Quiz.quiz_id)
    if lesson_id:
        stmt = stmt.where(Quiz.lesson_id == lesson_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [QuizOut.model_validate(r) for r in rows]


@router.post("/quizzes", response_model=QuizOut, status_code=status.HTTP_201_CREATED)
async def create_quiz(
    payload: QuizCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> QuizOut:
    lesson = await db.get(Lesson, payload.lesson_id)
    if lesson is None or lesson.lesson_type != "quiz":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bài học không tồn tại hoặc không phải loại quiz")
    if await db.get(Quiz, payload.quiz_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="quiz_id đã tồn tại")
    obj = Quiz(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return QuizOut.model_validate(obj)


@router.patch("/quizzes/{quiz_id}", response_model=QuizOut)
async def update_quiz(
    quiz_id: str,
    payload: QuizUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> QuizOut:
    obj = await db.get(Quiz, quiz_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề kiểm tra")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return QuizOut.model_validate(obj)


@router.delete("/quizzes/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quiz(
    quiz_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(Quiz, quiz_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đề kiểm tra")
    await db.delete(obj)
    await db.commit()


# --- Questions ---
@router.get("/questions", response_model=list[QuestionOut])
async def list_questions(
    quiz_id: str | None = None,
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[QuestionOut]:
    stmt = select(Question).order_by(Question.order_index)
    if quiz_id:
        stmt = stmt.where(Question.quiz_id == quiz_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [QuestionOut.model_validate(r) for r in rows]


@router.post("/questions", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
async def create_question(
    payload: QuestionCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> QuestionOut:
    if await db.get(Quiz, payload.quiz_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="quiz_id không tồn tại")
    if await db.get(Question, payload.question_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="question_id đã tồn tại")
    obj = Question(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return QuestionOut.model_validate(obj)


@router.patch("/questions/{question_id}", response_model=QuestionOut)
async def update_question(
    question_id: str,
    payload: QuestionUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> QuestionOut:
    obj = await db.get(Question, question_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy câu hỏi")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return QuestionOut.model_validate(obj)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_question(
    question_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(Question, question_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy câu hỏi")
    await db.delete(obj)
    await db.commit()


# --- Question Options ---
@router.get("/question-options", response_model=list[QuestionOptionOut])
async def list_question_options(
    question_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[QuestionOptionOut]:
    rows = (
        await db.execute(
            select(QuestionOption)
            .where(QuestionOption.question_id == question_id)
            .order_by(QuestionOption.order_index)
        )
    ).scalars().all()
    is_staff = bool(current_user.roles.intersection({"admin", "instructor"}))
    return [
        QuestionOptionOut(
            option_id=r.option_id,
            question_id=r.question_id,
            content=r.content,
            is_correct=r.is_correct if is_staff else None,
            order_index=r.order_index,
        )
        for r in rows
    ]


@router.post("/question-options", response_model=QuestionOptionOut, status_code=status.HTTP_201_CREATED)
async def create_question_option(
    payload: QuestionOptionCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> QuestionOptionOut:
    if await db.get(Question, payload.question_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="question_id không tồn tại")
    if await db.get(QuestionOption, payload.option_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="option_id đã tồn tại")
    obj = QuestionOption(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return QuestionOptionOut.model_validate(obj)


@router.patch("/question-options/{option_id}", response_model=QuestionOptionOut)
async def update_question_option(
    option_id: str,
    payload: QuestionOptionUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> QuestionOptionOut:
    obj = await db.get(QuestionOption, option_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lựa chọn đáp án")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return QuestionOptionOut.model_validate(obj)


@router.delete("/question-options/{option_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_question_option(
    option_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(QuestionOption, option_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy lựa chọn đáp án")
    await db.delete(obj)
    await db.commit()
