from __future__ import annotations

import argparse
import math
from datetime import date, datetime
from typing import Any

import pandas as pd
from psycopg2.extras import Json

from app.db.postgres_sync import get_postgres_connection


def is_nullish(value: Any) -> bool:
    if value is None:
        return True

    if isinstance(value, float) and math.isnan(value):
        return True

    if pd.isna(value):
        return True

    if isinstance(value, str) and value.strip().lower() in {"", "nan", "none", "null", "nat"}:
        return True

    return False


def clean_value(value: Any) -> Any:
    if is_nullish(value):
        return None

    if isinstance(value, pd.Timestamp):
        return value.isoformat()

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value

    if hasattr(value, "item"):
        try:
            return clean_value(value.item())
        except Exception:
            pass

    return value


def clean_record(record: dict[str, Any]) -> dict[str, Any]:
    return {str(key): clean_value(value) for key, value in record.items()}


def df_to_records(value: Any, limit: int | None = None) -> list[dict[str, Any]]:
    if value is None:
        return []

    if isinstance(value, pd.DataFrame):
        df = value.copy()
        if limit:
            df = df.head(limit)

        records = df.to_dict("records")
        return [clean_record(record) for record in records]

    if isinstance(value, pd.Series):
        return [clean_record(value.to_dict())]

    if isinstance(value, list):
        rows = value[:limit] if limit else value
        out: list[dict[str, Any]] = []

        for item in rows:
            if isinstance(item, dict):
                out.append(clean_record(item))
            else:
                out.append({"value": clean_value(item)})

        return out

    if isinstance(value, dict):
        return [clean_record(value)]

    return []


def first_record(value: Any) -> dict[str, Any]:
    rows = df_to_records(value, limit=1)
    return rows[0] if rows else {}


def text_or_none(value: Any) -> str | None:
    value = clean_value(value)
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def float_or_none(value: Any) -> float | None:
    value = clean_value(value)
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def add_column_if_missing(cur, table: str, column: str, ddl_type: str) -> None:
    cur.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema='public'
          AND table_name=%s
          AND column_name=%s
        """,
        (table, column),
    )

    if cur.fetchone():
        return

    cur.execute(f"ALTER TABLE public.{table} ADD COLUMN {column} {ddl_type}")
    print({"stage": "column_added", "table": table, "column": column, "type": ddl_type})


def ensure_schema() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.company_profile_cache (
                    symbol text PRIMARY KEY,
                    company_name text,
                    industry text,
                    sector text,
                    exchange text,
                    description text,
                    history text,
                    charter_capital double precision,
                    issued_share double precision,
                    source text,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )

            # Tương thích cả schema cũ và schema mới.
            add_column_if_missing(cur, "company_profile_cache", "company_name", "text")
            add_column_if_missing(cur, "company_profile_cache", "industry", "text")
            add_column_if_missing(cur, "company_profile_cache", "sector", "text")
            add_column_if_missing(cur, "company_profile_cache", "exchange", "text")
            add_column_if_missing(cur, "company_profile_cache", "description", "text")
            add_column_if_missing(cur, "company_profile_cache", "history", "text")
            add_column_if_missing(cur, "company_profile_cache", "charter_capital", "double precision")
            add_column_if_missing(cur, "company_profile_cache", "issued_share", "double precision")
            add_column_if_missing(cur, "company_profile_cache", "name", "text")
            add_column_if_missing(cur, "company_profile_cache", "profile", "text")
            add_column_if_missing(cur, "company_profile_cache", "listing_date", "timestamptz")
            add_column_if_missing(cur, "company_profile_cache", "raw", "jsonb")
            add_column_if_missing(cur, "company_profile_cache", "source", "text")
            add_column_if_missing(cur, "company_profile_cache", "updated_at", "timestamptz NOT NULL DEFAULT now()")

            cache_tables = [
                ("company_events_cache", "events"),
                ("company_news_cache", "news"),
                ("company_shareholders_cache", "shareholders"),
                ("company_officers_cache", "officers"),
                ("company_subsidiaries_cache", "subsidiaries"),
            ]

            for table, payload_col in cache_tables:
                cur.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS public.{table} (
                        symbol text PRIMARY KEY,
                        {payload_col} jsonb NOT NULL DEFAULT '[]'::jsonb,
                        source text,
                        updated_at timestamptz NOT NULL DEFAULT now()
                    )
                    """
                )
                add_column_if_missing(cur, table, payload_col, "jsonb NOT NULL DEFAULT '[]'::jsonb")
                add_column_if_missing(cur, table, "source", "text")
                add_column_if_missing(cur, table, "updated_at", "timestamptz NOT NULL DEFAULT now()")

        con.commit()


