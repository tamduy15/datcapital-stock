from __future__ import annotations

import uuid

from app.db.duckdb import get_duckdb_connection


def list_watchlist_symbols(user_id: str) -> list[str]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT symbol
            FROM watchlists
            WHERE user_id = ?
            ORDER BY created_at DESC, symbol ASC
            """,
            [user_id],
        ).fetchall()

    return [str(row[0]).upper() for row in rows]


def add_watchlist_symbol(user_id: str, symbol: str) -> None:
    watchlist_id = str(uuid.uuid4())

    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT OR IGNORE INTO watchlists (id, user_id, symbol, created_at)
            VALUES (?, ?, ?, current_timestamp)
            """,
            [watchlist_id, user_id, symbol.upper()],
        )
        con.commit()


def remove_watchlist_symbol(user_id: str, symbol: str) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            DELETE FROM watchlists
            WHERE user_id = ?
              AND symbol = ?
            """,
            [user_id, symbol.upper()],
        )
        con.commit()


def is_symbol_in_watchlist(user_id: str, symbol: str) -> bool:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT 1
            FROM watchlists
            WHERE user_id = ?
              AND symbol = ?
            LIMIT 1
            """,
            [user_id, symbol.upper()],
        ).fetchone()

    return row is not None