"""Pydantic v2 request and response schemas for LMS OLTP endpoints."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    remember_me: bool = False


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=2, max_length=255)
    role: Literal["student", "instructor", "analyst", "data_ops", "admin"] = "student"
    student_code: str | None = Field(default=None, max_length=50)
    cohort: str | None = Field(default=None, max_length=20)
    major: str | None = Field(default=None, max_length=100)
    class_name: str | None = Field(default=None, max_length=100)


class SelfRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=2, max_length=255)
    role: Literal["student", "instructor"] = "student"
    grade_level: Literal["10", "11", "12"] = "10"
    class_name: str | None = Field(default=None, max_length=100)
    major: str | None = Field(default="Tự nhiên", max_length=100)
    student_code: str | None = Field(default=None, max_length=50)
    faculty: str | None = Field(default="Khoa học Tự nhiên", max_length=100)
    academic_title: str | None = Field(default="Giáo viên", max_length=50)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    reset_token: str | None = None
    expires_in_minutes: int = 15


class ResetPasswordRequest(BaseModel):
    reset_token: str = Field(min_length=10)
    new_password: str = Field(min_length=8)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=6)
    new_password: str = Field(min_length=8)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: uuid.UUID
    roles: list[str]


class StudentProfileOut(BaseModel):
    student_code: str
    cohort: str
    major: str
    class_name: str


class InstructorProfileOut(BaseModel):
    faculty: str
    academic_title: str | None = None


class UserOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    roles: list[str]
    created_at: datetime | None = None
    student_profile: StudentProfileOut | None = None
    instructor_profile: InstructorProfileOut | None = None
    assigned_courses: list[str] = Field(default_factory=list)


# --- Courses & Content ---
class CourseCreate(BaseModel):
    course_id: str = Field(min_length=2, max_length=50)
    course_name: str = Field(min_length=2, max_length=255)
    instructor_id: uuid.UUID | None = None
    department: str = Field(min_length=2, max_length=100)
    is_published: bool = False


class CourseUpdate(BaseModel):
    course_name: str | None = Field(default=None, min_length=2, max_length=255)
    instructor_id: uuid.UUID | None = None
    department: str | None = Field(default=None, min_length=2, max_length=100)
    is_published: bool | None = None


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    course_id: str
    course_name: str
    instructor_id: uuid.UUID | None
    department: str
    is_published: bool
    created_at: datetime


class CourseVersionCreate(BaseModel):
    course_version_id: str = Field(min_length=2, max_length=50)
    course_id: str = Field(min_length=2, max_length=50)
    version_label: str = Field(min_length=1, max_length=50)
    effective_from: date
    is_active: bool = True


class CourseVersionUpdate(BaseModel):
    version_label: str | None = Field(default=None, max_length=50)
    effective_from: date | None = None
    is_active: bool | None = None


class CourseVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    course_version_id: str
    course_id: str
    version_label: str
    effective_from: date
    is_active: bool
    created_at: datetime


class ModuleCreate(BaseModel):
    module_id: str = Field(min_length=2, max_length=50)
    course_version_id: str = Field(min_length=2, max_length=50)
    title: str = Field(min_length=2, max_length=255)
    order_index: int = Field(ge=1)


class ModuleUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    order_index: int | None = Field(default=None, ge=1)


class ModuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    module_id: str
    course_version_id: str
    title: str
    order_index: int


class LessonCreate(BaseModel):
    lesson_id: str = Field(min_length=2, max_length=50)
    module_id: str = Field(min_length=2, max_length=50)
    title: str = Field(min_length=2, max_length=255)
    lesson_type: Literal["video", "quiz", "reading"]
    order_index: int = Field(ge=1)
    is_mandatory: bool = True


class LessonUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    lesson_type: Literal["video", "quiz", "reading"] | None = None
    order_index: int | None = Field(default=None, ge=1)
    is_mandatory: bool | None = None


class LessonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    lesson_id: str
    module_id: str
    title: str
    lesson_type: str
    order_index: int
    is_mandatory: bool


class VideoAssetCreate(BaseModel):
    video_id: str = Field(min_length=2, max_length=50)
    lesson_id: str = Field(min_length=2, max_length=50)
    duration_seconds: int = Field(gt=0)
    stream_url: str = Field(min_length=1)


class VideoAssetUpdate(BaseModel):
    duration_seconds: int | None = Field(default=None, gt=0)
    stream_url: str | None = Field(default=None, min_length=1)


class VideoAssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    video_id: str
    lesson_id: str
    duration_seconds: int
    stream_url: str


# --- Quizzes & Questions ---
class QuizCreate(BaseModel):
    quiz_id: str = Field(min_length=2, max_length=50)
    lesson_id: str = Field(min_length=2, max_length=50)
    title: str = Field(min_length=2, max_length=255)
    time_limit_minutes: int = Field(default=30, gt=0)
    pass_percentage: int = Field(default=70, ge=0, le=100)
    max_attempts: int = Field(default=3, gt=0)


class QuizUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    time_limit_minutes: int | None = Field(default=None, gt=0)
    pass_percentage: int | None = Field(default=None, ge=0, le=100)
    max_attempts: int | None = Field(default=None, gt=0)


class QuizOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    quiz_id: str
    lesson_id: str
    title: str
    time_limit_minutes: int
    pass_percentage: int
    max_attempts: int


class QuestionCreate(BaseModel):
    question_id: str = Field(min_length=2, max_length=50)
    quiz_id: str = Field(min_length=2, max_length=50)
    content: str = Field(min_length=1)
    question_type: str = "single_choice"
    order_index: int = Field(ge=1)


class QuestionUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1)
    question_type: str | None = None
    order_index: int | None = Field(default=None, ge=1)


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    question_id: str
    quiz_id: str
    content: str
    question_type: str
    order_index: int


class QuestionOptionCreate(BaseModel):
    option_id: str = Field(min_length=2, max_length=50)
    question_id: str = Field(min_length=2, max_length=50)
    content: str = Field(min_length=1)
    is_correct: bool = False
    order_index: int = Field(ge=1)


class QuestionOptionUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1)
    is_correct: bool | None = None
    order_index: int | None = Field(default=None, ge=1)


class QuestionOptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    option_id: str
    question_id: str
    content: str
    is_correct: bool | None = None
    order_index: int


# --- Enrollments ---
class EnrollmentCreate(BaseModel):
    enrollment_id: str = Field(min_length=2, max_length=50)
    student_id: uuid.UUID
    course_id: str = Field(min_length=2, max_length=50)
    course_version_id: str = Field(min_length=2, max_length=50)
    status: Literal["active", "completed", "dropped"] = "active"


class EnrollmentUpdate(BaseModel):
    status: Literal["active", "completed", "dropped"]


class EnrollmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    enrollment_id: str
    student_id: uuid.UUID
    course_id: str
    course_version_id: str
    enrolled_at: datetime
    status: str


# --- Learning Actions ---
class OpenLessonRequest(BaseModel):
    event_id: str | None = Field(default=None, max_length=64)
    enrollment_id: str = Field(min_length=2, max_length=50)
    device: Literal["desktop", "mobile", "tablet"] = "desktop"
    referrer: Literal["course_outline", "next_button", "direct_link"] = "course_outline"
    client_timestamp: datetime | None = None


class VideoProgressRequest(BaseModel):
    event_id: str | None = Field(default=None, max_length=64)
    enrollment_id: str = Field(min_length=2, max_length=50)
    session_id: str = Field(min_length=2, max_length=100)
    position_from_seconds: float = Field(ge=0.0)
    position_to_seconds: float = Field(ge=0.0)
    played_seconds: float = Field(ge=0.0)
    client_timestamp: datetime | None = None


class QuizAnswerItem(BaseModel):
    question_id: str
    selected_option_id: str
    event_id: str | None = Field(default=None, max_length=64)


class QuizSubmitRequest(BaseModel):
    event_id: str | None = Field(default=None, max_length=64)
    enrollment_id: str = Field(min_length=2, max_length=50)
    started_at: datetime
    answers: list[QuizAnswerItem] = Field(min_length=1)
    client_timestamp: datetime | None = None


class QuizSubmitResponse(BaseModel):
    attempt_id: str
    attempt_number: int
    score: Decimal
    max_score: Decimal
    is_passed: bool
    correct_count: int
    total_questions: int


class CompleteLessonRequest(BaseModel):
    event_id: str | None = Field(default=None, max_length=64)
    enrollment_id: str = Field(min_length=2, max_length=50)
    completion_trigger: Literal["scroll_bottom", "video_finished", "quiz_passed"] = "scroll_bottom"
    client_timestamp: datetime | None = None


class LearningActionResponse(BaseModel):
    enrollment_id: str
    lesson_id: str
    lesson_status: str
    event_id: str
    event_timestamp: datetime
