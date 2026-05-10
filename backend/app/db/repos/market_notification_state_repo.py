from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def get_market_notification_state(state_key: str) -> str | None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT state_json
                FROM market_notification_state
                WHERE state_key = %(state_key)s
                LIMIT 1
                """,
                {"state_key": state_key},
            )
            row = cur.fetchone()

    return row["state_json"] if row else None


def upsert_market_notification_state(state_key: str, state_json: str) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO market_notification_state (
                    state_key,
                    state_json,
                    updated_at
                )
                VALUES (
                    %(state_key)s,
                    %(state_json)s,
                    now()
                )
                ON CONFLICT (state_key) DO UPDATE SET
                    state_json = EXCLUDED.state_json,
                    updated_at = now()
                """,
                {
                    "state_key": state_key,
                    "state_json": state_json,
                },
            )
        con.commit()