"""CRUD REST endpoints for enrollments."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user, require_roles
from app.db.session import get_db
from app.models.lms import CourseVersion, Enrollment, User
from app.schemas.lms import EnrollmentCreate, EnrollmentOut, EnrollmentUpdate

router = APIRouter(prefix="/enrollments", tags=["Enrollments"])
STAFF_ROLES = require_roles("admin", "instructor")


@router.get("", response_model=list[EnrollmentOut])
async def list_enrollments(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[EnrollmentOut]:
    stmt = select(Enrollment).order_by(Enrollment.enrolled_at.desc()).limit(limit).offset(offset)
    if not current_user.roles.intersection({"admin", "instructor", "analyst"}):
        stmt = stmt.where(Enrollment.student_id == current_user.user_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [EnrollmentOut.model_validate(r) for r in rows]


@router.post("", response_model=EnrollmentOut, status_code=status.HTTP_201_CREATED)
async def create_enrollment(
    payload: EnrollmentCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> EnrollmentOut:
    if await db.get(User, payload.student_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="student_id không tồn tại")
    cv = await db.get(CourseVersion, payload.course_version_id)
    if cv is None or cv.course_id != payload.course_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="course_version_id không khớp với course_id")
    if await db.get(Enrollment, payload.enrollment_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="enrollment_id đã tồn tại")

    obj = Enrollment(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return EnrollmentOut.model_validate(obj)


@router.get("/{enrollment_id}", response_model=EnrollmentOut)
async def get_enrollment(
    enrollment_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EnrollmentOut:
    obj = await db.get(Enrollment, enrollment_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đăng ký môn học")
    if not current_user.roles.intersection({"admin", "instructor", "analyst"}) and obj.student_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền xem đăng ký này")
    return EnrollmentOut.model_validate(obj)


@router.patch("/{enrollment_id}", response_model=EnrollmentOut)
async def update_enrollment(
    enrollment_id: str,
    payload: EnrollmentUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> EnrollmentOut:
    obj = await db.get(Enrollment, enrollment_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đăng ký môn học")
    obj.status = payload.status
    await db.commit()
    await db.refresh(obj)
    return EnrollmentOut.model_validate(obj)


@router.delete("/{enrollment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_enrollment(
    enrollment_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(Enrollment, enrollment_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đăng ký môn học")
    await db.delete(obj)
    await db.commit()
