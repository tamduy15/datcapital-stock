from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text_value = str(value).strip()
    return text_value or None


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text_value = _safe_text(value)
    if not text_value:
        return None

    candidates = [
        text_value,
        text_value.replace("Z", "+00:00"),
        text_value.replace(" ", "T"),
        text_value.replace(" ", "T").replace("Z", "+00:00"),
    ]

    for candidate in candidates:
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            pass

    for fmt in [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
    ]:
        try:
            parsed = datetime.strptime(text_value, fmt)
            return parsed.replace(tzinfo=timezone.utc)
        except Exception:
            pass

    return None


async def get_user_by_username(username: str) -> dict[str, Any] | None:
    clean_username = str(username or "").strip()
    if not clean_username:
        return None

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT
                    id,
                    full_name,
                    phone,
                    username,
                    password_hash,
                    role,
                    expires_at,
                    is_active,
                    email,
                    created_at,
                    updated_at
                FROM users
                WHERE lower(username) = lower(:username)
                LIMIT 1
                """
            ),
            {"username": clean_username},
        )

        row = result.mappings().first()

    return dict(row) if row else None


async def get_user_by_id(user_id: str) -> dict[str, Any] | None:
    clean_user_id = str(user_id or "").strip()
    if not clean_user_id:
        return None

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT
                    id,
                    full_name,
                    phone,
                    username,
                    password_hash,
                    role,
                    expires_at,
                    is_active,
                    email,
                    created_at,
                    updated_at
                FROM users
                WHERE id = :user_id
                LIMIT 1
                """
            ),
            {"user_id": clean_user_id},
        )

        row = result.mappings().first()

    return dict(row) if row else None


async def upsert_user(
    *,
    user_id: str | None,
    username: str,
    password_hash: str,
    full_name: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    role: str = "customer",
    expires_at: Any = None,
    is_active: bool = True,
) -> dict[str, Any]:
    clean_user_id = _safe_text(user_id) or str(uuid4())
    clean_username = _safe_text(username)

    if not clean_username:
        raise ValueError("Missing username")

    parsed_expires_at = _parse_datetime(expires_at)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                INSERT INTO users (
                    id,
                    username,
                    password_hash,
                    full_name,
                    phone,
                    email,
                    role,
                    expires_at,
                    is_active,
                    created_at,
                    updated_at
                )
                VALUES (
                    :id,
                    :username,
                    :password_hash,
                    :full_name,
                    :phone,
                    :email,
                    :role,
                    :expires_at,
                    :is_active,
                    now(),
                    now()
                )
                ON CONFLICT (username) DO UPDATE SET
                    password_hash = EXCLUDED.password_hash,
                    full_name = EXCLUDED.full_name,
                    phone = EXCLUDED.phone,
                    email = EXCLUDED.email,
                    role = EXCLUDED.role,
                    expires_at = EXCLUDED.expires_at,
                    is_active = EXCLUDED.is_active,
                    updated_at = now()
                RETURNING
                    id,
                    full_name,
                    phone,
                    username,
                    password_hash,
                    role,
                    expires_at,
                    is_active,
                    email,
                    created_at,
                    updated_at
                """
            ),
            {
                "id": clean_user_id,
                "username": clean_username,
                "password_hash": password_hash,
                "full_name": _safe_text(full_name),
                "phone": _safe_text(phone),
                "email": _safe_text(email),
                "role": _safe_text(role) or "customer",
                "expires_at": parsed_expires_at,
                "is_active": bool(is_active),
            },
        )

        row = result.mappings().one()
        await session.commit()

    return dict(row)


async def update_user_password(user_id: str, password_hash: str) -> None:
    clean_user_id = str(user_id or "").strip()
    if not clean_user_id:
        return

    async with AsyncSessionLocal() as session:
        await session.execute(
            text(
                """
                UPDATE users
                SET password_hash = :password_hash,
                    updated_at = now()
                WHERE id = :user_id
                """
            ),
            {
                "user_id": clean_user_id,
                "password_hash": password_hash,
            },
        )
        await session.commit()