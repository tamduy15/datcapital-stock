from __future__ import annotations

from uuid import uuid4

from app.db.postgres_sync import get_postgres_connection


def deactivate_all_user_sessions(user_id: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE user_sessions
                SET
                    is_active = FALSE,
                    updated_at = now()
                WHERE user_id = %(user_id)s
                """,
                {"user_id": user_id},
            )

        con.commit()


def create_user_session(
    user_id: str,
    device_fingerprint: str | None = None,
) -> str:
    session_id = str(uuid4())

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_sessions (
                    id,
                    user_id,
                    device_fingerprint,
                    refresh_token_hash,
                    is_active,
                    last_seen_at,
                    created_at,
                    updated_at
                )
                VALUES (
                    %(id)s,
                    %(user_id)s,
                    %(device_fingerprint)s,
                    NULL,
                    TRUE,
                    now(),
                    now(),
                    now()
                )
                """,
                {
                    "id": session_id,
                    "user_id": user_id,
                    "device_fingerprint": device_fingerprint,
                },
            )

        con.commit()

    return session_id


def get_session_by_id(session_id: str) -> dict | None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    user_id,
                    device_fingerprint,
                    is_active,
                    last_seen_at,
                    created_at
                FROM user_sessions
                WHERE id = %(session_id)s
                LIMIT 1
                """,
                {"session_id": session_id},
            )
            row = cur.fetchone()

    if not row:
        return None

    return {
        "id": row.get("id"),
        "user_id": row.get("user_id"),
        "device_fingerprint": row.get("device_fingerprint"),
        "is_active": bool(row.get("is_active")),
        "last_seen_at": row.get("last_seen_at"),
        "created_at": row.get("created_at"),
    }


def deactivate_session(session_id: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE user_sessions
                SET
                    is_active = FALSE,
                    updated_at = now()
                WHERE id = %(session_id)s
                """,
                {"session_id": session_id},
            )

        con.commit()


def touch_session(session_id: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE user_sessions
                SET
                    last_seen_at = now(),
                    updated_at = now()
                WHERE id = %(session_id)s
                """,
                {"session_id": session_id},
            )

        con.commit()