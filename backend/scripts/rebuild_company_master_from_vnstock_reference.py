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


def norm_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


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
            "stage": "reference_loaded",
            "equity_list_shape": equity_list.shape,
            "equity_list_columns": list(equity_list.columns),
            "by_exchange_shape": by_exchange.shape,
            "by_exchange_columns": list(by_exchange.columns),
            "by_industry_shape": by_industry.shape,
            "by_industry_columns": list(by_industry.columns),
        }
    )

    return equity_list, by_exchange, by_industry


def build_base_map(equity_list: pd.DataFrame) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}

    if equity_list.empty:
        return result

    for _, row in equity_list.iterrows():
        symbol = norm_symbol(row.get("symbol"))
        if not symbol:
            continue

        result.setdefault(symbol, {"symbol": symbol})

        company_name = norm_text(row.get("org_name")) or norm_text(row.get("organ_name"))
        if company_name:
            result[symbol]["company_name"] = company_name

    return result


def merge_exchange_data(base: dict[str, dict[str, Any]], by_exchange: pd.DataFrame) -> None:
    if by_exchange.empty:
        print({"stage": "merge_exchange_skipped", "reason": "empty"})
        return

    required = {"symbol", "exchange"}
    if not required.issubset(set(by_exchange.columns)):
        print(
            {
                "stage": "merge_exchange_skipped",
                "reason": "missing_columns",
                "columns": list(by_exchange.columns),
            }
        )
        return

    df = by_exchange.copy()

    # Chỉ lấy cổ phiếu còn nhóm HOSE/HNX/UPCOM. Bỏ DELISTED.
    if "type" in df.columns:
        df = df[df["type"].astype(str).str.upper() == "STOCK"]

    merged = 0

    for _, row in df.iterrows():
        symbol = norm_symbol(row.get("symbol"))
        exchange = norm_exchange(row.get("exchange"))

        if not symbol or exchange not in VALID_EXCHANGES:
            continue

        item = base.setdefault(symbol, {"symbol": symbol})
        item["exchange"] = exchange
        item["security_type"] = norm_text(row.get("type"))
        item["sid"] = norm_float(row.get("sid"))
        item["company_short_name"] = norm_text(row.get("organ_short_name"))
        item["product_grp_id"] = norm_text(row.get("product_grp_id"))
        item["icb_code2"] = norm_text(row.get("icb_code2"))
        item["listing_status"] = "LISTED"

        company_name = norm_text(row.get("organ_name"))
        if company_name:
            item["company_name"] = company_name

        merged += 1

    print(
        {
            "stage": "exchange_merged",
            "rows": merged,
            "exchange_counts": pd.Series(
                [item.get("exchange") for item in base.values() if item.get("exchange")]
            ).value_counts().to_dict(),
        }
    )


def merge_industry_data(base: dict[str, dict[str, Any]], by_industry: pd.DataFrame) -> None:
    if by_industry.empty:
        print({"stage": "merge_industry_skipped", "reason": "empty"})
        return

    required = {"symbol", "icb_level", "icb_code", "icb_name"}
    if not required.issubset(set(by_industry.columns)):
        print(
            {
                "stage": "merge_industry_skipped",
                "reason": "missing_columns",
                "columns": list(by_industry.columns),
            }
        )
        return

    grouped: dict[str, list[dict[str, Any]]] = {}

    for _, row in by_industry.iterrows():
        symbol = norm_symbol(row.get("symbol"))
        icb_level = norm_int(row.get("icb_level"))
        icb_code = norm_text(row.get("icb_code"))
        icb_name = norm_text(row.get("icb_name"))

        if not symbol or icb_level is None or not icb_name:
            continue

        grouped.setdefault(symbol, []).append(
            {
                "icb_level": icb_level,
                "icb_code": icb_code,
                "icb_name": icb_name,
            }
        )

        organ_name = norm_text(row.get("organ_name"))
        if organ_name:
            base.setdefault(symbol, {"symbol": symbol})["company_name"] = organ_name

    for symbol, rows in grouped.items():
        rows_sorted = sorted(rows, key=lambda x: x["icb_level"])
        item = base.setdefault(symbol, {"symbol": symbol})

        level1 = next((x for x in rows_sorted if x["icb_level"] == 1), None)
        if level1:
            item["sector"] = level1["icb_name"]

        deepest = rows_sorted[-1]
        item["industry"] = deepest["icb_name"]
        item["icb_code"] = deepest.get("icb_code")

    print(
        {
            "stage": "industry_merged",
            "symbols": len(grouped),
            "industry_non_null": sum(1 for x in base.values() if x.get("industry")),
            "sector_non_null": sum(1 for x in base.values() if x.get("sector")),
        }
    )


