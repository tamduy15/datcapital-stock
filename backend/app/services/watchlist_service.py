from __future__ import annotations

from app.db.repos.watchlist_postgres_repo import (
    add_watchlist_symbol,
    is_symbol_in_watchlist,
    list_watchlist_symbols,
    remove_watchlist_symbol,
)


async def get_watchlist_payload(user_id: str) -> dict:
    symbols = await list_watchlist_symbols(user_id)
    return {
        "user_id": user_id,
        "symbols": symbols,
        "total": len(symbols),
    }


async def add_to_watchlist(symbol: str, user_id: str) -> dict:
    clean_symbol = str(symbol or "").strip().upper()
    if not clean_symbol:
        raise ValueError("Missing symbol")

    await add_watchlist_symbol(user_id, clean_symbol)

    return {
        "ok": True,
        "user_id": user_id,
        "symbol": clean_symbol,
        "in_watchlist": True,
    }


async def remove_from_watchlist(symbol: str, user_id: str) -> dict:
    clean_symbol = str(symbol or "").strip().upper()
    if not clean_symbol:
        raise ValueError("Missing symbol")

    await remove_watchlist_symbol(user_id, clean_symbol)

    return {
        "ok": True,
        "user_id": user_id,
        "symbol": clean_symbol,
        "in_watchlist": False,
    }


async def get_watchlist_status(symbol: str, user_id: str) -> dict:
    clean_symbol = str(symbol or "").strip().upper()
    if not clean_symbol:
        raise ValueError("Missing symbol")

    return {
        "user_id": user_id,
        "symbol": clean_symbol,
        "in_watchlist": await is_symbol_in_watchlist(user_id, clean_symbol),
    }