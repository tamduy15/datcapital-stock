from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.postgres_sync import get_postgres_connection


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text = _safe_text(value)
    if not text:
        return None

    candidates = [
        text,
        text.replace("Z", "+00:00"),
        text.replace(" ", "T"),
        text.replace(" ", "T").replace("Z", "+00:00"),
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
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except Exception:
            pass

    return None


def _row_to_dict(row: dict | None) -> dict | None:
    if row is None:
        return None

    return {
        "id": row.get("id"),
        "full_name": row.get("full_name"),
        "phone": row.get("phone"),
        "username": row.get("username"),
        "password_hash": row.get("password_hash"),
        "role": row.get("role"),
        "expires_at": row.get("expires_at"),
        "is_active": bool(row.get("is_active")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def get_user_by_username(username: str) -> dict | None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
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
                    created_at,
                    updated_at
                FROM users
                WHERE lower(username) = lower(%(username)s)
                LIMIT 1
                """,
                {"username": username},
            )
            row = cur.fetchone()

    return _row_to_dict(row)


def get_user_by_id(user_id: str) -> dict | None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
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
                    created_at,
                    updated_at
                FROM users
                WHERE id = %(user_id)s
                LIMIT 1
                """,
                {"user_id": user_id},
            )
            row = cur.fetchone()

    return _row_to_dict(row)


def list_users() -> list[dict]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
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
                    created_at,
                    updated_at
                FROM users
                ORDER BY created_at DESC, username ASC
                """
            )
            rows = cur.fetchall()

    return [_row_to_dict(row) for row in rows if row is not None]


def create_user(
    user_id: str,
    full_name: str | None,
    phone: str | None,
    username: str,
    password_hash: str,
    role: str,
    expires_at: str | None,
    is_active: bool = True,
) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (
                    id,
                    full_name,
                    phone,
                    username,
                    password_hash,
                    role,
                    expires_at,
                    is_active,
                    created_at,
                    updated_at
                )
                VALUES (
                    %(id)s,
                    %(full_name)s,
                    %(phone)s,
                    %(username)s,
                    %(password_hash)s,
                    %(role)s,
                    %(expires_at)s,
                    %(is_active)s,
                    now(),
                    now()
                )
                """,
                {
                    "id": user_id,
                    "full_name": _safe_text(full_name),
                    "phone": _safe_text(phone),
                    "username": username,
                    "password_hash": password_hash,
                    "role": _safe_text(role) or "customer",
                    "expires_at": _parse_datetime(expires_at),
                    "is_active": bool(is_active),
                },
            )
        con.commit()


def update_user_profile(
    user_id: str,
    full_name: str | None,
    phone: str | None,
    role: str,
    expires_at: str | None,
    is_active: bool,
) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET
                    full_name = %(full_name)s,
                    phone = %(phone)s,
                    role = %(role)s,
                    expires_at = %(expires_at)s,
                    is_active = %(is_active)s,
                    updated_at = now()
                WHERE id = %(user_id)s
                """,
                {
                    "user_id": user_id,
                    "full_name": _safe_text(full_name),
                    "phone": _safe_text(phone),
                    "role": _safe_text(role) or "customer",
                    "expires_at": _parse_datetime(expires_at),
                    "is_active": bool(is_active),
                },
            )
        con.commit()


def update_user_password(user_id: str, password_hash: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET password_hash = %(password_hash)s,
                    updated_at = now()
                WHERE id = %(user_id)s
                """,
                {
                    "user_id": user_id,
                    "password_hash": password_hash,
                },
            )
        con.commit()


def update_user_expires_at(user_id: str, expires_at: str | None) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET expires_at = %(expires_at)s,
                    updated_at = now()
                WHERE id = %(user_id)s
                """,
                {
                    "user_id": user_id,
                    "expires_at": _parse_datetime(expires_at),
                },
            )
        con.commit()


def update_user_active(user_id: str, is_active: bool) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE users
                SET is_active = %(is_active)s,
                    updated_at = now()
                WHERE id = %(user_id)s
                """,
                {
                    "user_id": user_id,
                    "is_active": bool(is_active),
                },
            )
        con.commit()


def delete_user(user_id: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                DELETE FROM watchlist_lists
                WHERE user_id = %(user_id)s
                """,
                {"user_id": user_id},
            )
            cur.execute(
                """
                DELETE FROM notifications
                WHERE user_id = %(user_id)s
                   OR created_by = %(user_id)s
                """,
                {"user_id": user_id},
            )
            cur.execute(
                """
                DELETE FROM watchlist_notification_state
                WHERE user_id = %(user_id)s
                """,
                {"user_id": user_id},
            )
            cur.execute(
                """
                DELETE FROM users
                WHERE id = %(user_id)s
                """,
                {"user_id": user_id},
            )
        con.commit()