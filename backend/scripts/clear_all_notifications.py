from __future__ import annotations

from app.db.duckdb import get_duckdb_connection


def main():
    with get_duckdb_connection() as con:
        notifications_deleted = con.execute(
            "DELETE FROM notifications RETURNING 1"
        ).fetchall()

        watchlist_state_deleted = con.execute(
            "DELETE FROM watchlist_notification_state RETURNING 1"
        ).fetchall()

        market_state_deleted = con.execute(
            "DELETE FROM market_notification_state RETURNING 1"
        ).fetchall()

        con.commit()

    print(
        {
            "ok": True,
            "notifications_deleted": len(notifications_deleted),
            "watchlist_notification_state_deleted": len(watchlist_state_deleted),
            "market_notification_state_deleted": len(market_state_deleted),
        }
    )


if __name__ == "__main__":
    main()