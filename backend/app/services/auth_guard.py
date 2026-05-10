from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.core.security import decode_access_token


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Invalid Authorization header")

    token = parts[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Invalid Authorization header")

    return token


def get_auth_payload(authorization: str | None) -> dict[str, Any]:
    token = _extract_bearer_token(authorization)
    payload = decode_access_token(token)

    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    # Trước đây bắt buộc sid vì user_sessions nằm trong DuckDB.
    # Hiện auth đã chuyển sang PostgreSQL users, session id là optional.
    return payload


def get_user_id_from_authorization(authorization: str | None) -> str:
    payload = get_auth_payload(authorization)
    return str(payload["sub"])


def logout_current_session(authorization: str | None) -> dict:
    # Local-safe logout: frontend xóa token là đủ.
    # Sau này nếu cần quản lý phiên, tạo user_sessions trong PostgreSQL.
    get_auth_payload(authorization)
    return {"ok": True}