def load_master_metadata(symbol: str) -> dict[str, Any]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    symbol,
                    company_name,
                    company_short_name,
                    exchange,
                    industry,
                    sector
                FROM company_master
                WHERE UPPER(symbol)=UPPER(%s)
                LIMIT 1
                """,
                (symbol,),
            )
            row = cur.fetchone()

    return dict(row) if row else {}


def sync_symbol(symbol: str) -> dict[str, Any]:
    from vnstock_data import Reference

    clean_symbol = str(symbol or "").strip().upper()
    if not clean_symbol:
        return {"symbol": symbol, "ok": False, "error": "empty_symbol"}

    ref = Reference()
    company = ref.company(clean_symbol)

    errors: list[dict[str, str]] = []
    master = load_master_metadata(clean_symbol)

    profile_raw: dict[str, Any] = {}
    events: list[dict[str, Any]] = []
    news: list[dict[str, Any]] = []
    shareholders: list[dict[str, Any]] = []
    officers: list[dict[str, Any]] = []
    subsidiaries: list[dict[str, Any]] = []

    try:
        profile_raw = first_record(company.info())
    except Exception as exc:
        errors.append({"method": "info", "error": repr(exc)})

    try:
        events = df_to_records(company.events(), limit=100)
    except Exception as exc:
        errors.append({"method": "events", "error": repr(exc)})

    try:
        news = df_to_records(company.news(), limit=100)
    except Exception as exc:
        errors.append({"method": "news", "error": repr(exc)})

    try:
        shareholders = df_to_records(company.shareholders(), limit=100)
    except Exception as exc:
        errors.append({"method": "shareholders", "error": repr(exc)})

    try:
        officers = df_to_records(company.officers(), limit=100)
    except Exception as exc:
        errors.append({"method": "officers", "error": repr(exc)})

    try:
        subsidiaries = df_to_records(company.subsidiaries(), limit=100)
    except Exception as exc:
        errors.append({"method": "subsidiaries", "error": repr(exc)})

    company_name = (
        text_or_none(profile_raw.get("name"))
        or text_or_none(master.get("company_name"))
        or text_or_none(master.get("company_short_name"))
    )

    sector = text_or_none(profile_raw.get("sector")) or text_or_none(master.get("sector"))
    profile_text = text_or_none(profile_raw.get("profile"))

    # Giữ cả description/history để tương thích UI/code cũ nếu đã dùng.
    description = profile_text
    history = None

    listing_date = text_or_none(profile_raw.get("listing_date"))
    issued_share = float_or_none(profile_raw.get("issued_share"))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO company_profile_cache (
                    symbol,
                    company_name,
                    industry,
                    sector,
                    exchange,
                    description,
                    history,
                    charter_capital,
                    issued_share,
                    name,
                    profile,
                    listing_date,
                    raw,
                    source,
                    updated_at
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s,
                    'vnstock_reference',
                    now()
                )
                ON CONFLICT (symbol)
                DO UPDATE SET
                    company_name = EXCLUDED.company_name,
                    industry = EXCLUDED.industry,
                    sector = EXCLUDED.sector,
                    exchange = EXCLUDED.exchange,
                    description = EXCLUDED.description,
                    history = EXCLUDED.history,
                    charter_capital = EXCLUDED.charter_capital,
                    issued_share = EXCLUDED.issued_share,
                    name = EXCLUDED.name,
                    profile = EXCLUDED.profile,
                    listing_date = EXCLUDED.listing_date,
                    raw = EXCLUDED.raw,
                    source = EXCLUDED.source,
                    updated_at = now()
                """,
                (
                    clean_symbol,
                    company_name,
                    text_or_none(master.get("industry")),
                    sector,
                    text_or_none(master.get("exchange")),
                    description,
                    history,
                    None,
                    issued_share,
                    company_name,
                    profile_text,
                    listing_date,
                    Json(profile_raw),
                ),
            )

            cur.execute(
                """
                INSERT INTO company_events_cache(symbol, events, source, updated_at)
                VALUES (%s, %s, 'vnstock_reference', now())
                ON CONFLICT (symbol)
                DO UPDATE SET events=EXCLUDED.events, source=EXCLUDED.source, updated_at=now()
                """,
                (clean_symbol, Json(events)),
            )

            cur.execute(
                """
                INSERT INTO company_news_cache(symbol, news, source, updated_at)
                VALUES (%s, %s, 'vnstock_reference', now())
                ON CONFLICT (symbol)
                DO UPDATE SET news=EXCLUDED.news, source=EXCLUDED.source, updated_at=now()
                """,
                (clean_symbol, Json(news)),
            )

            cur.execute(
                """
                INSERT INTO company_shareholders_cache(symbol, shareholders, source, updated_at)
                VALUES (%s, %s, 'vnstock_reference', now())
                ON CONFLICT (symbol)
                DO UPDATE SET shareholders=EXCLUDED.shareholders, source=EXCLUDED.source, updated_at=now()
                """,
                (clean_symbol, Json(shareholders)),
            )

            cur.execute(
                """
                INSERT INTO company_officers_cache(symbol, officers, source, updated_at)
                VALUES (%s, %s, 'vnstock_reference', now())
                ON CONFLICT (symbol)
                DO UPDATE SET officers=EXCLUDED.officers, source=EXCLUDED.source, updated_at=now()
                """,
                (clean_symbol, Json(officers)),
            )

            cur.execute(
                """
                INSERT INTO company_subsidiaries_cache(symbol, subsidiaries, source, updated_at)
                VALUES (%s, %s, 'vnstock_reference', now())
                ON CONFLICT (symbol)
                DO UPDATE SET subsidiaries=EXCLUDED.subsidiaries, source=EXCLUDED.source, updated_at=now()
                """,
                (clean_symbol, Json(subsidiaries)),
            )

        con.commit()

    return {
        "symbol": clean_symbol,
        "ok": True,
        "profile": bool(profile_raw),
        "events": len(events),
        "news": len(news),
        "shareholders": len(shareholders),
        "officers": len(officers),
        "subsidiaries": len(subsidiaries),
        "errors": errors,
    }


