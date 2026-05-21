from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.postgres_sync import get_postgres_connection


VALID_EXCHANGES = {"HOSE", "HNX", "UPCOM"}


def norm_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return None

    return text


def norm_symbol(value: Any) -> str | None:
    text = norm_text(value)
    return text.upper() if text else None


def norm_exchange(value: Any) -> str | None:
    text = norm_text(value)
    if not text:
        return None

    upper = text.upper()

    if upper in {"HOSE", "HSX", "STO"}:
        return "HOSE"

    if upper == "HNX":
        return "HNX"

    if upper in {"UPCOM", "UPC", "UPX"}:
        return "UPCOM"

    return upper


def norm_int(value: Any) -> int | None:
    if value is None:
        return None

    try:
        return int(float(value))
    except Exception:
        return None


def load_reference_frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    from vnstock_data import Reference

    ref = Reference()

    equity_list = ref.equity.list()
    by_exchange = ref.equity.list_by_exchange()
    by_industry = ref.equity.list_by_industry()

    if not isinstance(equity_list, pd.DataFrame):
        equity_list = pd.DataFrame(equity_list)

    if not isinstance(by_exchange, pd.DataFrame):
        by_exchange = pd.DataFrame(by_exchange)

    if not isinstance(by_industry, pd.DataFrame):
        by_industry = pd.DataFrame(by_industry)

    print(
        {
            "stage": "loaded_reference",
            "equity_list_shape": equity_list.shape,
            "equity_list_columns": list(equity_list.columns),
            "by_exchange_shape": by_exchange.shape,
            "by_exchange_columns": list(by_exchange.columns),
            "by_industry_shape": by_industry.shape,
            "by_industry_columns": list(by_industry.columns),
        }
    )

    print(
        {
            "stage": "by_exchange_sample",
            "sample": by_exchange.head(5).to_dict("records"),
        }
    )

    print(
        {
            "stage": "by_industry_sample",
            "sample": by_industry.head(8).to_dict("records"),
        }
    )

    return equity_list, by_exchange, by_industry


def build_company_name_map(equity_list: pd.DataFrame, by_exchange: pd.DataFrame) -> dict[str, str]:
    result: dict[str, str] = {}

    if not equity_list.empty and {"symbol", "org_name"}.issubset(equity_list.columns):
        for _, row in equity_list.iterrows():
            symbol = norm_symbol(row.get("symbol"))
            company_name = norm_text(row.get("org_name"))

            if symbol and company_name:
                result[symbol] = company_name

    if not by_exchange.empty and {"symbol", "organ_name"}.issubset(by_exchange.columns):
        for _, row in by_exchange.iterrows():
            symbol = norm_symbol(row.get("symbol"))
            company_name = norm_text(row.get("organ_name"))

            if symbol and company_name:
                result.setdefault(symbol, company_name)

    return result


def build_exchange_map(by_exchange: pd.DataFrame) -> dict[str, str]:
    result: dict[str, str] = {}

    required = {"symbol", "exchange"}
    if by_exchange.empty or not required.issubset(by_exchange.columns):
        print(
            {
                "stage": "exchange_map_failed",
                "reason": "missing_required_columns",
                "columns": list(by_exchange.columns),
            }
        )
        return result

    df = by_exchange.copy()

    if "type" in df.columns:
        df = df[df["type"].astype(str).str.upper() == "STOCK"]

    for _, row in df.iterrows():
        symbol = norm_symbol(row.get("symbol"))
        exchange = norm_exchange(row.get("exchange"))

        if not symbol or not exchange:
            continue

        if exchange not in VALID_EXCHANGES:
            continue

        result[symbol] = exchange

    print(
        {
            "stage": "exchange_map_built",
            "symbols": len(result),
            "counts": pd.Series(result).value_counts().to_dict() if result else {},
            "sample": list(result.items())[:10],
        }
    )

    return result


