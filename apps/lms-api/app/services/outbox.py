"""Outbox Pattern service for atomic telemetry_events emission."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.lms import Enrollment, StudentProfile, TelemetryEvent


def normalize_event_timestamp(
    client_timestamp: datetime | None,
    server_now: datetime,
) -> datetime:
    """Enforce LEAST(client_timestamp, NOW()) in UTC to avoid clock-skew DB rollbacks."""
    if server_now.tzinfo is None:
        server_now = server_now.replace(tzinfo=timezone.utc)
    else:
        server_now = server_now.astimezone(timezone.utc)

    if client_timestamp is None:
        return server_now

    client_utc = (
        client_timestamp.replace(tzinfo=timezone.utc)
        if client_timestamp.tzinfo is None
        else client_timestamp.astimezone(timezone.utc)
    )
    return min(client_utc, server_now)


async def resolve_student_identifier(db: AsyncSession, student_uuid: uuid.UUID) -> str:
    """Map OLTP users.user_id -> student_profiles.student_code (fallback str(user_id))."""
    code = await db.scalar(
        select(StudentProfile.student_code).where(StudentProfile.user_id == student_uuid)
    )
    return code if code else str(student_uuid)


async def add_outbox_event(
    db: AsyncSession,
    *,
    enrollment: Enrollment,
    student_code: str,
    lesson_id: str | None,
    event_type: str,
    payload: dict[str, Any],
    client_timestamp: datetime | None = None,
    server_now: datetime | None = None,
    event_id: str | None = None,
) -> TelemetryEvent:
    """Add a TelemetryEvent into the active ACID transaction without committing."""
    now = server_now or datetime.now(timezone.utc)
    event_ts = normalize_event_timestamp(client_timestamp, now)
    event = TelemetryEvent(
        event_id=event_id or f"evt-{uuid.uuid4()}",
        event_type=event_type,
        enrollment_id=enrollment.enrollment_id,
        student_id=student_code,
        course_id=enrollment.course_id,
        course_version_id=enrollment.course_version_id,
        lesson_id=lesson_id,
        schema_version="1.0.0",
        payload=payload,
        event_timestamp=event_ts,
        created_at=now,
        is_exported=False,
    )
    db.add(event)
    return event
