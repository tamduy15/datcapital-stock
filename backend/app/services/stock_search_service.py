from __future__ import annotations

from typing import Any

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text_value = str(value).strip()
    return text_value or None


async def search_stocks(query: str, limit: int = 10) -> dict:
    keyword = str(query or "").strip()

    if not keyword:
        return {
            "query": keyword,
            "items": [],
            "total": 0,
        }

    safe_limit = max(1, min(int(limit or 10), 50))
    like_keyword = f"%{keyword}%"

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT
                    symbol,
                    company_name,
                    industry,
                    sector,
                    exchange
                FROM company_master
                WHERE
                    symbol ILIKE :like_keyword
                    OR company_name ILIKE :like_keyword
                    OR industry ILIKE :like_keyword
                    OR sector ILIKE :like_keyword
                ORDER BY
                    CASE
                        WHEN upper(symbol) = upper(:keyword) THEN 0
                        WHEN symbol ILIKE :prefix_keyword THEN 1
                        WHEN company_name ILIKE :like_keyword THEN 2
                        ELSE 3
                    END,
                    symbol ASC
                LIMIT :limit
                """
            ),
            {
                "keyword": keyword,
                "like_keyword": like_keyword,
                "prefix_keyword": f"{keyword}%",
                "limit": safe_limit,
            },
        )

        rows = result.mappings().all()

    items = []

    for row in rows:
        items.append(
            {
                "symbol": _safe_text(row.get("symbol")),
                "company_name": _safe_text(row.get("company_name")),
                "name": _safe_text(row.get("company_name")),
                "industry": _safe_text(row.get("industry")),
                "sector": _safe_text(row.get("sector")),
                "exchange": _safe_text(row.get("exchange")),
            }
        )

    return {
        "query": keyword,
        "items": items,
        "total": len(items),
    }