def build_icb_maps(by_industry: pd.DataFrame) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """
    Trả về:
    - industry_map: ngành chi tiết nhất theo icb_level cao nhất, thường level 4.
    - sector_map: ngành cấp 1.
    - icb_code_map: mã ICB chi tiết nhất.
    """
    industry_map: dict[str, str] = {}
    sector_map: dict[str, str] = {}
    icb_code_map: dict[str, str] = {}

    required = {"symbol", "icb_level", "icb_code", "icb_name"}
    if by_industry.empty or not required.issubset(by_industry.columns):
        print(
            {
                "stage": "industry_map_failed",
                "reason": "missing_required_columns",
                "columns": list(by_industry.columns),
            }
        )
        return industry_map, sector_map, icb_code_map

    rows_by_symbol: dict[str, list[dict[str, Any]]] = {}

    for _, row in by_industry.iterrows():
        symbol = norm_symbol(row.get("symbol"))
        icb_name = norm_text(row.get("icb_name"))
        icb_code = norm_text(row.get("icb_code"))
        icb_level = norm_int(row.get("icb_level"))

        if not symbol or not icb_name or icb_level is None:
            continue

        rows_by_symbol.setdefault(symbol, []).append(
            {
                "icb_level": icb_level,
                "icb_code": icb_code,
                "icb_name": icb_name,
            }
        )

    for symbol, rows in rows_by_symbol.items():
        rows_sorted = sorted(rows, key=lambda item: item["icb_level"])

        level1 = next((item for item in rows_sorted if item["icb_level"] == 1), None)
        if level1:
            sector_map[symbol] = level1["icb_name"]

        deepest = rows_sorted[-1]
        industry_map[symbol] = deepest["icb_name"]

        if deepest.get("icb_code"):
            icb_code_map[symbol] = deepest["icb_code"]

    print(
        {
            "stage": "industry_maps_built",
            "industry_symbols": len(industry_map),
            "sector_symbols": len(sector_map),
            "icb_code_symbols": len(icb_code_map),
            "sample": list(industry_map.items())[:10],
        }
    )

    return industry_map, sector_map, icb_code_map


def build_rows(
    *,
    company_name_map: dict[str, str],
    exchange_map: dict[str, str],
    industry_map: dict[str, str],
    sector_map: dict[str, str],
) -> list[tuple[str, str | None, str | None, str | None, str | None, str]]:
    all_symbols = set(company_name_map) | set(exchange_map) | set(industry_map) | set(sector_map)
    
    rows: list[tuple[str, str | None, str | None, str | None, str | None, str]] = []

    for symbol in sorted(all_symbols):
        rows.append(
            (
                symbol,
                company_name_map.get(symbol),
                industry_map.get(symbol),
                sector_map.get(symbol),
                exchange_map.get(symbol),
                "vnstock_reference",
            )
        )

    print(
        {
            "stage": "rows_built",
            "rows": len(rows),
            "company_name_non_null": sum(1 for row in rows if row[1]),
            "industry_non_null": sum(1 for row in rows if row[2]),
            "sector_non_null": sum(1 for row in rows if row[3]),
            "exchange_non_null": sum(1 for row in rows if row[4]),
            "sample": rows[:10],
        }
    )

    return rows


def ensure_company_master_schema() -> None:
    """
    company_master hiện đã có:
    symbol, company_name, industry, sector, exchange, source, updated_at.
    Hàm này chỉ kiểm tra, không tự thêm cột để tránh phá schema ngoài ý muốn.
    """
    required = {"symbol", "company_name", "industry", "sector", "exchange", "source", "updated_at"}

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema='public'
                  AND table_name='company_master'
                """
            )
            columns = {row["column_name"] for row in cur.fetchall()}

    missing = sorted(required - columns)

    if missing:
        raise RuntimeError(
            {
                "error": "company_master_missing_required_columns",
                "missing": missing,
                "existing": sorted(columns),
            }
        )


def upsert_company_master(rows: list[tuple[str, str | None, str | None, str | None, str | None, str]]) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO company_master(
                    symbol,
                    company_name,
                    industry,
                    sector,
                    exchange,
                    source,
                    updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (symbol)
                DO UPDATE SET
                    company_name = COALESCE(EXCLUDED.company_name, company_master.company_name),
                    industry = COALESCE(EXCLUDED.industry, company_master.industry),
                    sector = COALESCE(EXCLUDED.sector, company_master.sector),
                    exchange = COALESCE(EXCLUDED.exchange, company_master.exchange),
                    source = COALESCE(EXCLUDED.source, company_master.source),
                    updated_at = now()
                """,
                rows,
            )

            print({"stage": "company_master_upserted", "rows": cur.rowcount})

        con.commit()


