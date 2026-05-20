from __future__ import annotations

from app.db.repos.watchlist_postgres_repo import (
    add_symbol_to_watchlist_list,
    create_watchlist_list,
    delete_watchlist_list,
    list_symbols_for_watchlist_list,
    list_watchlist_lists,
    remove_symbol_from_watchlist_list,
    update_watchlist_list,
)


async def get_watchlist_lists_payload(user_id: str) -> dict:
    lists = await list_watchlist_lists(user_id)

    return {
        "user_id": user_id,
        "lists": [
            {
                "id": str(item["id"]),
                "name": item["name"],
                "is_default": bool(item["is_default"]),
                "sort_order": int(item["sort_order"] or 0),
                "total_symbols": int(item["total_symbols"] or 0),
                "created_at": str(item["created_at"]) if item.get("created_at") else None,
                "updated_at": str(item["updated_at"]) if item.get("updated_at") else None,
            }
            for item in lists
        ],
        "total": len(lists),
    }


async def create_watchlist_list_payload(user_id: str, name: str) -> dict:
    item = await create_watchlist_list(user_id, name)

    return {
        "ok": True,
        "list": {
            "id": str(item["id"]),
            "name": item["name"],
            "is_default": bool(item["is_default"]),
            "sort_order": int(item["sort_order"] or 0),
        },
    }


async def update_watchlist_list_payload(
    user_id: str,
    list_id: str,
    name: str | None = None,
    is_default: bool | None = None,
) -> dict:
    item = await update_watchlist_list(
        user_id=user_id,
        list_id=list_id,
        name=name,
        is_default=is_default,
    )

    return {
        "ok": True,
        "list": {
            "id": str(item["id"]),
            "name": item["name"],
            "is_default": bool(item["is_default"]),
            "sort_order": int(item["sort_order"] or 0),
        },
    }


async def delete_watchlist_list_payload(user_id: str, list_id: str) -> dict:
    return await delete_watchlist_list(user_id, list_id)


async def get_watchlist_list_symbols_payload(user_id: str, list_id: str) -> dict:
    symbols = await list_symbols_for_watchlist_list(user_id, list_id)

    return {
        "user_id": user_id,
        "list_id": list_id,
        "symbols": symbols,
        "total": len(symbols),
    }


async def add_symbol_to_list_payload(user_id: str, list_id: str, symbol: str) -> dict:
    return await add_symbol_to_watchlist_list(user_id, list_id, symbol)


async def remove_symbol_from_list_payload(user_id: str, list_id: str, symbol: str) -> dict:
    return await remove_symbol_from_watchlist_list(user_id, list_id, symbol)
