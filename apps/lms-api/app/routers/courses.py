"""CRUD REST endpoints for courses, course_versions, modules, lessons, and video_assets."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import CurrentUser, get_current_user, require_roles
from app.db.session import get_db
from app.models.lms import Course, CourseVersion, Lesson, Module, VideoAsset
from app.schemas.lms import (
    CourseCreate,
    CourseOut,
    CourseUpdate,
    CourseVersionCreate,
    CourseVersionOut,
    CourseVersionUpdate,
    LessonCreate,
    LessonOut,
    LessonUpdate,
    ModuleCreate,
    ModuleOut,
    ModuleUpdate,
    VideoAssetCreate,
    VideoAssetOut,
    VideoAssetUpdate,
)

router = APIRouter(tags=["Courses & Content"])
STAFF_ROLES = require_roles("admin", "instructor")


# --- Courses ---
@router.get("/courses", response_model=list[CourseOut])
async def list_courses(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CourseOut]:
    rows = (await db.execute(select(Course).order_by(Course.course_id).limit(limit).offset(offset))).scalars().all()
    return [CourseOut.model_validate(r) for r in rows]


@router.post("/courses", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
async def create_course(
    payload: CourseCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> CourseOut:
    if await db.get(Course, payload.course_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="course_id đã tồn tại")
    obj = Course(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return CourseOut.model_validate(obj)


@router.get("/courses/{course_id}", response_model=CourseOut)
async def get_course(
    course_id: str,
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CourseOut:
    obj = await db.get(Course, course_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy môn học")
    return CourseOut.model_validate(obj)


@router.patch("/courses/{course_id}", response_model=CourseOut)
async def update_course(
    course_id: str,
    payload: CourseUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> CourseOut:
    obj = await db.get(Course, course_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy môn học")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return CourseOut.model_validate(obj)


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course(
    course_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(Course, course_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy môn học")
    await db.delete(obj)
    await db.commit()


# --- Course Versions ---
@router.get("/course-versions", response_model=list[CourseVersionOut])
async def list_course_versions(
    course_id: str | None = None,
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[CourseVersionOut]:
    stmt = select(CourseVersion).order_by(CourseVersion.course_version_id)
    if course_id:
        stmt = stmt.where(CourseVersion.course_id == course_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [CourseVersionOut.model_validate(r) for r in rows]


@router.post("/course-versions", response_model=CourseVersionOut, status_code=status.HTTP_201_CREATED)
async def create_course_version(
    payload: CourseVersionCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> CourseVersionOut:
    if await db.get(Course, payload.course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="course_id không tồn tại")
    if await db.get(CourseVersion, payload.course_version_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="course_version_id đã tồn tại")
    obj = CourseVersion(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return CourseVersionOut.model_validate(obj)


@router.patch("/course-versions/{course_version_id}", response_model=CourseVersionOut)
async def update_course_version(
    course_version_id: str,
    payload: CourseVersionUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> CourseVersionOut:
    obj = await db.get(CourseVersion, course_version_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên bản môn học")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return CourseVersionOut.model_validate(obj)


@router.delete("/course-versions/{course_version_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course_version(
    course_version_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(CourseVersion, course_version_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên bản môn học")
    await db.delete(obj)
    await db.commit()


# --- Modules ---
@router.get("/modules", response_model=list[ModuleOut])
async def list_modules(
    course_version_id: str | None = None,
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ModuleOut]:
    stmt = select(Module).order_by(Module.order_index)
    if course_version_id:
        stmt = stmt.where(Module.course_version_id == course_version_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [ModuleOut.model_validate(r) for r in rows]


@router.post("/modules", response_model=ModuleOut, status_code=status.HTTP_201_CREATED)
async def create_module(
    payload: ModuleCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> ModuleOut:
    if await db.get(CourseVersion, payload.course_version_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="course_version_id không tồn tại")
    if await db.get(Module, payload.module_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="module_id đã tồn tại")
    obj = Module(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return ModuleOut.model_validate(obj)


@router.patch("/modules/{module_id}", response_model=ModuleOut)
async def update_module(
    module_id: str,
    payload: ModuleUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> ModuleOut:
    obj = await db.get(Module, module_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy chương")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return ModuleOut.model_validate(obj)


@router.delete("/modules/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_module(
    module_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(Module, module_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy chương")
    await db.delete(obj)
    await db.commit()


# --- Lessons ---
@router.get("/lessons", response_model=list[LessonOut])
async def list_lessons(
    module_id: str | None = None,
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[LessonOut]:
    stmt = select(Lesson).order_by(Lesson.order_index)
    if module_id:
        stmt = stmt.where(Lesson.module_id == module_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [LessonOut.model_validate(r) for r in rows]


@router.post("/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
async def create_lesson(
    payload: LessonCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> LessonOut:
    if await db.get(Module, payload.module_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="module_id không tồn tại")
    if await db.get(Lesson, payload.lesson_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="lesson_id đã tồn tại")
    obj = Lesson(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return LessonOut.model_validate(obj)


@router.patch("/lessons/{lesson_id}", response_model=LessonOut)
async def update_lesson(
    lesson_id: str,
    payload: LessonUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> LessonOut:
    obj = await db.get(Lesson, lesson_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bài học")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return LessonOut.model_validate(obj)


@router.delete("/lessons/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lesson(
    lesson_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(Lesson, lesson_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bài học")
    await db.delete(obj)
    await db.commit()


# --- Video Assets ---
@router.get("/video-assets", response_model=list[VideoAssetOut])
async def list_video_assets(
    lesson_id: str | None = None,
    _: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[VideoAssetOut]:
    stmt = select(VideoAsset).order_by(VideoAsset.video_id)
    if lesson_id:
        stmt = stmt.where(VideoAsset.lesson_id == lesson_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [VideoAssetOut.model_validate(r) for r in rows]


@router.post("/video-assets", response_model=VideoAssetOut, status_code=status.HTTP_201_CREATED)
async def create_video_asset(
    payload: VideoAssetCreate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> VideoAssetOut:
    lesson = await db.get(Lesson, payload.lesson_id)
    if lesson is None or lesson.lesson_type != "video":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bài học không tồn tại hoặc không phải loại video")
    if await db.get(VideoAsset, payload.video_id) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="video_id đã tồn tại")
    obj = VideoAsset(**payload.model_dump())
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    return VideoAssetOut.model_validate(obj)


@router.patch("/video-assets/{video_id}", response_model=VideoAssetOut)
async def update_video_asset(
    video_id: str,
    payload: VideoAssetUpdate,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> VideoAssetOut:
    obj = await db.get(VideoAsset, video_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy video")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(obj, k, v)
    await db.commit()
    await db.refresh(obj)
    return VideoAssetOut.model_validate(obj)


@router.delete("/video-assets/{video_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_video_asset(
    video_id: str,
    _: CurrentUser = Depends(STAFF_ROLES),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = await db.get(VideoAsset, video_id)
    if obj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy video")
    await db.delete(obj)
    await db.commit()
