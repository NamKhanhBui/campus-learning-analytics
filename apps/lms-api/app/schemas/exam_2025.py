"""Pydantic v2 schemas for Question Bank (Grades 10-12), Practice Arena, Interactive Video, and Mock Exams."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

GradeLevel = Literal["10", "11", "12"]
DifficultyLevel = Literal["recognition", "comprehension", "application", "high_application"]
QuestionFormat = Literal["multiple_choice", "true_false_4", "short_answer"]
TrackTag = Literal["common", "cs_track", "applied_track"]
ExamType = Literal["midterm", "semester", "thpt_qg_2025"]


# --- Question Bank ---
class BankQuestionCreate(BaseModel):
    course_id: str = Field(min_length=2, max_length=50)
    grade_level: GradeLevel | None = None
    module_id: str | None = Field(default=None, max_length=50)
    lesson_id: str | None = Field(default=None, max_length=50)
    topic: str = Field(min_length=2, max_length=120)
    difficulty: DifficultyLevel
    question_format: QuestionFormat
    track_tag: TrackTag = "common"
    stem: str = Field(min_length=3)
    metadata_json: dict[str, Any]
    answer_key_json: dict[str, Any]
    explanation: str = Field(min_length=2)


class BankQuestionBulkItem(BaseModel):
    topic: str = Field(default="Chuyên đề trọng tâm", min_length=2, max_length=120)
    difficulty: DifficultyLevel = "recognition"
    question_format: QuestionFormat
    track_tag: TrackTag = "common"
    stem: str = Field(min_length=3)
    metadata_json: dict[str, Any]
    answer_key_json: dict[str, Any]
    explanation: str = Field(default="Theo hướng dẫn đáp án chuẩn GDPT 2018.", min_length=2)


class BankQuestionBulkCreate(BaseModel):
    course_id: str = Field(min_length=2, max_length=50)
    grade_level: GradeLevel | None = None
    module_id: str | None = Field(default=None, max_length=50)
    lesson_id: str | None = Field(default=None, max_length=50)
    questions: list[BankQuestionBulkItem] = Field(min_length=1, max_length=100)


class BankQuestionUpdate(BaseModel):
    grade_level: GradeLevel | None = None
    module_id: str | None = Field(default=None, max_length=50)
    lesson_id: str | None = Field(default=None, max_length=50)
    topic: str | None = Field(default=None, min_length=2, max_length=120)
    difficulty: DifficultyLevel | None = None
    track_tag: TrackTag | None = None
    stem: str | None = Field(default=None, min_length=3)
    metadata_json: dict[str, Any] | None = None
    answer_key_json: dict[str, Any] | None = None
    explanation: str | None = Field(default=None, min_length=2)
    is_active: bool | None = None


class BankQuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question_id: str
    course_id: str
    grade_level: str
    module_id: str | None
    lesson_id: str | None
    topic: str
    difficulty: str
    question_format: str
    track_tag: str
    stem: str
    metadata_json: dict[str, Any]
    answer_key_json: dict[str, Any]
    explanation: str
    created_by: uuid.UUID | None
    is_active: bool
    created_at: datetime


class BankQuestionStudentView(BaseModel):
    """Sanitized question payload for students (strictly hides answer_key and explanation)."""

    question_id: str
    course_id: str
    grade_level: str
    topic: str
    difficulty: str
    question_format: str
    track_tag: str = "common"
    stem: str
    metadata: dict[str, Any]
    part_number: int | None = None


class BankQuestionListResponse(BaseModel):
    total: int
    items: list[BankQuestionOut]


# --- Practice Arena ---
class PracticeSessionCreate(BaseModel):
    grade_level: GradeLevel | None = None
    course_id: str | None = Field(default=None, max_length=50)
    module_id: str | None = Field(default=None, max_length=50)
    lesson_id: str | None = Field(default=None, max_length=50)
    topic: str | None = Field(default=None, max_length=120)
    difficulty: DifficultyLevel | None = None
    question_format: QuestionFormat | None = None
    mode: Literal["standard", "wrong_retry"] = "standard"
    limit: int = Field(default=10, ge=1, le=30)


class PracticeCheckRequest(BaseModel):
    question_id: str = Field(min_length=2, max_length=64)
    answer: Any


# --- Interactive Video Checkpoints ---
class VideoCheckpointCreate(BaseModel):
    question_id: str = Field(min_length=2, max_length=64)
    trigger_seconds: int = Field(gt=0)
    is_required: bool = True
    retry_allowed: bool = True
    order_index: int = Field(default=1, ge=1)


class VideoCheckpointUpdate(BaseModel):
    trigger_seconds: int | None = Field(default=None, gt=0)
    is_required: bool | None = None
    retry_allowed: bool | None = None
    order_index: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class VideoCheckpointAttemptRequest(BaseModel):
    answer: Any


# --- Mock Exams & Proctoring ---
class MockExamCreateRequest(BaseModel):
    course_id: str = Field(min_length=2, max_length=50)
    grade_level: GradeLevel
    exam_type: ExamType
    semester_term: str | None = Field(default=None, max_length=16)
    title: str = Field(min_length=3, max_length=255)
    duration_minutes: int = Field(ge=15, le=180)
    max_violations: int = Field(default=3, ge=1, le=10)
    question_ids: list[str] | None = None


class MockExamStartRequest(BaseModel):
    enrollment_id: str | None = Field(default=None, max_length=50)


class MockExamDraftRequest(BaseModel):
    selected_track: Literal["cs_track", "applied_track"] | None = None
    answers: dict[str, Any] = Field(default_factory=dict)


class MockExamSubmitRequest(BaseModel):
    selected_track: Literal["cs_track", "applied_track"] | None = None
    answers: dict[str, Any] | None = None


class ExamViolationReport(BaseModel):
    violation_type: Literal[
        "tab_switch",
        "window_blur",
        "fullscreen_exit",
        "copy_attempt",
        "paste_attempt",
        "context_menu",
        "devtools_shortcut",
    ]
    detail_json: dict[str, Any] = Field(default_factory=dict)