def upsert_company_master(base: dict[str, dict[str, Any]]) -> None:
    rows = []

    for symbol, item in sorted(base.items()):
        rows.append(
            (
                symbol,
                item.get("company_name"),
                item.get("company_short_name"),
                item.get("industry"),
                item.get("sector"),
                item.get("exchange"),
                item.get("security_type"),
                item.get("sid"),
                item.get("product_grp_id"),
                item.get("icb_code2"),
                item.get("icb_code"),
                item.get("listing_status"),
                "vnstock_reference",
            )
        )

    print(
        {
            "stage": "upsert_rows_ready",
            "rows": len(rows),
            "company_name_non_null": sum(1 for r in rows if r[1]),
            "exchange_non_null": sum(1 for r in rows if r[5]),
            "industry_non_null": sum(1 for r in rows if r[3]),
            "sector_non_null": sum(1 for r in rows if r[4]),
            "sample": rows[:5],
        }
    )

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO company_master(
                    symbol,
                    company_name,
                    company_short_name,
                    industry,
                    sector,
                    exchange,
                    security_type,
                    sid,
                    product_grp_id,
                    icb_code2,
                    icb_code,
                    listing_status,
                    source,
                    updated_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (symbol)
                DO UPDATE SET
                    company_name = COALESCE(EXCLUDED.company_name, company_master.company_name),
                    company_short_name = COALESCE(EXCLUDED.company_short_name, company_master.company_short_name),
                    industry = COALESCE(EXCLUDED.industry, company_master.industry),
                    sector = COALESCE(EXCLUDED.sector, company_master.sector),
                    exchange = COALESCE(EXCLUDED.exchange, company_master.exchange),
                    security_type = COALESCE(EXCLUDED.security_type, company_master.security_type),
                    sid = COALESCE(EXCLUDED.sid, company_master.sid),
                    product_grp_id = COALESCE(EXCLUDED.product_grp_id, company_master.product_grp_id),
                    icb_code2 = COALESCE(EXCLUDED.icb_code2, company_master.icb_code2),
                    icb_code = COALESCE(EXCLUDED.icb_code, company_master.icb_code),
                    listing_status = COALESCE(EXCLUDED.listing_status, company_master.listing_status),
                    source = EXCLUDED.source,
                    updated_at = now()
                """,
                rows,
            )

            print({"stage": "company_master_upserted", "rows": cur.rowcount})

        con.commit()


def backfill_screener_snapshot() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            # Exchange là master data nên overwrite toàn bộ từ company_master.
            # Tên/ngành chỉ fill khi thiếu để tránh ghi đè dữ liệu đã custom.
            cur.execute(
                """
                UPDATE screener_snapshot_latest s
                SET
                    company_name = COALESCE(NULLIF(TRIM(s.company_name), ''), cm.company_name),
                    exchange = cm.exchange,
                    industry = COALESCE(NULLIF(TRIM(s.industry), ''), cm.industry),
                    updated_at = now()
                FROM company_master cm
                WHERE UPPER(cm.symbol) = UPPER(s.symbol)
                  AND cm.exchange IS NOT NULL
                """
            )

            print({"stage": "screener_snapshot_backfilled", "rows": cur.rowcount})

        con.commit()


def audit() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            print("\n=== COMPANY_MASTER ===")
            cur.execute(
                """
                SELECT
                    COUNT(*) AS rows,
                    COUNT(company_name) AS company_name_non_null,
                    COUNT(company_short_name) AS company_short_name_non_null,
                    COUNT(exchange) AS exchange_non_null,
                    COUNT(industry) AS industry_non_null,
                    COUNT(sector) AS sector_non_null,
                    COUNT(icb_code2) AS icb_code2_non_null,
                    COUNT(icb_code) AS icb_code_non_null
                FROM company_master
                """
            )
            print(dict(cur.fetchone()))

            print("\n=== COMPANY_MASTER EXCHANGE ===")
            cur.execute(
                """
                SELECT exchange, COUNT(*) AS count
                FROM company_master
                GROUP BY exchange
                ORDER BY count DESC
                """
            )
            for row in cur.fetchall():
                print(dict(row))

            print("\n=== SCREENER MID-D ===")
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

            print("\n=== SCREENER MID-D EXCHANGE ===")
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

            print("\n=== FPT SAMPLE ===")
            cur.execute(
                """
                SELECT symbol, company_name, company_short_name, exchange, industry, sector,
                       product_grp_id, icb_code2, icb_code, listing_status, source, updated_at
                FROM company_master
                WHERE symbol='FPT'
                """
            )
            row = cur.fetchone()
            print(dict(row) if row else None)

            cur.execute(
                """
                SELECT symbol, mode, timeframe, company_name, exchange, industry,
                       price, reference_price, change_pct, signal_code
                FROM screener_snapshot_latest
                WHERE symbol='FPT'
                ORDER BY mode, timeframe
                """
            )
            for row in cur.fetchall():
                print(dict(row))


def main() -> None:
    equity_list, by_exchange, by_industry = load_reference_frames()

    base = build_base_map(equity_list)
    merge_exchange_data(base, by_exchange)
    merge_industry_data(base, by_industry)

    upsert_company_master(base)
    backfill_screener_snapshot()
    audit()


if __name__ == "__main__":
    main()
