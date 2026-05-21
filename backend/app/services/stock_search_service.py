from __future__ import annotations

from typing import Any

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal


INDEX_ITEMS = [
    {
        "symbol": "VNINDEX",
        "company_name": "VN-Index",
        "name": "VN-Index",
        "industry": "Chỉ số thị trường",
        "sector": "Index",
        "exchange": "HOSE",
        "asset_type": "index",
    },
    {
        "symbol": "VN30",
        "company_name": "VN30-Index",
        "name": "VN30-Index",
        "industry": "Chỉ số thị trường",
        "sector": "Index",
        "exchange": "HOSE",
        "asset_type": "index",
    },
    {
        "symbol": "HNXINDEX",
        "company_name": "HNX-Index",
        "name": "HNX-Index",
        "industry": "Chỉ số thị trường",
        "sector": "Index",
        "exchange": "HNX",
        "asset_type": "index",
        "aliases": ["HNX"],
    },
    {
        "symbol": "UPCOMINDEX",
        "company_name": "UPCoM-Index",
        "name": "UPCoM-Index",
        "industry": "Chỉ số thị trường",
        "sector": "Index",
        "exchange": "UPCOM",
        "asset_type": "index",
        "aliases": ["UPCOM"],
    },
]

FUTURE_ITEMS = [
    {
        "symbol": "VN30F1M",
        "company_name": "Hợp đồng tương lai VN30 tháng gần nhất",
        "name": "Hợp đồng tương lai VN30 tháng gần nhất",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["VN30F", "VN30F1", "41I1G5000", "PHÁI SINH"],
    },
    {
        "symbol": "VN30F2M",
        "company_name": "Hợp đồng tương lai VN30 tháng kế tiếp",
        "name": "Hợp đồng tương lai VN30 tháng kế tiếp",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["VN30F", "VN30F2", "41I1G6000", "PHÁI SINH"],
    },
    {
        "symbol": "41I1G5000",
        "company_name": "Hợp đồng tương lai 41I1G5000",
        "name": "Hợp đồng tương lai 41I1G5000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["VN30F1M", "VN30F", "PHÁI SINH"],
    },
    {
        "symbol": "41I1G6000",
        "company_name": "Hợp đồng tương lai 41I1G6000",
        "name": "Hợp đồng tương lai 41I1G6000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["VN30F2M", "VN30F", "PHÁI SINH"],
    },
    {
        "symbol": "41I1G9000",
        "company_name": "Hợp đồng tương lai 41I1G9000",
        "name": "Hợp đồng tương lai 41I1G9000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["VN30F", "PHÁI SINH"],
    },
    {
        "symbol": "41I1GC000",
        "company_name": "Hợp đồng tương lai 41I1GC000",
        "name": "Hợp đồng tương lai 41I1GC000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["VN30F", "PHÁI SINH"],
    },
    {
        "symbol": "41I2G5000",
        "company_name": "Hợp đồng tương lai 41I2G5000",
        "name": "Hợp đồng tương lai 41I2G5000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["PHÁI SINH"],
    },
    {
        "symbol": "41I2G6000",
        "company_name": "Hợp đồng tương lai 41I2G6000",
        "name": "Hợp đồng tương lai 41I2G6000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["PHÁI SINH"],
    },
    {
        "symbol": "41I2G9000",
        "company_name": "Hợp đồng tương lai 41I2G9000",
        "name": "Hợp đồng tương lai 41I2G9000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["PHÁI SINH"],
    },
    {
        "symbol": "41I2GC000",
        "company_name": "Hợp đồng tương lai 41I2GC000",
        "name": "Hợp đồng tương lai 41I2GC000",
        "industry": "Phái sinh",
        "sector": "Derivative",
        "exchange": "HNX",
        "asset_type": "future",
        "aliases": ["PHÁI SINH"],
    },
]


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text_value = str(value).strip()
    return text_value or None


def _normalize_query(value: str | None) -> str:
    return str(value or "").strip().upper()


def _normalize_symbol(symbol: str | None) -> str:
    upper = _normalize_query(symbol)

    if upper == "HNX":
        return "HNXINDEX"

    if upper == "UPCOM":
        return "UPCOMINDEX"

    if upper == "VN30INDEX":
        return "VN30"

    return upper


def _search_blob(item: dict) -> str:
    aliases = item.get("aliases") or []
    values = [
        item.get("symbol"),
        item.get("company_name"),
        item.get("name"),
        item.get("industry"),
        item.get("sector"),
        item.get("exchange"),
        *aliases,
    ]
    return " ".join(str(value or "") for value in values).upper()


def _match_special_items(keyword: str) -> list[dict]:
    query = _normalize_query(keyword)

    if not query:
        return []

    normalized_query = _normalize_symbol(query)
    out: list[dict] = []

    for raw_item in INDEX_ITEMS + FUTURE_ITEMS:
        item = {k: v for k, v in raw_item.items() if k != "aliases"}
        symbol = str(item.get("symbol") or "").upper()

        if normalized_query == symbol or query in _search_blob(raw_item):
            out.append(item)

    # Cho phép người dùng nhập trực tiếp mã phái sinh dạng VN30Fxxxx.
    if query.startswith("VN30F") and not any(x["symbol"] == query for x in out):
        out.insert(
            0,
            {
                "symbol": query,
                "company_name": f"Hợp đồng tương lai {query}",
                "name": f"Hợp đồng tương lai {query}",
                "industry": "Phái sinh",
                "sector": "Derivative",
                "exchange": "HNX",
                "asset_type": "future",
            },
        )

    return out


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

    special_items = _match_special_items(keyword)
    remaining_limit = max(safe_limit - len(special_items), 1)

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
                    OR exchange ILIKE :like_keyword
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
                "limit": remaining_limit,
            },
        )

        rows = result.mappings().all()

    stock_items = []

    for row in rows:
        stock_items.append(
            {
                "symbol": _safe_text(row.get("symbol")),
                "company_name": _safe_text(row.get("company_name")),
                "name": _safe_text(row.get("company_name")),
                "industry": _safe_text(row.get("industry")),
                "sector": _safe_text(row.get("sector")),
                "exchange": _safe_text(row.get("exchange")),
                "asset_type": "stock",
            }
        )

    merged: list[dict] = []
    seen_symbols: set[str] = set()

    for item in [*special_items, *stock_items]:
        symbol = _safe_text(item.get("symbol"))
        if not symbol:
            continue

        normalized_symbol = _normalize_symbol(symbol)
        if normalized_symbol in seen_symbols:
            continue

        seen_symbols.add(normalized_symbol)
        merged.append(
            {
                **item,
                "symbol": normalized_symbol,
            }
        )

        if len(merged) >= safe_limit:
            break

    return {
        "query": keyword,
        "items": merged,
        "total": len(merged),
    }