def repair_screener_snapshot_from_master() -> None:
    """
    Với Screener, exchange phải được backfill cả mid-D.
    Riêng exchange có thể overwrite từ company_master vì đây là master data.
    company_name / industry chỉ fill nếu đang thiếu để tránh ghi đè tên/ngành đã custom.
    """
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE screener_snapshot_latest s
                SET
                    company_name = COALESCE(NULLIF(TRIM(s.company_name), ''), cm.company_name),
                    exchange = COALESCE(cm.exchange, s.exchange),
                    industry = COALESCE(NULLIF(TRIM(s.industry), ''), cm.industry),
                    updated_at = now()
                FROM company_master cm
                WHERE UPPER(cm.symbol) = UPPER(s.symbol)
                  AND (
                        cm.exchange IS NOT NULL
                     OR cm.company_name IS NOT NULL
                     OR cm.industry IS NOT NULL
                  )
                """
            )

            print({"stage": "screener_snapshot_metadata_updated", "rows": cur.rowcount})

        con.commit()


def audit_db() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            print("\n=== COMPANY_MASTER AUDIT ===")
            cur.execute(
                """
                SELECT
                    COUNT(*) AS rows,
                    COUNT(company_name) AS company_name_non_null,
                    COUNT(exchange) AS exchange_non_null,
                    COUNT(industry) AS industry_non_null,
                    COUNT(sector) AS sector_non_null
                FROM company_master
                """
            )
            print(dict(cur.fetchone()))

            print("\n=== SCREENER MID-D AUDIT ===")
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
            print(dict(cur.fetchone()))

            print("\n=== EXCHANGE DISTRIBUTION MID-D ===")
            cur.execute(
                """
                SELECT exchange, COUNT(*) AS count
                FROM screener_snapshot_latest
                WHERE UPPER(mode)='MID'
                  AND UPPER(timeframe)='D'
                GROUP BY exchange
                ORDER BY count DESC
                """
            )
            for row in cur.fetchall():
                print(dict(row))

            print("\n=== SAMPLE FPT ===")
            cur.execute(
                """
                SELECT
                    symbol,
                    company_name,
                    exchange,
                    industry,
                    sector,
                    source,
                    updated_at
                FROM company_master
                WHERE symbol='FPT'
                """
            )
            row = cur.fetchone()
            print(dict(row) if row else None)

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
                    change_pct,
                    signal_code,
                    last_signal_time
                FROM screener_snapshot_latest
                WHERE symbol='FPT'
                ORDER BY mode, timeframe
                """
            )
            for row in cur.fetchall():
                print(dict(row))

            print("\n=== MISSING MID-D SAMPLE ===")
            cur.execute(
                """
                SELECT symbol, company_name, exchange, industry
                FROM screener_snapshot_latest
                WHERE UPPER(mode)='MID'
                  AND UPPER(timeframe)='D'
                  AND (
                        company_name IS NULL
                     OR exchange IS NULL
                     OR industry IS NULL
                  )
                ORDER BY symbol
                LIMIT 30
                """
            )
            for row in cur.fetchall():
                print(dict(row))


def main() -> None:
    equity_list, by_exchange, by_industry = load_reference_frames()

    company_name_map = build_company_name_map(equity_list, by_exchange)
    exchange_map = build_exchange_map(by_exchange)
    industry_map, sector_map, _icb_code_map = build_icb_maps(by_industry)

    rows = build_rows(
        company_name_map=company_name_map,
        exchange_map=exchange_map,
        industry_map=industry_map,
        sector_map=sector_map,
    )

    if not rows:
        raise RuntimeError("Không có metadata nào để upsert.")

    ensure_company_master_schema()
    upsert_company_master(rows)
    repair_screener_snapshot_from_master()
    audit_db()


if __name__ == "__main__":
    main()
