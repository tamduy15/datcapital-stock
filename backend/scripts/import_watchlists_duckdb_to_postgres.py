from __future__ import annotations

import asyncio

from app.db.duckdb import get_duckdb_connection
from app.db.repos.watchlist_postgres_repo import add_watchlist_symbol, ensure_default_watchlist


def load_duckdb_watchlists() -> list[tuple[str, str]]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT user_id, symbol
            FROM watchlists
            WHERE user_id IS NOT NULL
              AND symbol IS NOT NULL
              AND TRIM(symbol) <> ''
            ORDER BY user_id, created_at ASC, symbol ASC
            """
        ).fetchall()

    out: list[tuple[str, str]] = []

    for user_id, symbol in rows:
        clean_user_id = str(user_id or "").strip()
        clean_symbol = str(symbol or "").strip().upper()

        if clean_user_id and clean_symbol:
            out.append((clean_user_id, clean_symbol))

    return out


async def main() -> None:
    rows = load_duckdb_watchlists()

    imported = 0
    users: set[str] = set()

    for user_id, symbol in rows:
        await ensure_default_watchlist(user_id)
        await add_watchlist_symbol(user_id, symbol)
        imported += 1
        users.add(user_id)

    print(f"Imported rows: {imported}")
    print(f"Users: {len(users)}")

    for user_id in sorted(users):
        print(f"- {user_id}")


if __name__ == "__main__":
    asyncio.run(main())
