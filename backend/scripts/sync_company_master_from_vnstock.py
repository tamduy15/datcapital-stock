from __future__ import annotations

import asyncio
from typing import Any

import pandas as pd
from vnstock_data import Listing

from app.db.repos.company_master_repo import upsert_company_master_rows


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    text = str(value).strip()
    return text or None


def _pick(row: dict, names: list[str]) -> Any:
    for name in names:
        if name in row and row.get(name) is not None:
            return row.get(name)
    return None


def _build_rows_from_symbols_by_industries(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty:
        return []

    rows: list[dict] = []

    if "symbol" not in df.columns:
        print("Missing symbol column")
        return []

    for symbol, group in df.groupby("symbol"):
        clean_symbol = _safe_text(symbol)
        if not clean_symbol:
            continue

        records = group.to_dict("records")

        company_name = None
        exchange = None

        for record in records:
            company_name = company_name or _safe_text(
                _pick(record, ["organ_name", "company_name", "name", "short_name"])
            )
            exchange = exchange or _safe_text(
                _pick(record, ["exchange", "floor", "comGroupCode", "stock_exchange"])
            )

        industry = None
        sector = None

        if "icb_level" in group.columns and "icb_name" in group.columns:
            level4 = group[group["icb_level"] == 4]
            level3 = group[group["icb_level"] == 3]
            level2 = group[group["icb_level"] == 2]
            level1 = group[group["icb_level"] == 1]

            if not level4.empty:
                industry = _safe_text(level4.iloc[0].get("icb_name"))
            elif not level3.empty:
                industry = _safe_text(level3.iloc[0].get("icb_name"))

            if not level2.empty:
                sector = _safe_text(level2.iloc[0].get("icb_name"))
            elif not level1.empty:
                sector = _safe_text(level1.iloc[0].get("icb_name"))

        if not industry:
            for record in records:
                industry = _safe_text(
                    _pick(record, ["industry", "industry_name", "icb_name"])
                )
                if industry:
                    break

        rows.append(
            {
                "symbol": clean_symbol.upper(),
                "company_name": company_name,
                "industry": industry,
                "sector": sector,
                "exchange": exchange,
                "source": "vnstock_listing_vci",
            }
        )

    return rows


async def main() -> None:
    df = Listing(source="vci").symbols_by_industries()
    rows = _build_rows_from_symbols_by_industries(df)

    imported = await upsert_company_master_rows(rows)

    print(f"Built rows: {len(rows)}")
    print(f"Imported rows: {imported}")


if __name__ == "__main__":
    asyncio.run(main())
