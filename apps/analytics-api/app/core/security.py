"""Server-side JWT authentication and strict RBAC enforcement for Analytics API."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.db.duckdb_client import duckdb_connection

_bearer = HTTPBearer(auto_error=False)
VALID_ANALYTICS_ROLES = {"analyst", "instructor", "data_ops", "admin", "student"}


@dataclass(slots=True)
class AnalyticsUser:
    user_id: str
    email: str
    roles: set[str]
    assigned_courses: set[str]


def _lookup_instructor_courses(user_id: str) -> set[str]:
    dim_courses = Path(settings.data_dir) / "reference" / "dim_courses.parquet"
    if not dim_courses.exists():
        return set()
    with duckdb_connection() as con:
        path_sql = dim_courses.resolve().as_posix().replace("'", "''")
        rows = con.execute(
            f"SELECT course_id FROM read_parquet('{path_sql}') WHERE instructor_id = ?;",
            [user_id],
        ).fetchall()
        return {r[0] for r in rows}


async def get_current_analytics_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> AnalyticsUser:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Thiếu Bearer token xác thực",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token không hợp lệ hoặc đã hết hạn",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    roles = set(claims.get("roles") or [])
    user_id = str(claims.get("sub") or "")
    email = str(claims.get("email") or "")

    # Students are strictly denied across the entire Analytics API
    if not roles or (roles == {"student"}) or ("student" in roles and not roles.intersection({"analyst", "instructor", "data_ops", "admin"})):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Học sinh không có quyền truy cập Analytics API",
        )

    assigned = set(claims.get("assigned_courses") or [])
    if "instructor" in roles and not assigned and user_id:
        assigned = _lookup_instructor_courses(user_id)

    return AnalyticsUser(
        user_id=user_id,
        email=email,
        roles=roles,
        assigned_courses=assigned,
    )


def require_reporting_access(
    user: AnalyticsUser = Depends(get_current_analytics_user),
) -> AnalyticsUser:
    """Block data_ops & student from reading student/course analytical reports (403 Forbidden)."""
    if not user.roles.intersection({"analyst", "instructor", "admin"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vai trò hiện tại không có quyền truy cập báo cáo học tập",
        )
    return user


def require_ops_access(
    user: AnalyticsUser = Depends(get_current_analytics_user),
) -> AnalyticsUser:
    """Allow only data_ops, analyst, or admin on Pipeline Operations & Quarantine endpoints."""
    if not user.roles.intersection({"data_ops", "analyst", "admin"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Data Ops, Analyst hoặc Admin mới được truy cập dữ liệu vận hành pipeline",
        )
    return user


def assert_course_access(user: AnalyticsUser, course_id: str | None) -> list[str] | None:
    """Return allowed course_ids filter for instructor, or raise 403 Forbidden if unauthorized."""
    if user.roles.intersection({"analyst", "admin"}):
        return [course_id] if course_id else None

    # Instructor scope
    if course_id is not None:
        if course_id not in user.assigned_courses:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Giảng viên không được phân công quyền xem môn học '{course_id}'",
            )
        return [course_id]

    return sorted(user.assigned_courses)
