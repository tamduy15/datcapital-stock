from __future__ import annotations

from typing import Any

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal


DEFAULT_WATCHLIST_NAME = "Watchlist chính"
MAX_WATCHLISTS_PER_USER = 10


def _normalize_symbol(symbol: str) -> str:
    return str(symbol or "").strip().upper()


async def ensure_default_watchlist(user_id: str) -> dict[str, Any]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT id, user_id, name, is_default, sort_order
                FROM watchlist_lists
                WHERE user_id = :user_id
                  AND is_default = TRUE
                LIMIT 1
                """
            ),
            {"user_id": user_id},
        )
        row = result.mappings().first()

        if row:
            return dict(row)

        result = await session.execute(
            text(
                """
                INSERT INTO watchlist_lists (user_id, name, is_default, sort_order)
                VALUES (:user_id, :name, TRUE, 0)
                RETURNING id, user_id, name, is_default, sort_order
                """
            ),
            {"user_id": user_id, "name": DEFAULT_WATCHLIST_NAME},
        )
        row = result.mappings().one()
        await session.commit()
        return dict(row)


async def list_watchlist_symbols(user_id: str) -> list[str]:
    default_list = await ensure_default_watchlist(user_id)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT symbol
                FROM watchlist_items
                WHERE list_id = :list_id
                ORDER BY sort_order ASC, created_at DESC, symbol ASC
                """
            ),
            {"list_id": default_list["id"]},
        )
        rows = result.fetchall()

    return [str(row[0]).upper() for row in rows]


async def add_watchlist_symbol(user_id: str, symbol: str) -> None:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return

    default_list = await ensure_default_watchlist(user_id)

    async with AsyncSessionLocal() as session:
        await session.execute(
            text(
                """
                INSERT INTO watchlist_items (list_id, symbol, sort_order)
                VALUES (:list_id, :symbol, 0)
                ON CONFLICT (list_id, symbol) DO NOTHING
                """
            ),
            {"list_id": default_list["id"], "symbol": clean_symbol},
        )
        await session.commit()


async def remove_watchlist_symbol(user_id: str, symbol: str) -> None:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return

    default_list = await ensure_default_watchlist(user_id)

    async with AsyncSessionLocal() as session:
        await session.execute(
            text(
                """
                DELETE FROM watchlist_items
                WHERE list_id = :list_id
                  AND symbol = :symbol
                """
            ),
            {"list_id": default_list["id"], "symbol": clean_symbol},
        )
        await session.commit()


async def is_symbol_in_watchlist(user_id: str, symbol: str) -> bool:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return False

    default_list = await ensure_default_watchlist(user_id)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT 1
                FROM watchlist_items
                WHERE list_id = :list_id
                  AND symbol = :symbol
                LIMIT 1
                """
            ),
            {"list_id": default_list["id"], "symbol": clean_symbol},
        )
        row = result.first()

    return row is not None


async def list_watchlist_lists(user_id: str) -> list[dict[str, Any]]:
    await ensure_default_watchlist(user_id)

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT
                    wl.id,
                    wl.user_id,
                    wl.name,
                    wl.is_default,
                    wl.sort_order,
                    wl.created_at,
                    wl.updated_at,
                    COUNT(wi.id) AS total_symbols
                FROM watchlist_lists wl
                LEFT JOIN watchlist_items wi
                  ON wi.list_id = wl.id
                WHERE wl.user_id = :user_id
                GROUP BY wl.id
                ORDER BY wl.sort_order ASC, wl.created_at ASC
                """
            ),
            {"user_id": user_id},
        )
        rows = result.mappings().all()

    return [dict(row) for row in rows]

async def get_watchlist_list_count(user_id: str) -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT COUNT(*)
                FROM watchlist_lists
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )

        return int(result.scalar() or 0)


