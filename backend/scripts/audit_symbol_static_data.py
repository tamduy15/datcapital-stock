from __future__ import annotations

import argparse
import json
from typing import Any

import pandas as pd

from app.db.postgres_sync import get_postgres_connection


def safe_json(value: Any) -> Any:
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()

    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            pass

    return value


def print_title(title: str) -> None:
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def print_rows(rows: list[dict[str, Any]]) -> None:
    if not rows:
        print("NO ROWS")
        return

    for row in rows:
        print(json.dumps(row, ensure_ascii=False, indent=2, default=safe_json))


def print_df(name: str, df: Any, max_rows: int = 5) -> None:
    print_title(name)
    print("type:", type(df))

    if isinstance(df, pd.DataFrame):
        print("shape:", df.shape)
        print("columns:", list(df.columns))
        if not df.empty:
            print(df.head(max_rows).to_string())
        return

    if isinstance(df, pd.Series):
        print(df.to_string())
        return

    try:
        print(json.dumps(df, ensure_ascii=False, indent=2, default=safe_json)[:5000])
    except Exception:
        print(repr(df)[:5000])


def db_audit(symbol: str) -> None:
    print_title(f"DB AUDIT: {symbol}")

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("SELECT current_database() AS db")
            print_rows([dict(cur.fetchone())])

            print_title("company_master row")
            cur.execute(
                """
                SELECT *
                FROM company_master
                WHERE UPPER(symbol)=UPPER(%s)
                LIMIT 1
                """,
                (symbol,),
            )
            rows = [dict(row) for row in cur.fetchall()]
            print_rows(rows)

            print_title("screener_snapshot_latest rows")
            cur.execute(
                """
                SELECT
                    symbol,
                    mode,
                    timeframe,
                    company_name,
                    exchange,
                    industry,
                    price,
                    reference_price,
                    change_value,
                    change_pct,
                    volume,
                    signal,
                    signal_code,
                    signal_side,
                    holding,
                    last_signal_time,
                    signal_snapshot_time,
                    technical_snapshot_time,
                    snapshot_time,
                    updated_at
                FROM screener_snapshot_latest
                WHERE UPPER(symbol)=UPPER(%s)
                ORDER BY mode, timeframe
                """,
                (symbol,),
            )
            rows = [dict(row) for row in cur.fetchall()]
            print_rows(rows)

            print_title("joined company + screener metadata")
            cur.execute(
                """
                SELECT
                    s.symbol,
                    s.mode,
                    s.timeframe,
                    s.company_name AS screener_company_name,
                    cm.company_name AS master_company_name,
                    COALESCE(s.company_name, cm.company_name) AS joined_company_name,

                    s.exchange AS screener_exchange,
                    cm.exchange AS master_exchange,
                    COALESCE(s.exchange, cm.exchange) AS joined_exchange,

                    s.industry AS screener_industry,
                    cm.industry AS master_industry,
                    COALESCE(s.industry, cm.industry) AS joined_industry
                FROM screener_snapshot_latest s
                LEFT JOIN company_master cm
                  ON UPPER(cm.symbol)=UPPER(s.symbol)
                WHERE UPPER(s.symbol)=UPPER(%s)
                ORDER BY s.mode, s.timeframe
                """,
                (symbol,),
            )
            rows = [dict(row) for row in cur.fetchall()]
            print_rows(rows)

            print_title("company_master columns")
            cur.execute(
                """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema='public'
                  AND table_name='company_master'
                ORDER BY ordinal_position
                """
            )
            print_rows([dict(row) for row in cur.fetchall()])

            print_title("screener_snapshot_latest metadata coverage")
            cur.execute(
                """
                SELECT
                    COUNT(*) AS rows,
                    COUNT(company_name) AS company_name_non_null,
                    COUNT(exchange) AS exchange_non_null,
                    COUNT(industry) AS industry_non_null
                FROM screener_snapshot_latest
                WHERE UPPER(mode)='MID'
                  AND UPPER(timeframe)='D'
                """
            )
            print_rows([dict(cur.fetchone())])

            print_title("company_master metadata coverage")
            cur.execute(
                """
                SELECT
                    COUNT(*) AS rows,
                    COUNT(company_name) AS company_name_non_null,
                    COUNT(exchange) AS exchange_non_null,
                    COUNT(industry) AS industry_non_null
                FROM company_master
                """
            )
            print_rows([dict(cur.fetchone())])

            print_title("exchange distribution joined")
            cur.execute(
                """
                SELECT COALESCE(s.exchange, cm.exchange) AS exchange, COUNT(*) AS count
                FROM screener_snapshot_latest s
                LEFT JOIN company_master cm ON UPPER(cm.symbol)=UPPER(s.symbol)
                WHERE UPPER(s.mode)='MID'
                  AND UPPER(s.timeframe)='D'
                GROUP BY COALESCE(s.exchange, cm.exchange)
                ORDER BY count DESC
                """
            )
            print_rows([dict(row) for row in cur.fetchall()])


def vnstock_reference_audit(symbol: str) -> None:
    print_title(f"VNSTOCK REFERENCE AUDIT: {symbol}")

    from vnstock_data import Reference

    ref = Reference()

    # Equity list
    try:
        data = ref.equity.list()
        print_df("ref.equity.list()", data)
    except Exception as exc:
        print_title("ref.equity.list() ERROR")
        print(repr(exc))

    # list_by_exchange no args
    try:
        data = ref.equity.list_by_exchange()
        print_df("ref.equity.list_by_exchange()", data)
    except Exception as exc:
        print_title("ref.equity.list_by_exchange() ERROR")
        print(repr(exc))

    # list_by_industry no args
    try:
        data = ref.equity.list_by_industry()
        print_df("ref.equity.list_by_industry()", data)
    except Exception as exc:
        print_title("ref.equity.list_by_industry() ERROR")
        print(repr(exc))

    # industry sectors
    try:
        data = ref.industry.sectors()
        print_df("ref.industry.sectors()", data)
    except Exception as exc:
        print_title("ref.industry.sectors() ERROR")
        print(repr(exc))

    # industry list
    try:
        data = ref.industry.list()
        print_df("ref.industry.list()", data)
    except Exception as exc:
        print_title("ref.industry.list() ERROR")
        print(repr(exc))

    # company info
    company = None
    try:
        company = ref.company(symbol)
        data = company.info()
        print_df(f"ref.company({symbol}).info()", data)
    except Exception as exc:
        print_title(f"ref.company({symbol}).info() ERROR")
        print(repr(exc))

    if company is not None:
        for method_name in ["events", "news", "shareholders", "officers", "subsidiaries", "margin_ratio"]:
            try:
                method = getattr(company, method_name)
                data = method()
                print_df(f"ref.company({symbol}).{method_name}()", data)
            except Exception as exc:
                print_title(f"ref.company({symbol}).{method_name}() ERROR")
                print(repr(exc))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="FPT")
    parser.add_argument("--skip-vnstock", action="store_true")
    args = parser.parse_args()

    symbol = str(args.symbol or "FPT").strip().upper()

    db_audit(symbol)

    if not args.skip_vnstock:
        vnstock_reference_audit(symbol)


if __name__ == "__main__":
    main()
