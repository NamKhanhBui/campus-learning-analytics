"""SQLAlchemy 2.0 ORM models for Practice, Interactive Video, Mock Exams (Grades 10-12), and Proctoring."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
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


class BankQuestion(Base):
    __tablename__ = "bank_questions"
    __table_args__ = (
        CheckConstraint("grade_level IN ('10', '11', '12')", name="ck_bank_q_grade"),
        CheckConstraint(
            "difficulty IN ('recognition', 'comprehension', 'application', 'high_application')",
            name="ck_bank_q_diff",
        ),
        CheckConstraint(
            "question_format IN ('multiple_choice', 'true_false_4', 'short_answer')",
            name="ck_bank_q_fmt",
        ),
        CheckConstraint("track_tag IN ('common', 'cs_track', 'applied_track')", name="ck_bank_q_track"),
    )

    question_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(50), ForeignKey("courses.course_id", ondelete="CASCADE"), nullable=False)
    grade_level: Mapped[str] = mapped_column(String(8), nullable=False, default="12")
    module_id: Mapped[str | None] = mapped_column(String(50), ForeignKey("modules.module_id", ondelete="SET NULL"), nullable=True)
    lesson_id: Mapped[str | None] = mapped_column(String(50), ForeignKey("lessons.lesson_id", ondelete="SET NULL"), nullable=True)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(24), nullable=False)
    question_format: Mapped[str] = mapped_column(String(24), nullable=False)
    track_tag: Mapped[str] = mapped_column(String(24), nullable=False, default="common")
    stem: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False)
    answer_key_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PracticeSession(Base):
    __tablename__ = "practice_sessions"
    __table_args__ = (
        CheckConstraint("grade_level IS NULL OR grade_level IN ('10', '11', '12')", name="ck_practice_grade"),
        CheckConstraint("mode IN ('standard', 'wrong_retry')", name="ck_practice_mode"),
    )

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    course_id: Mapped[str | None] = mapped_column(String(50), ForeignKey("courses.course_id", ondelete="SET NULL"), nullable=True)
    grade_level: Mapped[str | None] = mapped_column(String(8), nullable=True)
    mode: Mapped[str] = mapped_column(String(24), nullable=False, default="standard")
    filter_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    question_ids_json: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False, default=list)
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PracticeAnswer(Base):
    __tablename__ = "practice_answers"
    __table_args__ = (UniqueConstraint("session_id", "question_id"),)

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("practice_sessions.session_id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(64), ForeignKey("bank_questions.question_id", ondelete="CASCADE"), nullable=False)
    submitted_answer_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    partial_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class VideoCheckpoint(Base):
    __tablename__ = "video_checkpoints"
    __table_args__ = (
        UniqueConstraint("video_id", "trigger_seconds"),
        CheckConstraint("trigger_seconds > 0", name="ck_vcp_trigger_pos"),
    )

    checkpoint_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    video_id: Mapped[str] = mapped_column(String(50), ForeignKey("video_assets.video_id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(64), ForeignKey("bank_questions.question_id", ondelete="CASCADE"), nullable=False)
    trigger_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    retry_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class VideoCheckpointAttempt(Base):
    __tablename__ = "video_checkpoint_attempts"
    __table_args__ = (UniqueConstraint("checkpoint_id", "student_id"),)

    attempt_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    checkpoint_id: Mapped[str] = mapped_column(String(64), ForeignKey("video_checkpoints.checkpoint_id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    last_answer_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False)
    score_awarded: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    attempts_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class MockExamTemplate(Base):
    __tablename__ = "mock_exam_templates"
    __table_args__ = (
        CheckConstraint("grade_level IN ('10', '11', '12')", name="ck_mock_tpl_grade"),
        CheckConstraint("exam_type IN ('midterm', 'semester', 'thpt_qg_2025')", name="ck_mock_tpl_type"),
        CheckConstraint("exam_type <> 'thpt_qg_2025' OR grade_level = '12'", name="ck_mock_tpl_qg12"),
        CheckConstraint("max_violations BETWEEN 1 AND 10", name="ck_mock_tpl_max_viol"),
    )

    exam_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    course_id: Mapped[str] = mapped_column(String(50), ForeignKey("courses.course_id", ondelete="CASCADE"), nullable=False)
    grade_level: Mapped[str] = mapped_column(String(8), nullable=False)
    exam_type: Mapped[str] = mapped_column(String(24), nullable=False)
    semester_term: Mapped[str | None] = mapped_column(String(16), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    subject_code: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    part1_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    part2_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    part3_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    scoring_rules_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False)
    max_violations: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    lesson_id: Mapped[str | None] = mapped_column(String(50), ForeignKey("lessons.lesson_id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class MockExamQuestion(Base):
    __tablename__ = "mock_exam_questions"
    __table_args__ = (
        UniqueConstraint("exam_id", "order_index"),
        UniqueConstraint("exam_id", "question_id"),
        CheckConstraint("part_number IN (1, 2, 3)", name="ck_mock_q_part"),
        CheckConstraint("track_tag IN ('common', 'cs_track', 'applied_track')", name="ck_mock_q_track"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    exam_id: Mapped[str] = mapped_column(String(64), ForeignKey("mock_exam_templates.exam_id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(64), ForeignKey("bank_questions.question_id", ondelete="CASCADE"), nullable=False)
    part_number: Mapped[int] = mapped_column(Integer, nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    points_weight: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.25"))
    track_tag: Mapped[str] = mapped_column(String(24), nullable=False, default="common")


class MockExamSession(Base):
    __tablename__ = "mock_exam_sessions"
    __table_args__ = (
        CheckConstraint(
            "selected_track IS NULL OR selected_track IN ('cs_track', 'applied_track')",
            name="ck_mock_sess_track",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'submitted', 'auto_submitted_timeout', 'auto_submitted_violation')",
            name="ck_mock_sess_status",
        ),
    )

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    exam_id: Mapped[str] = mapped_column(String(64), ForeignKey("mock_exam_templates.exam_id", ondelete="CASCADE"), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    enrollment_id: Mapped[str | None] = mapped_column(String(50), ForeignKey("enrollments.enrollment_id", ondelete="SET NULL"), nullable=True)
    selected_track: Mapped[str | None] = mapped_column(String(24), nullable=True)
    question_order_json: Mapped[list[str]] = mapped_column(JSONB_VARIANT, nullable=False)
    option_shuffle_json: Mapped[dict[str, list[str]]] = mapped_column(JSONB_VARIANT, nullable=False)
    draft_answers_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="in_progress")
    violation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    score_breakdown_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB_VARIANT, nullable=True)


class ExamViolation(Base):
    __tablename__ = "exam_violations"

    violation_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("mock_exam_sessions.session_id", ondelete="CASCADE"), nullable=False)
    violation_type: Mapped[str] = mapped_column(String(48), nullable=False)
    detail_json: Mapped[dict[str, Any]] = mapped_column(JSONB_VARIANT, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
