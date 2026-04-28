from __future__ import annotations

from typing import Any

from app.db.duckdb import get_duckdb_connection


def _row_to_dict(row: Any) -> dict | None:
    if row is None:
        return None

    columns = [
        "id",
        "full_name",
        "phone",
        "username",
        "password_hash",
        "role",
        "expires_at",
        "is_active",
        "created_at",
        "updated_at",
    ]
    return {columns[i]: row[i] for i in range(len(columns))}


def get_user_by_username(username: str) -> dict | None:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT
              id, full_name, phone, username, password_hash,
              role, expires_at, is_active, created_at, updated_at
            FROM users
            WHERE lower(username) = lower(?)
            LIMIT 1
            """,
            [username],
        ).fetchone()

    return _row_to_dict(row)


def get_user_by_id(user_id: str) -> dict | None:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT
              id, full_name, phone, username, password_hash,
              role, expires_at, is_active, created_at, updated_at
            FROM users
            WHERE id = ?
            LIMIT 1
            """,
            [user_id],
        ).fetchone()

    return _row_to_dict(row)


def list_users() -> list[dict]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT
              id, full_name, phone, username, password_hash,
              role, expires_at, is_active, created_at, updated_at
            FROM users
            ORDER BY created_at DESC, username ASC
            """
        ).fetchall()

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
    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT INTO users (
              id, full_name, phone, username, password_hash,
              role, expires_at, is_active, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, current_timestamp, current_timestamp)
            """,
            [
                user_id,
                full_name,
                phone,
                username,
                password_hash,
                role,
                expires_at,
                is_active,
            ],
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
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE users
            SET
              full_name = ?,
              phone = ?,
              role = ?,
              expires_at = ?,
              is_active = ?,
              updated_at = current_timestamp
            WHERE id = ?
            """,
            [full_name, phone, role, expires_at, is_active, user_id],
        )
        con.commit()


def update_user_password(user_id: str, password_hash: str) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE users
            SET password_hash = ?, updated_at = current_timestamp
            WHERE id = ?
            """,
            [password_hash, user_id],
        )
        con.commit()


def update_user_expires_at(user_id: str, expires_at: str | None) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE users
            SET expires_at = ?, updated_at = current_timestamp
            WHERE id = ?
            """,
            [expires_at, user_id],
        )
        con.commit()


def update_user_active(user_id: str, is_active: bool) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE users
            SET is_active = ?, updated_at = current_timestamp
            WHERE id = ?
            """,
            [is_active, user_id],
        )
        con.commit()


def delete_user(user_id: str) -> None:
    with get_duckdb_connection() as con:
        con.execute("DELETE FROM user_sessions WHERE user_id = ?", [user_id])
        con.execute("DELETE FROM watchlists WHERE user_id = ?", [user_id])
        con.execute("DELETE FROM users WHERE id = ?", [user_id])
        con.commit()