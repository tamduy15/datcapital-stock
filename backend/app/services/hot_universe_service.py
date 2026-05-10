from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


DEFAULT_HOT_LIMIT = 250


def _add_rows(rows, symbols: list[str], seen: set[str]) -> None:
    for row in rows:
        symbol = str(row.get("symbol") or "").strip().upper()

        if not symbol or symbol in seen:
            continue

        seen.add(symbol)
        symbols.append(symbol)


def get_hot_hose_symbols(limit: int = DEFAULT_HOT_LIMIT) -> list[str]:
    safe_limit = max(1, int(limit or DEFAULT_HOT_LIMIT))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT wi.symbol
                FROM watchlist_items wi
                JOIN watchlist_lists wl
                  ON wl.id = wi.list_id
                WHERE wi.symbol IS NOT NULL
                  AND TRIM(wi.symbol) <> ''
                """
            )
            watchlist_rows = cur.fetchall()

            cur.execute(
                """
                SELECT DISTINCT symbol
                FROM signal_snapshot_latest
                WHERE holding = TRUE
                  AND symbol IS NOT NULL
                  AND TRIM(symbol) <> ''
                """
            )
            holding_rows = cur.fetchall()

            cur.execute(
                """
                SELECT symbol
                FROM (
                    SELECT
                        symbol,
                        MAX(COALESCE(volume, 0)) AS max_volume
                    FROM screener_snapshot_latest
                    WHERE symbol IS NOT NULL
                      AND TRIM(symbol) <> ''
                      AND UPPER(COALESCE(exchange, '')) IN ('HSX', 'HOSE')
                    GROUP BY symbol
                ) ranked
                ORDER BY max_volume DESC, symbol ASC
                LIMIT %(limit)s
                """,
                {"limit": max(safe_limit, 50)},
            )
            top_liquidity_rows = cur.fetchall()

    symbols: list[str] = []
    seen: set[str] = set()

    _add_rows(watchlist_rows, symbols, seen)
    _add_rows(holding_rows, symbols, seen)
    _add_rows(top_liquidity_rows, symbols, seen)

    return symbols[:safe_limit]


def get_hot_derivative_symbols() -> list[str]:
    return []