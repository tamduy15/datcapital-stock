from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.duckdb import get_duckdb_connection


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


def search_stocks(query: str, limit: int = 8) -> list[dict]:
    q = (query or "").strip().upper()
    if not q:
        return []

    like_prefix = f"{q}%"
    like_any = f"%{q}%"

    sql = """
    WITH base AS (
      SELECT DISTINCT
        COALESCE(cr.symbol, s.symbol) AS symbol,
        COALESCE(cp.company_name, cr.company_name, s.company_name) AS company_name,
        COALESCE(cp.industry, cr.industry, s.industry) AS industry,
        COALESCE(cp.exchange, cr.exchange, s.exchange) AS exchange
      FROM screener_snapshot_latest s
      FULL OUTER JOIN company_reference_cache cr
        ON cr.symbol = s.symbol
      LEFT JOIN company_profile_cache cp
        ON cp.symbol = COALESCE(cr.symbol, s.symbol)
    )
    SELECT
      symbol,
      company_name,
      industry,
      exchange
    FROM base
    WHERE
      UPPER(COALESCE(symbol, '')) LIKE ?
      OR UPPER(COALESCE(company_name, '')) LIKE ?
      OR UPPER(COALESCE(industry, '')) LIKE ?
    ORDER BY
      CASE
        WHEN UPPER(COALESCE(symbol, '')) = ? THEN 0
        WHEN UPPER(COALESCE(symbol, '')) LIKE ? THEN 1
        WHEN UPPER(COALESCE(company_name, '')) LIKE ? THEN 2
        ELSE 3
      END,
      symbol ASC
    LIMIT ?
    """

    with get_duckdb_connection() as con:
        df = con.execute(
            sql,
            [
                like_prefix,
                like_any,
                like_any,
                q,
                like_prefix,
                like_prefix,
                limit,
            ],
        ).df()

    items: list[dict] = []
    for _, row in df.iterrows():
        items.append(
            {
                "symbol": _safe_text(row.get("symbol")),
                "company_name": _safe_text(row.get("company_name")),
                "industry": _safe_text(row.get("industry")),
                "exchange": _safe_text(row.get("exchange")),
            }
        )

    return items