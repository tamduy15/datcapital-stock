from __future__ import annotations

import json
from uuid import uuid4

from app.db.postgres_sync import get_postgres_connection


def _row_to_dict(row) -> dict | None:
    if row is None:
        return None

    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "type": row["type"],
        "title": row["title"],
        "message": row["message"],
        "href": row["href"],
        "level": row["level"],
        "is_read": bool(row["is_read"]),
        "created_at": row["created_at"].isoformat() if row["created_at"] is not None else None,
        "read_at": row["read_at"].isoformat() if row["read_at"] is not None else None,
        "created_by": row["created_by"],
        "meta_json": row["meta_json"],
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

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO notifications (
                    id,
                    user_id,
                    type,
                    title,
                    message,
                    href,
                    level,
                    is_read,
                    created_at,
                    read_at,
                    created_by,
                    meta_json
                )
                VALUES (
                    %(id)s,
                    %(user_id)s,
                    %(type)s,
                    %(title)s,
                    %(message)s,
                    %(href)s,
                    %(level)s,
                    FALSE,
                    now(),
                    NULL,
                    %(created_by)s,
                    %(meta_json)s
                )
                """,
                {
                    "id": notification_id,
                    "user_id": user_id,
                    "type": type,
                    "title": title,
                    "message": message,
                    "href": href,
                    "level": level,
                    "created_by": created_by,
                    "meta_json": meta_json,
                },
            )
        con.commit()

    return notification_id


def list_notifications_for_user(user_id: str, limit: int = 20) -> list[dict]:
    safe_limit = max(1, min(int(limit or 20), 100))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    user_id,
                    type,
                    title,
                    message,
                    href,
                    level,
                    is_read,
                    created_at,
                    read_at,
                    created_by,
                    meta_json
                FROM notifications
                WHERE user_id = %(user_id)s
                ORDER BY is_read ASC, created_at DESC
                LIMIT %(limit)s
                """,
                {
                    "user_id": user_id,
                    "limit": safe_limit,
                },
            )
            rows = cur.fetchall()

    return [_row_to_dict(row) for row in rows if row is not None]


def count_unread_notifications(user_id: str) -> int:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS total
                FROM notifications
                WHERE user_id = %(user_id)s
                  AND is_read = FALSE
                """,
                {"user_id": user_id},
            )
            row = cur.fetchone()

    return int(row["total"] if row else 0)


def mark_notification_as_read(notification_id: str, user_id: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE notifications
                SET is_read = TRUE,
                    read_at = now()
                WHERE id = %(notification_id)s
                  AND user_id = %(user_id)s
                """,
                {
                    "notification_id": notification_id,
                    "user_id": user_id,
                },
            )
        con.commit()


def mark_all_notifications_as_read(user_id: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE notifications
                SET is_read = TRUE,
                    read_at = now()
                WHERE user_id = %(user_id)s
                  AND is_read = FALSE
                """,
                {"user_id": user_id},
            )
        con.commit()


def list_admin_sent_notifications(created_by: str, limit: int = 50) -> list[dict]:
    safe_limit = max(1, min(int(limit or 50), 200))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    user_id,
                    type,
                    title,
                    message,
                    href,
                    level,
                    is_read,
                    created_at,
                    read_at,
                    created_by,
                    meta_json
                FROM notifications
                WHERE created_by = %(created_by)s
                  AND type = 'admin_message'
                ORDER BY created_at DESC
                LIMIT %(limit)s
                """,
                {
                    "created_by": created_by,
                    "limit": safe_limit,
                },
            )
            rows = cur.fetchall()

    return [_row_to_dict(row) for row in rows if row is not None]


def has_unread_notification_by_key(
    *,
    user_id: str,
    type: str,
    title: str,
    message: str,
) -> bool:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM notifications
                WHERE user_id = %(user_id)s
                  AND type = %(type)s
                  AND title = %(title)s
                  AND message = %(message)s
                  AND is_read = FALSE
                LIMIT 1
                """,
                {
                    "user_id": user_id,
                    "type": type,
                    "title": title,
                    "message": message,
                },
            )
            row = cur.fetchone()

    return row is not None


def delete_notifications_older_than_days(days: int = 1) -> int:
    safe_days = max(1, int(days or 1))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                DELETE FROM notifications
                WHERE created_at < (now() - (%(days)s || ' days')::interval)
                """,
                {"days": safe_days},
            )
            deleted = cur.rowcount
        con.commit()

    return int(deleted or 0)

def cleanup_runtime_notifications(
    *,
    runtime_days: int = 7,
    read_days: int = 3,
    keep_latest_per_user: int = 200,
) -> dict:
    safe_runtime_days = max(1, int(runtime_days or 7))
    safe_read_days = max(1, int(read_days or 3))
    safe_keep_latest = max(50, int(keep_latest_per_user or 200))

    runtime_types = (
        "signal",
        "watchlist_signal",
        "watchlist_target",
        "watchlist_risk",
        "market_index",
        "market_breadth",
        "market_industry",
        "market_money_flow",
    )

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            # 1. Xóa runtime notifications đã đọc sau read_days.
            cur.execute(
                """
                DELETE FROM notifications
                WHERE is_read = TRUE
                  AND type = ANY(%(types)s)
                  AND created_at < (now() - (%(days)s || ' days')::interval)
                """,
                {"types": list(runtime_types), "days": safe_read_days},
            )
            deleted_read = int(cur.rowcount or 0)

            # 2. Xóa runtime notifications quá cũ dù chưa đọc.
            cur.execute(
                """
                DELETE FROM notifications
                WHERE type = ANY(%(types)s)
                  AND created_at < (now() - (%(days)s || ' days')::interval)
                """,
                {"types": list(runtime_types), "days": safe_runtime_days},
            )
            deleted_old = int(cur.rowcount or 0)

            # 3. Giữ tối đa N notification mới nhất mỗi user cho runtime types.
            cur.execute(
                """
                WITH ranked AS (
                    SELECT
                        id,
                        ROW_NUMBER() OVER (
                            PARTITION BY user_id
                            ORDER BY created_at DESC
                        ) AS rn
                    FROM notifications
                    WHERE type = ANY(%(types)s)
                )
                DELETE FROM notifications n
                USING ranked r
                WHERE n.id = r.id
                  AND r.rn > %(keep_latest)s
                """,
                {"types": list(runtime_types), "keep_latest": safe_keep_latest},
            )
            deleted_overflow = int(cur.rowcount or 0)

        con.commit()

    return {
        "deleted_read": deleted_read,
        "deleted_old": deleted_old,
        "deleted_overflow": deleted_overflow,
        "deleted_total": deleted_read + deleted_old + deleted_overflow,
    }