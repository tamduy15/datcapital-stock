from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def get_watchlist_notification_state(user_id: str, symbol: str) -> dict | None:
    clean_symbol = str(symbol or "").strip().upper()

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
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
                    last_target4,
                    last_stop_loss,
                    target1_notified,
                    target2_notified,
                    target3_notified,
                    target4_notified,
                    stop_loss_notified,
                    updated_at
                FROM watchlist_notification_state
                WHERE user_id = %(user_id)s
                  AND symbol = %(symbol)s
                LIMIT 1
                """,
                {
                    "user_id": user_id,
                    "symbol": clean_symbol,
                },
            )
            row = cur.fetchone()

    if not row:
        return None

    return {
        "user_id": row["user_id"],
        "symbol": row["symbol"],
        "last_action": row["last_action"],
        "last_signal_label": row["last_signal_label"],
        "last_signal_time": row["last_signal_time"],
        "last_target1": row["last_target1"],
        "last_target2": row["last_target2"],
        "last_target3": row["last_target3"],
        "last_target4": row["last_target4"],
        "last_stop_loss": row["last_stop_loss"],
        "target1_notified": bool(row["target1_notified"]),
        "target2_notified": bool(row["target2_notified"]),
        "target3_notified": bool(row["target3_notified"]),
        "target4_notified": bool(row["target4_notified"]),
        "stop_loss_notified": bool(row["stop_loss_notified"]),
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] is not None else None,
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
    last_target4: float | None = None,
    last_stop_loss: float | None,
    target1_notified: bool,
    target2_notified: bool,
    target3_notified: bool,
    target4_notified: bool = False,
    stop_loss_notified: bool,
) -> None:
    clean_symbol = str(symbol or "").strip().upper()

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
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
                    last_target4,
                    last_stop_loss,
                    target1_notified,
                    target2_notified,
                    target3_notified,
                    target4_notified,
                    stop_loss_notified,
                    updated_at
                )
                VALUES (
                    %(user_id)s,
                    %(symbol)s,
                    %(last_action)s,
                    %(last_signal_label)s,
                    %(last_signal_time)s,
                    %(last_target1)s,
                    %(last_target2)s,
                    %(last_target3)s,
                    %(last_target4)s,
                    %(last_stop_loss)s,
                    %(target1_notified)s,
                    %(target2_notified)s,
                    %(target3_notified)s,
                    %(target4_notified)s,
                    %(stop_loss_notified)s,
                    now()
                )
                ON CONFLICT (user_id, symbol) DO UPDATE SET
                    last_action = EXCLUDED.last_action,
                    last_signal_label = EXCLUDED.last_signal_label,
                    last_signal_time = EXCLUDED.last_signal_time,
                    last_target1 = EXCLUDED.last_target1,
                    last_target2 = EXCLUDED.last_target2,
                    last_target3 = EXCLUDED.last_target3,
                    last_target4 = EXCLUDED.last_target4,
                    last_stop_loss = EXCLUDED.last_stop_loss,
                    target1_notified = EXCLUDED.target1_notified,
                    target2_notified = EXCLUDED.target2_notified,
                    target3_notified = EXCLUDED.target3_notified,
                    target4_notified = EXCLUDED.target4_notified,
                    stop_loss_notified = EXCLUDED.stop_loss_notified,
                    updated_at = now()
                """,
                {
                    "user_id": user_id,
                    "symbol": clean_symbol,
                    "last_action": last_action,
                    "last_signal_label": last_signal_label,
                    "last_signal_time": last_signal_time,
                    "last_target1": last_target1,
                    "last_target2": last_target2,
                    "last_target3": last_target3,
                    "last_target4": last_target4,
                    "last_stop_loss": last_stop_loss,
                    "target1_notified": bool(target1_notified),
                    "target2_notified": bool(target2_notified),
                    "target3_notified": bool(target3_notified),
                    "target4_notified": bool(target4_notified),
                    "stop_loss_notified": bool(stop_loss_notified),
                },
            )
        con.commit()


def list_all_watchlist_users() -> list[str]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT wl.user_id
                FROM watchlist_lists wl
                JOIN watchlist_items wi
                  ON wi.list_id = wl.id
                ORDER BY wl.user_id
                """
            )
            rows = cur.fetchall()

    return [str(row["user_id"]) for row in rows if row and row.get("user_id")]