"""SQLAlchemy 2.0 ORM models for all 5 OLTP subsystems (3NF)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base

JSONB_VARIANT = JSON().with_variant(JSONB(), "postgresql")


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Role(Base):
    __tablename__ = "roles"

    role_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[str] = mapped_column(String(50), ForeignKey("roles.role_id", ondelete="CASCADE"), primary_key=True)


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    student_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    cohort: Mapped[str] = mapped_column(String(20), nullable=False)
    major: Mapped[str] = mapped_column(String(100), nullable=False)
    class_name: Mapped[str] = mapped_column(String(100), nullable=False)


class InstructorProfile(Base):
    __tablename__ = "instructor_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True)
    faculty: Mapped[str] = mapped_column(String(100), nullable=False)
    academic_title: Mapped[str | None] = mapped_column(String(50), nullable=True)


class Course(Base):
    __tablename__ = "courses"

    course_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    course_name: Mapped[str] = mapped_column(String(255), nullable=False)
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id"), nullable=True)
    department: Mapped[str] = mapped_column(String(100), nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class CourseVersion(Base):
    __tablename__ = "course_versions"

    course_version_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(50), ForeignKey("courses.course_id", ondelete="CASCADE"), nullable=False)
    version_label: Mapped[str] = mapped_column(String(50), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Module(Base):
    __tablename__ = "modules"
    __table_args__ = (UniqueConstraint("course_version_id", "order_index"),)

    module_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    course_version_id: Mapped[str] = mapped_column(String(50), ForeignKey("course_versions.course_version_id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        UniqueConstraint("module_id", "order_index"),
        CheckConstraint("lesson_type IN ('video', 'quiz', 'reading')", name="ck_lesson_type"),
    )

    lesson_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    module_id: Mapped[str] = mapped_column(String(50), ForeignKey("modules.module_id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    lesson_type: Mapped[str] = mapped_column(String(20), nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class VideoAsset(Base):
    __tablename__ = "video_assets"
    __table_args__ = (CheckConstraint("duration_seconds > 0", name="ck_video_duration"),)

    video_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    lesson_id: Mapped[str] = mapped_column(String(50), ForeignKey("lessons.lesson_id", ondelete="CASCADE"), unique=True, nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    stream_url: Mapped[str] = mapped_column(Text, nullable=False)


class Quiz(Base):
    __tablename__ = "quizzes"
    __table_args__ = (CheckConstraint("pass_percentage BETWEEN 0 AND 100", name="ck_quiz_pass_pct"),)

    quiz_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    lesson_id: Mapped[str] = mapped_column(String(50), ForeignKey("lessons.lesson_id", ondelete="CASCADE"), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    time_limit_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    pass_percentage: Mapped[int] = mapped_column(Integer, nullable=False, default=70)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (UniqueConstraint("quiz_id", "order_index"),)

    question_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    quiz_id: Mapped[str] = mapped_column(String(50), ForeignKey("quizzes.quiz_id", ondelete="CASCADE"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[str] = mapped_column(String(20), nullable=False, default="single_choice")
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)


class QuestionOption(Base):
    __tablename__ = "question_options"
    __table_args__ = (UniqueConstraint("question_id", "order_index"),)

    option_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    question_id: Mapped[str] = mapped_column(String(50), ForeignKey("questions.question_id", ondelete="CASCADE"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("student_id", "course_version_id"),
        CheckConstraint("status IN ('active', 'completed', 'dropped')", name="ck_enrollment_status"),
    )

    enrollment_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    course_id: Mapped[str] = mapped_column(String(50), ForeignKey("courses.course_id"), nullable=False)
    course_version_id: Mapped[str] = mapped_column(String(50), ForeignKey("course_versions.course_version_id"), nullable=False)
    enrolled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")


class LessonProgress(Base):
    __tablename__ = "lesson_progress"
    __table_args__ = (
        UniqueConstraint("enrollment_id", "lesson_id"),
        CheckConstraint("status IN ('not_started', 'in_progress', 'completed')", name="ck_lesson_progress_status"),
    )

    progress_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    enrollment_id: Mapped[str] = mapped_column(String(50), ForeignKey("enrollments.enrollment_id", ondelete="CASCADE"), nullable=False)
    lesson_id: Mapped[str] = mapped_column(String(50), ForeignKey("lessons.lesson_id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="not_started")
    watch_time_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    __table_args__ = (
        UniqueConstraint("enrollment_id", "quiz_id", "attempt_number"),
        CheckConstraint("max_score > 0", name="ck_quiz_attempt_max_score"),
    )

    attempt_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    enrollment_id: Mapped[str] = mapped_column(String(50), ForeignKey("enrollments.enrollment_id", ondelete="CASCADE"), nullable=False)
    quiz_id: Mapped[str] = mapped_column(String(50), ForeignKey("quizzes.quiz_id"), nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    max_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("10.00"))
    is_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    attempt_id: Mapped[str] = mapped_column(String(50), ForeignKey("quiz_attempts.attempt_id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(50), ForeignKey("questions.question_id"), nullable=False)
    selected_option_id: Mapped[str] = mapped_column(String(50), ForeignKey("question_options.option_id"), nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)


class TelemetryEvent(Base):
    __tablename__ = "telemetry_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    enrollment_id: Mapped[str] = mapped_column(String(50), ForeignKey("enrollments.enrollment_id"), nullable=False)
    student_id: Mapped[str] = mapped_column(String(50), nullable=False)
    course_id: Mapped[str] = mapped_column(String(50), nullable=False)
    course_version_id: Mapped[str] = mapped_column(String(50), nullable=False)
    lesson_id: Mapped[str | None] = mapped_column(String(50), ForeignKey("lessons.lesson_id"), nullable=True)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False, default="1.0.0")
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    is_exported: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
