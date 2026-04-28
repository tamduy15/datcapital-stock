from __future__ import annotations

from datetime import datetime, timezone

from app.db.duckdb import get_duckdb_connection


def get_market_notification_state(state_key: str) -> str | None:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT state_json
            FROM market_notification_state
            WHERE state_key = ?
            LIMIT 1
            """,
            [state_key],
        ).fetchone()

    return row[0] if row else None


def upsert_market_notification_state(state_key: str, state_json: str) -> None:
    updated_at = datetime.now(timezone.utc)

    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT INTO market_notification_state (state_key, state_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT (state_key) DO UPDATE SET
              state_json = excluded.state_json,
              updated_at = excluded.updated_at
            """,
            [state_key, state_json, updated_at],
        )
        con.commit()