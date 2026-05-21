from __future__ import annotations
from app.utils.exchange import normalize_exchange
import argparse
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from psycopg2 import sql
from vnstock_data import Reference

from app.db.postgres_sync import get_postgres_connection
from app.services.stock_detail_service import _load_listing_company_meta


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    if not text or text.lower() in {"none", "nan", "null"}:
        return None

    return text


def _pick(row: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in row and row.get(key) is not None:
            value = row.get(key)
            if _safe_text(value):
                return value
    return None


def _first_record(df: Any) -> dict[str, Any]:
    if df is None:
        return {}

    if isinstance(df, pd.DataFrame):
        if df.empty:
            return {}
        return dict(df.iloc[0].to_dict())

    return {}


def _row_get(row: Any, key: str, index: int = 0) -> Any:
    if isinstance(row, dict):
        return row.get(key)

    try:
        return row[index]
    except Exception:
        return None


def _table_columns(table: str) -> set[str]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema='public' AND table_name=%s
                """,
                (table,),
            )

            output: set[str] = set()
            for row in cur.fetchall():
                value = _row_get(row, "column_name", 0)
                if value:
                    output.add(str(value))
            return output


def _load_reference_company_info(symbol: str) -> dict[str, Any]:
    try:
        ref = Reference()
        company = ref.company(symbol=symbol)
        info_df = company.info()
        return _first_record(info_df)
    except Exception as exc:
        print({"symbol": symbol, "reference_company_info_error": repr(exc)})
        return {}


def _normalize_company_meta(symbol: str, listing_meta: dict[str, Any], info_row: dict[str, Any]) -> dict[str, Any]:
    company_name = (
        _safe_text(_pick(info_row, "company_name", "organ_name", "short_name", "name"))
        or _safe_text(_pick(listing_meta, "company_name", "organ_name", "short_name", "name"))
        or symbol
    )

    industry = (
        _safe_text(_pick(info_row, "industry", "icb_name4", "icb_name3", "icb_name2", "business_line"))
        or _safe_text(_pick(listing_meta, "industry", "icb_name4", "icb_name3", "icb_name2", "business_line"))
    )

    exchange = normalize_exchange(
        _safe_text(_pick(info_row, "exchange", "listed_exchange", "comgroup_code"))
        or _safe_text(_pick(listing_meta, "exchange", "listed_exchange", "comgroup_code"))
    )

    return {
        "symbol": symbol,
        "company_name": company_name,
        "industry": industry,
        "exchange": exchange,
        "updated_at": datetime.now(timezone.utc),
        "created_at": datetime.now(timezone.utc),
    }


def _upsert_company_master(rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0

    table = "company_master"
    columns = _table_columns(table)

    allowed = [
        "symbol",
        "company_name",
        "industry",
        "exchange",
        "updated_at",
        "created_at",
    ]
    insert_columns = [c for c in allowed if c in columns]

    if "symbol" not in insert_columns:
        raise RuntimeError("company_master missing symbol column")

    symbols = [row["symbol"] for row in rows]

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                sql.SQL("DELETE FROM {} WHERE UPPER(symbol) = ANY(%s)").format(
                    sql.Identifier(table)
                ),
                ([s.upper() for s in symbols],),
            )

            insert_sql = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier(table),
                sql.SQL(", ").join(map(sql.Identifier, insert_columns)),
                sql.SQL(", ").join(sql.Placeholder(c) for c in insert_columns),
            )

            for row in rows:
                cur.execute(insert_sql, {k: row.get(k) for k in insert_columns})

        con.commit()

    return len(rows)


def _patch_screener_snapshot(rows: list[dict[str, Any]], mode: str, timeframe: str) -> int:
    if not rows:
        return 0

    updated = 0

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for row in rows:
                cur.execute(
                    """
                    UPDATE screener_snapshot_latest
                    SET
                        company_name = COALESCE(%(company_name)s, company_name),
                        industry = COALESCE(%(industry)s, industry),
                        exchange = COALESCE(%(exchange)s, exchange),
                        updated_at = now()
                    WHERE UPPER(symbol) = UPPER(%(symbol)s)
                      AND UPPER(COALESCE(mode, '')) = UPPER(%(mode)s)
                      AND UPPER(COALESCE(timeframe, '')) = UPPER(%(timeframe)s)
                    """,
                    {
                        "symbol": row["symbol"],
                        "company_name": row.get("company_name"),
                        "industry": row.get("industry"),
                        "exchange": row.get("exchange"),
                        "mode": mode,
                        "timeframe": timeframe,
                    },
                )
                updated += cur.rowcount or 0

        con.commit()

    return updated


def _parse_symbols(value: str) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    for raw in str(value or "").split(","):
        symbol = raw.strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        output.append(symbol)

    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", required=True)
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--timeframe", default="D")
    args = parser.parse_args()

    symbols = _parse_symbols(args.symbols)

    print({"stage": "load_listing_meta"})
    listing_map = _load_listing_company_meta()
    listing_map = {str(k).upper(): v for k, v in listing_map.items()}

    rows: list[dict[str, Any]] = []

    for symbol in symbols:
        listing_meta = listing_map.get(symbol) or {}
        info_row = _load_reference_company_info(symbol)

        meta = _normalize_company_meta(symbol, listing_meta, info_row)
        rows.append(meta)

        print(
            {
                "symbol": symbol,
                "company_name": meta.get("company_name"),
                "industry": meta.get("industry"),
                "exchange": meta.get("exchange"),
            }
        )

    company_rows = _upsert_company_master(rows)
    screener_rows = _patch_screener_snapshot(rows, mode=args.mode, timeframe=args.timeframe)

    print(
        {
            "ok": True,
            "company_master_rows": company_rows,
            "screener_snapshot_updated": screener_rows,
            "mode": args.mode,
            "timeframe": args.timeframe,
        }
    )


if __name__ == "__main__":
    main()
