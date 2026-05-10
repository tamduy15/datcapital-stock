from __future__ import annotations

import argparse
from datetime import datetime, UTC
from typing import Any

import pandas as pd
from vnstock import Company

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


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    try:
        return float(value)
    except Exception:
        return None


def _first_non_null(row: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        if key in row and row[key] is not None:
            value = row[key]
            try:
                if pd.isna(value):
                    continue
            except Exception:
                pass
            return value
    return None


def _read_reference_universe(limit: int | None = None, exchange: str | None = None) -> list[dict[str, Any]]:
    sql = """
    SELECT
      symbol,
      company_name,
      exchange,
      industry,
      sector
    FROM company_reference_cache
    WHERE symbol IS NOT NULL
      AND TRIM(symbol) <> ''
    """
    params: list[Any] = []

    if exchange:
        sql += " AND UPPER(exchange) = ?"
        params.append(exchange.strip().upper())

    sql += " ORDER BY symbol"

    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)

    with get_duckdb_connection() as con:
        rows = con.execute(sql, params).fetchall()

    return [
        {
            "symbol": str(row[0]).strip().upper(),
            "company_name": row[1],
            "exchange": row[2],
            "industry": row[3],
            "sector": row[4],
        }
        for row in rows
        if row and row[0]
    ]


def _normalize_overview_df(df: pd.DataFrame | None) -> dict[str, Any]:
    if df is None or df.empty:
        return {}

    row = df.iloc[0].to_dict()

    company_name = _safe_text(
        _first_non_null(
            row,
            [
                "company_name",
                "companyName",
                "organ_name",
                "name",
                "short_name",
            ],
        )
    )

    exchange = _safe_text(
        _first_non_null(
            row,
            [
                "exchange",
                "listed_exchange",
            ],
        )
    )

    description = _safe_text(
        _first_non_null(
            row,
            [
                "business_model",
                "description",
                "company_profile",
                "profile",
                "summary",
            ],
        )
    )

    history = _safe_text(
        _first_non_null(
            row,
            [
                "history",
                "company_history",
                "development_history",
            ],
        )
    )

    charter_capital = _safe_float(
        _first_non_null(
            row,
            [
                "charter_capital",
                "charterCapital",
                "von_dieu_le",
            ],
        )
    )

    issued_share = _safe_float(
        _first_non_null(
            row,
            [
                "listed_volume",
                "shares_outstanding",
                "issued_share",
                "outstanding_share",
            ],
        )
    )

    return {
        "company_name": company_name,
        "exchange": exchange,
        "description": description,
        "history": history,
        "charter_capital": charter_capital,
        "issued_share": issued_share,
    }


def _fetch_company_overview(symbol: str) -> tuple[dict[str, Any] | None, str | None]:
    sources = ["KBS", "VCI"]

    for source in sources:
        try:
            company = Company(symbol=symbol, source=source)
            df = company.overview()
            normalized = _normalize_overview_df(df)
            if normalized:
                return normalized, source
        except Exception as exc:
            print(f"[warn] {symbol} source={source} failed: {exc}")

    return None, None


def _upsert_company_profile_rows(rows: list[tuple]) -> None:
    if not rows:
        return

    sql = """
    INSERT OR REPLACE INTO company_profile_cache (
      symbol,
      company_name,
      industry,
      sector,
      exchange,
      description,
      history,
      charter_capital,
      issued_share,
      source,
      updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    with get_duckdb_connection() as con:
        con.executemany(sql, rows)
        con.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--exchange", type=str, default=None)
    args = parser.parse_args()

    universe = _read_reference_universe(limit=args.limit, exchange=args.exchange)

    rows_to_upsert: list[tuple] = []
    success = 0
    failed = 0
    skipped = 0

    for item in universe:
        symbol = item["symbol"]

        try:
            enriched, source = _fetch_company_overview(symbol)

            if not enriched:
                skipped += 1
                print(f"[skip] {symbol}: no valid overview data")
                continue

            company_name = enriched.get("company_name") or item.get("company_name")
            exchange = enriched.get("exchange") or item.get("exchange")
            industry = item.get("industry")
            sector = item.get("sector")

            description = enriched.get("description")
            history = enriched.get("history")
            charter_capital = enriched.get("charter_capital")
            issued_share = enriched.get("issued_share")

            # Nếu overview quá nghèo nàn thì bỏ qua, giữ dữ liệu cũ
            if (
                description is None
                and history is None
                and charter_capital is None
                and issued_share is None
            ):
                skipped += 1
                print(f"[skip] {symbol}: overview insufficient")
                continue

            rows_to_upsert.append(
                (
                    symbol,
                    company_name,
                    industry,
                    sector,
                    exchange,
                    description,
                    history,
                    charter_capital,
                    issued_share,
                    f"vnstock_company_overview_{source.lower()}",
                    datetime.now(UTC),
                )
            )
            success += 1
            print(f"[ok] {symbol} source={source}")

        except Exception as exc:
            failed += 1
            # API lỗi thì giữ nguyên cache cũ
            print(f"[fail] {symbol}: {exc}")

    _upsert_company_profile_rows(rows_to_upsert)

    print(
        {
            "ok": True,
            "universe": len(universe),
            "upserted": len(rows_to_upsert),
            "success": success,
            "failed": failed,
            "skipped": skipped,
        }
    )


if __name__ == "__main__":
    main()