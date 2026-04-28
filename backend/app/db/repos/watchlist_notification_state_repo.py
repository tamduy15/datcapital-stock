from __future__ import annotations

from datetime import datetime, timezone

from app.db.duckdb import get_duckdb_connection


def get_watchlist_notification_state(user_id: str, symbol: str) -> dict | None:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT
              user_id,
              symbol,
              last_action,
              last_signal_label,
              last_signal_time,
              last_target1,
              last_target2,
              last_target3,
              last_stop_loss,
              target1_notified,
              target2_notified,
              target3_notified,
              stop_loss_notified,
              updated_at
            FROM watchlist_notification_state
            WHERE user_id = ? AND symbol = ?
            LIMIT 1
            """,
            [user_id, symbol],
        ).fetchone()

    if not row:
        return None

    return {
        "user_id": row[0],
        "symbol": row[1],
        "last_action": row[2],
        "last_signal_label": row[3],
        "last_signal_time": row[4],
        "last_target1": row[5],
        "last_target2": row[6],
        "last_target3": row[7],
        "last_stop_loss": row[8],
        "target1_notified": bool(row[9]),
        "target2_notified": bool(row[10]),
        "target3_notified": bool(row[11]),
        "stop_loss_notified": bool(row[12]),
        "updated_at": str(row[13]) if row[13] is not None else None,
    }


def upsert_watchlist_notification_state(
    *,
    user_id: str,
    symbol: str,
    last_action: str | None,
    last_signal_label: str | None,
    last_signal_time: str | None,
    last_target1: float | None,
    last_target2: float | None,
    last_target3: float | None,
    last_stop_loss: float | None,
    target1_notified: bool,
    target2_notified: bool,
    target3_notified: bool,
    stop_loss_notified: bool,
) -> None:
    updated_at = datetime.now(timezone.utc)

    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT INTO watchlist_notification_state (
              user_id,
              symbol,
              last_action,
              last_signal_label,
              last_signal_time,
              last_target1,
              last_target2,
              last_target3,
              last_stop_loss,
              target1_notified,
              target2_notified,
              target3_notified,
              stop_loss_notified,
              updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (user_id, symbol) DO UPDATE SET
              last_action = excluded.last_action,
              last_signal_label = excluded.last_signal_label,
              last_signal_time = excluded.last_signal_time,
              last_target1 = excluded.last_target1,
              last_target2 = excluded.last_target2,
              last_target3 = excluded.last_target3,
              last_stop_loss = excluded.last_stop_loss,
              target1_notified = excluded.target1_notified,
              target2_notified = excluded.target2_notified,
              target3_notified = excluded.target3_notified,
              stop_loss_notified = excluded.stop_loss_notified,
              updated_at = excluded.updated_at
            """,
            [
                user_id,
                symbol,
                last_action,
                last_signal_label,
                last_signal_time,
                last_target1,
                last_target2,
                last_target3,
                last_stop_loss,
                target1_notified,
                target2_notified,
                target3_notified,
                stop_loss_notified,
                updated_at,
            ],
        )
        con.commit()

def list_all_watchlist_users() -> list[str]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT DISTINCT user_id
            FROM watchlists
            ORDER BY user_id
            """
        ).fetchall()

    return [str(row[0]) for row in rows if row and row[0]]