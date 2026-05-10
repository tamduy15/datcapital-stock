from __future__ import annotations

from typing import Any

import pandas as pd

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.repos.user_postgres_repo import (
    get_user_by_id,
    get_user_by_username,
    update_user_password,
)


def _serialize_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user.get("id"),
        "full_name": user.get("full_name"),
        "phone": user.get("phone"),
        "username": user.get("username"),
        "email": user.get("email"),
        "role": user.get("role"),
        "expires_at": str(user.get("expires_at")) if user.get("expires_at") is not None else None,
        "is_active": bool(user.get("is_active")),
    }


def _is_expired(expires_at: Any) -> bool:
    if expires_at is None:
        return False

    try:
        ts = pd.to_datetime(expires_at)

        if ts.tzinfo is None:
            now = pd.Timestamp.now()
        else:
            now = pd.Timestamp.now(tz=ts.tzinfo)

        return ts < now
    except Exception:
        return False


async def login_user(
    username: str,
    password: str,
    device_fingerprint: str | None = None,
) -> dict:
    user = await get_user_by_username(username)
    if not user:
        raise ValueError("Sai tên đăng nhập hoặc mật khẩu")

    if not bool(user.get("is_active")):
        raise ValueError("Tài khoản đã bị khóa")

    if _is_expired(user.get("expires_at")):
        raise ValueError("Tài khoản đã hết hạn")

    password_hash = user.get("password_hash")
    if not password_hash or not verify_password(password, password_hash):
        raise ValueError("Sai tên đăng nhập hoặc mật khẩu")

    # Tạm thời không dùng user_sessions DuckDB nữa.
    # Sau này nếu cần quản lý phiên chi tiết, tạo bảng user_sessions trong PostgreSQL.
    token = create_access_token(
        {
            "sub": user["id"],
            "username": user["username"],
            "role": user.get("role"),
        }
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(user),
    }


async def get_current_user_payload(user_id: str) -> dict:
    user = await get_user_by_id(user_id)
    if not user:
        raise ValueError("Không tìm thấy người dùng")

    if not bool(user.get("is_active")):
        raise ValueError("Tài khoản đã bị khóa")

    if _is_expired(user.get("expires_at")):
        raise ValueError("Tài khoản đã hết hạn")

    return _serialize_user(user)


async def change_password(user_id: str, current_password: str, new_password: str) -> dict:
    user = await get_user_by_id(user_id)
    if not user:
        raise ValueError("Không tìm thấy người dùng")

    password_hash = user.get("password_hash")
    if not password_hash or not verify_password(current_password, password_hash):
        raise ValueError("Mật khẩu hiện tại không đúng")

    if len(new_password.strip()) < 6:
        raise ValueError("Mật khẩu mới phải từ 6 ký tự trở lên")

    await update_user_password(user_id, hash_password(new_password.strip()))

    return {"ok": True}