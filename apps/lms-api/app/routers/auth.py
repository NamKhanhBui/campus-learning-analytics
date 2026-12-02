"""Authentication & user identity endpoints (Argon2id + JWT)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    CurrentUser,
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    get_current_user,
    hash_password,
    password_fingerprint,
    require_roles,
    verify_password,
)
from app.db.session import get_db
from app.models.lms import (
    Course,
    CourseVersion,
    Enrollment,
    InstructorProfile,
    Role,
    StudentProfile,
    User,
    UserRole,
)
from app.schemas.lms import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    InstructorProfileOut,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SelfRegisterRequest,
    StudentProfileOut,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    norm_email = str(payload.email).strip().lower()
    user = await db.scalar(select(User).where(func.lower(User.email) == norm_email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác",
        )
    roles = list(
        (await db.execute(select(UserRole.role_id).where(UserRole.user_id == user.user_id))).scalars().all()
    )
    expires_delta = timedelta(days=7) if payload.remember_me else None
    token = create_access_token(
        user_id=user.user_id,
        email=user.email,
        roles=roles,
        expires_delta=expires_delta,
    )
    return TokenResponse(access_token=token, user_id=user.user_id, roles=roles)


@router.post("/self-register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def self_register(
    payload: SelfRegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Public self-registration limited strictly to student or instructor roles."""
    norm_email = str(payload.email).strip().lower()
    existing = await db.scalar(select(User).where(func.lower(User.email) == norm_email))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email đã được đăng ký")

    role = await db.get(Role, payload.role)
    if role is None:
        role = Role(role_id=payload.role, description=payload.role)
        db.add(role)
        await db.flush()

    user = User(
        user_id=uuid.uuid4(),
        email=norm_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_active=True,
    )
    db.add(user)
    await db.flush()
    db.add(UserRole(user_id=user.user_id, role_id=payload.role))

    if payload.role == "student":
        cohort_map = {"10": "K2026", "11": "K2025", "12": "K2024"}
        raw_code = (payload.student_code or "").strip().upper()
        student_code = raw_code or f"HS26-{payload.grade_level}A-{uuid.uuid4().hex[:6].upper()}"
        dup_code = await db.scalar(
            select(StudentProfile).where(StudentProfile.student_code == student_code)
        )
        if dup_code is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Mã học sinh đã tồn tại trong hệ thống",
            )
        db.add(
            StudentProfile(
                user_id=user.user_id,
                student_code=student_code,
                cohort=cohort_map.get(payload.grade_level, "K2026"),
                major=(payload.major or "Tự nhiên").strip(),
                class_name=(payload.class_name or f"{payload.grade_level}A1").strip(),
            )
        )
        await db.flush()

        # Auto-enroll newly registered students into matching grade-level active published courses
        matching_versions = (
            await db.execute(
                select(Course, CourseVersion)
                .join(CourseVersion, CourseVersion.course_id == Course.course_id)
                .where(
                    Course.is_published.is_(True),
                    CourseVersion.is_active.is_(True),
                    Course.course_id.like(f"%{payload.grade_level}%"),
                )
            )
        ).all()
        seen_courses: set[str] = set()
        for crs, cv in matching_versions:
            if crs.course_id in seen_courses:
                continue
            seen_courses.add(crs.course_id)
            db.add(
                Enrollment(
                    enrollment_id=f"ENR-{uuid.uuid4().hex[:12].upper()}",
                    student_id=user.user_id,
                    course_id=crs.course_id,
                    course_version_id=cv.course_version_id,
                    status="active",
                )
            )
    else:
        db.add(
            InstructorProfile(
                user_id=user.user_id,
                faculty=(payload.faculty or "Khoa học Tự nhiên").strip(),
                academic_title=(payload.academic_title or "Giáo viên").strip(),
            )
        )

    await db.commit()
    token = create_access_token(user_id=user.user_id, email=user.email, roles=[payload.role])
    return TokenResponse(access_token=token, user_id=user.user_id, roles=[payload.role])


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> ForgotPasswordResponse:
    norm_email = str(payload.email).strip().lower()
    user = await db.scalar(select(User).where(func.lower(User.email) == norm_email))
    if user is None or not user.is_active:
        return ForgotPasswordResponse(
            message="Nếu email tồn tại trong hệ thống, mã khôi phục mật khẩu đã được khởi tạo.",
            reset_token=None,
        )
    token = create_password_reset_token(user.user_id, user.password_hash, expires_minutes=15)
    return ForgotPasswordResponse(
        message="Đã tạo mã khôi phục mật khẩu (hiệu lực 15 phút). Dùng mã này để đặt lại mật khẩu mới.",
        reset_token=token,
        expires_in_minutes=15,
    )


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    claims = decode_password_reset_token(payload.reset_token)
    try:
        user_uuid = uuid.UUID(claims["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã khôi phục không hợp lệ",
        ) from exc

    user = await db.get(User, user_uuid)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tài khoản không tồn tại hoặc đã bị khóa",
        )
    if claims.get("pwd_fp") != password_fingerprint(user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã khôi phục đã được sử dụng hoặc không còn hiệu lực",
        )

    user.password_hash = hash_password(payload.new_password)
    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "Đặt lại mật khẩu thành công. Bạn có thể đăng nhập bằng mật khẩu mới."}


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    user = await db.get(User, current_user.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài khoản")
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu hiện tại không chính xác",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới phải khác mật khẩu hiện tại",
        )

    user.password_hash = hash_password(payload.new_password)
    user.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"message": "Đổi mật khẩu thành công."}


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: RegisterRequest,
    _: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    existing = await db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email đã tồn tại")

    role = await db.get(Role, payload.role)
    if role is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Vai trò không hợp lệ")

    user = User(
        user_id=uuid.uuid4(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        is_active=True,
    )
    db.add(user)
    await db.flush()

    db.add(UserRole(user_id=user.user_id, role_id=payload.role))
    if payload.role == "student":
        if not payload.student_code or not payload.cohort or not payload.major or not payload.class_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Học sinh phải có đầy đủ student_code, cohort, major và class_name",
            )
        db.add(
            StudentProfile(
                user_id=user.user_id,
                student_code=payload.student_code,
                cohort=payload.cohort,
                major=payload.major,
                class_name=payload.class_name,
            )
        )

    await db.commit()
    return UserOut(
        user_id=user.user_id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=[payload.role],
    )