def audit_symbols(symbols: list[str]) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            print("\n=== PROFILE CACHE ===")
            cur.execute(
                """
                SELECT
                    symbol,
                    company_name,
                    name,
                    exchange,
                    industry,
                    sector,
                    LEFT(COALESCE(profile, description), 160) AS profile_head,
                    listing_date,
                    issued_share,
                    source,
                    updated_at
                FROM company_profile_cache
                WHERE symbol = ANY(%s)
                ORDER BY symbol
                """,
                (symbols,),
            )

            for row in cur.fetchall():
                print(dict(row))

            print("\n=== DETAIL CACHE COUNTS ===")
            for table, col in [
                ("company_events_cache", "events"),
                ("company_news_cache", "news"),
                ("company_shareholders_cache", "shareholders"),
                ("company_officers_cache", "officers"),
                ("company_subsidiaries_cache", "subsidiaries"),
            ]:
                cur.execute(
                    f"""
                    SELECT symbol, jsonb_array_length({col}) AS rows, source, updated_at
                    FROM {table}
                    WHERE symbol = ANY(%s)
                    ORDER BY symbol
                    """,
                    (symbols,),
                )
                print(f"\n{table}")
                for row in cur.fetchall():
                    print(dict(row))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="FPT,HPG,VCB")
    args = parser.parse_args()

    ensure_schema()

    symbols = [item.strip().upper() for item in args.symbols.split(",") if item.strip()]

    for symbol in symbols:
        print(sync_symbol(symbol))

    audit_symbols(symbols)


if __name__ == "__main__":
    main()
