"""Argon2id password hashing, JWT tokens, and 5-role RBAC dependencies."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.lms import User, UserRole

VALID_ROLES = {"student", "instructor", "analyst", "data_ops", "admin"}

# Argon2id explicitly enforced per SPEC_UNIFIED.md & .antigravity/rules.md
_password_hasher = PasswordHasher(type=Type.ID)
_bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, Exception):
        return False


def create_access_token(
    user_id: uuid.UUID,
    email: str,
    roles: list[str],
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT containing user_id, email, and roles."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload = {
        "sub": str(user_id),
        "email": email,
        "roles": roles,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token không hợp lệ hoặc đã hết hạn",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@dataclass(slots=True)
class CurrentUser:
    user_id: uuid.UUID
    email: str
    full_name: str
    roles: set[str]


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Thiếu Bearer token xác thực",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims = decode_access_token(credentials.credentials)
    if claims.get("purpose", "access") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token không hợp lệ cho phiên đăng nhập",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_uuid = uuid.UUID(claims["sub"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token không chứa định danh hợp lệ",
        ) from exc

    user = await db.get(User, user_uuid)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tài khoản không tồn tại hoặc đã bị khóa",
        )

    role_rows = (
        await db.execute(select(UserRole.role_id).where(UserRole.user_id == user_uuid))
    ).scalars().all()

    return CurrentUser(
        user_id=user.user_id,
        email=user.email,
        full_name=user.full_name,
        roles=set(role_rows),
    )


def require_roles(*allowed_roles: str) -> Callable:
    """Dependency enforcing 5-role RBAC; returns 403 Forbidden if unauthorized."""
    invalid = set(allowed_roles) - VALID_ROLES
    if invalid:
        raise ValueError(f"Invalid roles in RBAC guard: {invalid}")

    async def _guard(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if not current_user.roles.intersection(allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn không có quyền thực hiện thao tác này",
            )
        return current_user

    return _guard


def password_fingerprint(password_hash: str) -> str:
    """Short cryptographic fingerprint used to bind password-reset tokens to current hash (single-use)."""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


def create_password_reset_token(
    user_id: uuid.UUID,
    password_hash: str,
    expires_minutes: int = 15,
) -> str:
    """Issue a 15-minute single-use password reset JWT."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "purpose": "password_reset",
        "pwd_fp": password_fingerprint(password_hash),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_password_reset_token(token: str) -> dict:
    """Decode and validate a password reset JWT; raise 400 on expiry/tampering."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã khôi phục mật khẩu không hợp lệ hoặc đã hết hạn",
        ) from exc
    if claims.get("purpose") != "password_reset":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mã khôi phục mật khẩu không đúng định dạng",
        )
    return claims