@router.get("/me", response_model=UserOut)
async def read_me(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    user = await db.get(User, current_user.user_id)
    sp = await db.get(StudentProfile, current_user.user_id)
    ip = await db.get(InstructorProfile, current_user.user_id)

    assigned_courses: list[str] = []
    if "instructor" in current_user.roles or "admin" in current_user.roles:
        assigned_courses = list(
            (
                await db.execute(
                    select(Course.course_id)
                    .where(Course.instructor_id == current_user.user_id)
                    .order_by(Course.course_id)
                )
            )
            .scalars()
            .all()
        )
    elif "student" in current_user.roles:
        assigned_courses = list(
            (
                await db.execute(
                    select(Enrollment.course_id)
                    .where(Enrollment.student_id == current_user.user_id)
                    .order_by(Enrollment.course_id)
                )
            )
            .scalars()
            .all()
        )

    return UserOut(
        user_id=current_user.user_id,
        email=current_user.email,
        full_name=current_user.full_name,
        is_active=user.is_active if user else True,
        roles=sorted(current_user.roles),
        created_at=user.created_at if user else None,
        student_profile=(
            StudentProfileOut(
                student_code=sp.student_code,
                cohort=sp.cohort,
                major=sp.major,
                class_name=sp.class_name,
            )
            if sp
            else None
        ),
        instructor_profile=(
            InstructorProfileOut(
                faculty=ip.faculty,
                academic_title=ip.academic_title,
            )
            if ip
            else None
        ),
        assigned_courses=assigned_courses,
    )