async def create_watchlist_list(user_id: str, name: str) -> dict[str, Any]:
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ValueError("Tên watchlist không được để trống")

    await ensure_default_watchlist(user_id)

    count = await get_watchlist_list_count(user_id)
    if count >= MAX_WATCHLISTS_PER_USER:
        raise ValueError(f"Mỗi tài khoản chỉ được tạo tối đa {MAX_WATCHLISTS_PER_USER} watchlist")

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                INSERT INTO watchlist_lists (user_id, name, is_default, sort_order)
                VALUES (:user_id, :name, FALSE, :sort_order)
                RETURNING id, user_id, name, is_default, sort_order, created_at, updated_at
                """
            ),
            {
                "user_id": user_id,
                "name": clean_name,
                "sort_order": count,
            },
        )

        row = result.mappings().one()
        await session.commit()

    return dict(row)


async def update_watchlist_list(
    user_id: str,
    list_id: str,
    name: str | None = None,
    is_default: bool | None = None,
) -> dict[str, Any]:
    clean_name = str(name).strip() if name is not None else None

    if name is not None and not clean_name:
        raise ValueError("Tên watchlist không được để trống")

    async with AsyncSessionLocal() as session:
        existing = await session.execute(
            text(
                """
                SELECT id, user_id, name, is_default, sort_order
                FROM watchlist_lists
                WHERE id = :list_id
                  AND user_id = :user_id
                LIMIT 1
                """
            ),
            {"list_id": list_id, "user_id": user_id},
        )
        row = existing.mappings().first()

        if not row:
            raise ValueError("Không tìm thấy watchlist")

        if is_default is True:
            await session.execute(
                text(
                    """
                    UPDATE watchlist_lists
                    SET is_default = FALSE,
                        updated_at = now()
                    WHERE user_id = :user_id
                    """
                ),
                {"user_id": user_id},
            )

        await session.execute(
            text(
                """
                UPDATE watchlist_lists
                SET
                    name = COALESCE(:name, name),
                    is_default = COALESCE(:is_default, is_default),
                    updated_at = now()
                WHERE id = :list_id
                  AND user_id = :user_id
                """
            ),
            {
                "list_id": list_id,
                "user_id": user_id,
                "name": clean_name,
                "is_default": is_default,
            },
        )

        updated = await session.execute(
            text(
                """
                SELECT id, user_id, name, is_default, sort_order, created_at, updated_at
                FROM watchlist_lists
                WHERE id = :list_id
                  AND user_id = :user_id
                LIMIT 1
                """
            ),
            {"list_id": list_id, "user_id": user_id},
        )

        updated_row = updated.mappings().one()
        await session.commit()

    return dict(updated_row)


async def delete_watchlist_list(user_id: str, list_id: str) -> dict[str, Any]:
    await ensure_default_watchlist(user_id)

    async with AsyncSessionLocal() as session:
        count_result = await session.execute(
            text(
                """
                SELECT COUNT(*)
                FROM watchlist_lists
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )
        count = int(count_result.scalar() or 0)

        if count <= 1:
            raise ValueError("Không thể xóa watchlist cuối cùng")

        current_result = await session.execute(
            text(
                """
                SELECT id, name, is_default
                FROM watchlist_lists
                WHERE id = :list_id
                  AND user_id = :user_id
                LIMIT 1
                """
            ),
            {"list_id": list_id, "user_id": user_id},
        )
        current = current_result.mappings().first()

        if not current:
            raise ValueError("Không tìm thấy watchlist")

        was_default = bool(current["is_default"])

        await session.execute(
            text(
                """
                DELETE FROM watchlist_lists
                WHERE id = :list_id
                  AND user_id = :user_id
                """
            ),
            {"list_id": list_id, "user_id": user_id},
        )

        if was_default:
            replacement = await session.execute(
                text(
                    """
                    SELECT id
                    FROM watchlist_lists
                    WHERE user_id = :user_id
                    ORDER BY sort_order ASC, created_at ASC
                    LIMIT 1
                    """
                ),
                {"user_id": user_id},
            )
            replacement_row = replacement.mappings().first()

            if replacement_row:
                await session.execute(
                    text(
                        """
                        UPDATE watchlist_lists
                        SET is_default = TRUE,
                            updated_at = now()
                        WHERE id = :id
                        """
                    ),
                    {"id": replacement_row["id"]},
                )

        await session.commit()

    return {
        "ok": True,
        "deleted_list_id": list_id,
        "deleted_name": current["name"],
    }


async def list_symbols_for_watchlist_list(user_id: str, list_id: str) -> list[str]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT wi.symbol
                FROM watchlist_items wi
                JOIN watchlist_lists wl
                  ON wl.id = wi.list_id
                WHERE wi.list_id = :list_id
                  AND wl.user_id = :user_id
                ORDER BY wi.sort_order ASC, wi.created_at DESC, wi.symbol ASC
                """
            ),
            {"list_id": list_id, "user_id": user_id},
        )

        rows = result.fetchall()

    return [str(row[0]).upper() for row in rows]


async def add_symbol_to_watchlist_list(user_id: str, list_id: str, symbol: str) -> dict[str, Any]:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        raise ValueError("Missing symbol")

    async with AsyncSessionLocal() as session:
        list_result = await session.execute(
            text(
                """
                SELECT id
                FROM watchlist_lists
                WHERE id = :list_id
                  AND user_id = :user_id
                LIMIT 1
                """
            ),
            {"list_id": list_id, "user_id": user_id},
        )

        if not list_result.first():
            raise ValueError("Không tìm thấy watchlist")

        await session.execute(
            text(
                """
                INSERT INTO watchlist_items (list_id, symbol, sort_order)
                VALUES (:list_id, :symbol, 0)
                ON CONFLICT (list_id, symbol) DO NOTHING
                """
            ),
            {"list_id": list_id, "symbol": clean_symbol},
        )

        await session.commit()

    return {
        "ok": True,
        "list_id": list_id,
        "symbol": clean_symbol,
        "in_watchlist": True,
    }


async def remove_symbol_from_watchlist_list(
    user_id: str,
    list_id: str,
    symbol: str,
) -> dict[str, Any]:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        raise ValueError("Missing symbol")

    async with AsyncSessionLocal() as session:
        await session.execute(
            text(
                """
                DELETE FROM watchlist_items wi
                USING watchlist_lists wl
                WHERE wi.list_id = wl.id
                  AND wi.list_id = :list_id
                  AND wl.user_id = :user_id
                  AND wi.symbol = :symbol
                """
            ),
            {
                "list_id": list_id,
                "user_id": user_id,
                "symbol": clean_symbol,
            },
        )

        await session.commit()

    return {
        "ok": True,
        "list_id": list_id,
        "symbol": clean_symbol,
        "in_watchlist": False,
    }