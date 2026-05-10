from __future__ import annotations

from uuid import uuid4

from app.db.postgres_sync import get_postgres_connection


def _normalize_symbol(symbol: str) -> str:
    return str(symbol or "").strip().upper()


def _get_or_create_default_list_id(user_id: str) -> str:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT id
                FROM watchlist_lists
                WHERE user_id = %(user_id)s
                  AND is_default = TRUE
                ORDER BY created_at ASC
                LIMIT 1
                """,
                {"user_id": user_id},
            )
            row = cur.fetchone()

            if row:
                return str(row["id"])

            list_id = str(uuid4())

            cur.execute(
                """
                INSERT INTO watchlist_lists (
                    id,
                    user_id,
                    name,
                    is_default,
                    sort_order,
                    created_at,
                    updated_at
                )
                VALUES (
                    %(id)s,
                    %(user_id)s,
                    'Watchlist',
                    TRUE,
                    0,
                    now(),
                    now()
                )
                """,
                {
                    "id": list_id,
                    "user_id": user_id,
                },
            )

        con.commit()

    return list_id


def list_watchlist_symbols(user_id: str) -> list[str]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT wi.symbol
                FROM watchlist_items wi
                JOIN watchlist_lists wl
                  ON wl.id = wi.list_id
                WHERE wl.user_id = %(user_id)s
                ORDER BY wl.is_default DESC, wi.created_at DESC, wi.symbol ASC
                """,
                {"user_id": user_id},
            )
            rows = cur.fetchall()

    symbols: list[str] = []

    for row in rows:
        symbol = _normalize_symbol(row.get("symbol"))
        if symbol and symbol not in symbols:
            symbols.append(symbol)

    return symbols


def add_watchlist_symbol(user_id: str, symbol: str) -> None:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return

    list_id = _get_or_create_default_list_id(user_id)

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO watchlist_items (
                    id,
                    list_id,
                    symbol,
                    sort_order,
                    created_at
                )
                VALUES (
                    %(id)s,
                    %(list_id)s,
                    %(symbol)s,
                    0,
                    now()
                )
                ON CONFLICT (list_id, symbol) DO NOTHING
                """,
                {
                    "id": str(uuid4()),
                    "list_id": list_id,
                    "symbol": clean_symbol,
                },
            )
        con.commit()


def remove_watchlist_symbol(user_id: str, symbol: str) -> None:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                DELETE FROM watchlist_items wi
                USING watchlist_lists wl
                WHERE wi.list_id = wl.id
                  AND wl.user_id = %(user_id)s
                  AND wi.symbol = %(symbol)s
                """,
                {
                    "user_id": user_id,
                    "symbol": clean_symbol,
                },
            )
        con.commit()


def is_symbol_in_watchlist(user_id: str, symbol: str) -> bool:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return False

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM watchlist_items wi
                JOIN watchlist_lists wl
                  ON wl.id = wi.list_id
                WHERE wl.user_id = %(user_id)s
                  AND wi.symbol = %(symbol)s
                LIMIT 1
                """,
                {
                    "user_id": user_id,
                    "symbol": clean_symbol,
                },
            )
            row = cur.fetchone()

    return row is not None