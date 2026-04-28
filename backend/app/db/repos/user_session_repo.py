from __future__ import annotations

from uuid import uuid4

from app.db.duckdb import get_duckdb_connection


def deactivate_all_user_sessions(user_id: str) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE user_sessions
            SET is_active = FALSE
            WHERE user_id = ?
            """,
            [user_id],
        )
        con.commit()


def create_user_session(
    user_id: str,
    device_fingerprint: str | None = None,
) -> str:
    session_id = str(uuid4())

    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT INTO user_sessions (
              id,
              user_id,
              device_fingerprint,
              refresh_token_hash,
              is_active,
              last_seen_at,
              created_at
            )
            VALUES (?, ?, ?, NULL, TRUE, current_timestamp, current_timestamp)
            """,
            [session_id, user_id, device_fingerprint],
        )
        con.commit()

    return session_id


def get_session_by_id(session_id: str) -> dict | None:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT
              id,
              user_id,
              device_fingerprint,
              is_active,
              last_seen_at,
              created_at
            FROM user_sessions
            WHERE id = ?
            LIMIT 1
            """,
            [session_id],
        ).fetchone()

    if not row:
        return None

    return {
        "id": row[0],
        "user_id": row[1],
        "device_fingerprint": row[2],
        "is_active": bool(row[3]),
        "last_seen_at": row[4],
        "created_at": row[5],
    }


def deactivate_session(session_id: str) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE user_sessions
            SET is_active = FALSE
            WHERE id = ?
            """,
            [session_id],
        )
        con.commit()


def touch_session(session_id: str) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE user_sessions
            SET last_seen_at = current_timestamp
            WHERE id = ?
            """,
            [session_id],
        )
        con.commit()