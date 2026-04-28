from __future__ import annotations

import json
from uuid import uuid4

from app.db.duckdb import get_duckdb_connection


def _row_to_dict(row) -> dict | None:
    if row is None:
        return None

    return {
        "id": row[0],
        "user_id": row[1],
        "type": row[2],
        "title": row[3],
        "message": row[4],
        "href": row[5],
        "level": row[6],
        "is_read": bool(row[7]),
        "created_at": str(row[8]) if row[8] is not None else None,
        "read_at": str(row[9]) if row[9] is not None else None,
        "created_by": row[10],
        "meta_json": row[11],
    }


def create_notification(
    *,
    user_id: str,
    type: str,
    title: str,
    message: str,
    href: str | None = None,
    level: str = "info",
    created_by: str | None = None,
    meta: dict | None = None,
) -> str:
    notification_id = str(uuid4())
    meta_json = json.dumps(meta, ensure_ascii=False) if meta else None

    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT INTO notifications (
              id, user_id, type, title, message, href,
              level, is_read, created_at, read_at, created_by, meta_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, FALSE, current_timestamp, NULL, ?, ?)
            """,
            [
                notification_id,
                user_id,
                type,
                title,
                message,
                href,
                level,
                created_by,
                meta_json,
            ],
        )
        con.commit()

    return notification_id


def list_notifications_for_user(user_id: str, limit: int = 20) -> list[dict]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT
              id, user_id, type, title, message, href,
              level, is_read, created_at, read_at, created_by, meta_json
            FROM notifications
            WHERE user_id = ?
            ORDER BY is_read ASC, created_at DESC
            LIMIT ?
            """,
            [user_id, limit],
        ).fetchall()

    return [_row_to_dict(row) for row in rows]


def count_unread_notifications(user_id: str) -> int:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT count(*)
            FROM notifications
            WHERE user_id = ? AND is_read = FALSE
            """,
            [user_id],
        ).fetchone()

    return int(row[0] if row else 0)


def mark_notification_as_read(notification_id: str, user_id: str) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE notifications
            SET is_read = TRUE,
                read_at = current_timestamp
            WHERE id = ? AND user_id = ?
            """,
            [notification_id, user_id],
        )
        con.commit()


def mark_all_notifications_as_read(user_id: str) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE notifications
            SET is_read = TRUE,
                read_at = current_timestamp
            WHERE user_id = ? AND is_read = FALSE
            """,
            [user_id],
        )
        con.commit()

def list_admin_sent_notifications(created_by: str, limit: int = 50) -> list[dict]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT
              id, user_id, type, title, message, href,
              level, is_read, created_at, read_at, created_by, meta_json
            FROM notifications
            WHERE created_by = ?
              AND type = 'admin_message'
            ORDER BY created_at DESC
            LIMIT ?
            """,
            [created_by, limit],
        ).fetchall()

    return [_row_to_dict(row) for row in rows]


def has_unread_notification_by_key(
    *,
    user_id: str,
    type: str,
    title: str,
    message: str,
) -> bool:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT 1
            FROM notifications
            WHERE user_id = ?
              AND type = ?
              AND title = ?
              AND message = ?
              AND is_read = FALSE
            LIMIT 1
            """,
            [user_id, type, title, message],
        ).fetchone()

    return row is not None

def delete_notifications_older_than_days(days: int = 1) -> int:
    with get_duckdb_connection() as con:
        row = con.execute(
            f"""
            DELETE FROM notifications
            WHERE created_at < (current_timestamp - INTERVAL '{int(days)} day')
            RETURNING 1
            """
        ).fetchall()
        con.commit()

    return len(row)
    