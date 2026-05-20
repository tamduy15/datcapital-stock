from __future__ import annotations

from typing import Any

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal


def _normalize_symbol(symbol: str) -> str:
    return str(symbol or "").strip().upper()


async def get_many_company_master(symbols: list[str]) -> dict[str, dict[str, Any]]:
    cleaned: list[str] = []

    for symbol in symbols:
        clean = _normalize_symbol(symbol)
        if clean and clean not in cleaned:
            cleaned.append(clean)

    if not cleaned:
        return {}

    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT
                    symbol,
                    company_name,
                    industry,
                    sector,
                    exchange,
                    source,
                    updated_at
                FROM company_master
                WHERE symbol = ANY(:symbols)
                """
            ),
            {"symbols": cleaned},
        )

        rows = result.mappings().all()

    return {str(row["symbol"]).upper(): dict(row) for row in rows}


async def upsert_company_master_rows(rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0

    imported = 0

    async with AsyncSessionLocal() as session:
        for row in rows:
            symbol = _normalize_symbol(row.get("symbol"))
            if not symbol:
                continue

            await session.execute(
                text(
                    """
                    INSERT INTO company_master (
                        symbol,
                        company_name,
                        industry,
                        sector,
                        exchange,
                        source,
                        updated_at
                    )
                    VALUES (
                        :symbol,
                        :company_name,
                        :industry,
                        :sector,
                        :exchange,
                        :source,
                        now()
                    )
                    ON CONFLICT (symbol) DO UPDATE SET
                        company_name = EXCLUDED.company_name,
                        industry = EXCLUDED.industry,
                        sector = EXCLUDED.sector,
                        exchange = EXCLUDED.exchange,
                        source = EXCLUDED.source,
                        updated_at = now()
                    """
                ),
                {
                    "symbol": symbol,
                    "company_name": row.get("company_name"),
                    "industry": row.get("industry"),
                    "sector": row.get("sector"),
                    "exchange": row.get("exchange"),
                    "source": row.get("source") or "unknown",
                },
            )
            imported += 1

        await session.commit()

    return imported

async def list_company_master_symbols(
    exchanges: list[str] | None = None,
    limit: int | None = None,
) -> list[str]:
    filters = ["symbol IS NOT NULL", "TRIM(symbol) <> ''"]
    params: dict[str, object] = {}

    if exchanges:
        filters.append("exchange = ANY(:exchanges)")
        params["exchanges"] = [str(item).upper().strip() for item in exchanges]

    limit_sql = ""
    if limit:
        limit_sql = " LIMIT :limit"
        params["limit"] = int(limit)

    sql = f"""
        SELECT symbol
        FROM company_master
        WHERE {" AND ".join(filters)}
        ORDER BY symbol ASC
        {limit_sql}
    """

    async with AsyncSessionLocal() as session:
        result = await session.execute(text(sql), params)
        rows = result.fetchall()

    return [str(row[0]).upper().strip() for row in rows if row[0]]