from __future__ import annotations

from app.db.duckdb import get_duckdb_connection


DEFAULT_HOT_LIMIT = 250


def get_hot_hose_symbols(limit: int = DEFAULT_HOT_LIMIT) -> list[str]:
    with get_duckdb_connection() as con:
        watchlist_rows = con.execute(
            """
            SELECT DISTINCT symbol
            FROM watchlists
            WHERE symbol IS NOT NULL
              AND TRIM(symbol) <> ''
            """
        ).fetchall()

        holding_rows = con.execute(
            """
            SELECT DISTINCT symbol
            FROM signal_snapshot_latest
            WHERE holding = TRUE
              AND symbol IS NOT NULL
              AND TRIM(symbol) <> ''
            """
        ).fetchall()

        top_liquidity_rows = con.execute(
            """
            SELECT DISTINCT symbol
            FROM screener_snapshot_latest
            WHERE symbol IS NOT NULL
              AND TRIM(symbol) <> ''
              AND UPPER(COALESCE(exchange, '')) = 'HSX'
            ORDER BY COALESCE(volume, 0) DESC
            LIMIT ?
            """,
            [max(limit, 50)],
        ).fetchall()

    symbols: list[str] = []
    seen: set[str] = set()

    def add_rows(rows):
        for row in rows:
            symbol = str(row[0]).strip().upper() if row and row[0] else ""
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            symbols.append(symbol)

    add_rows(watchlist_rows)
    add_rows(holding_rows)
    add_rows(top_liquidity_rows)

    return symbols[:limit]


def get_hot_derivative_symbols() -> list[str]:
    return []