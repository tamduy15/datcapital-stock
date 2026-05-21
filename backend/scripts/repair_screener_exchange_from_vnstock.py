from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.postgres_sync import get_postgres_connection


def norm_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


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
    if upper in {"UPCOM", "UPC"}:
        return "UPCOM"

    return upper


def find_col(df: pd.DataFrame, candidates: list[str]) -> str | None:
    lower_map = {str(col).strip().lower(): col for col in df.columns}

    for candidate in candidates:
        key = candidate.strip().lower()
        if key in lower_map:
            return lower_map[key]

    for col in df.columns:
        low = str(col).strip().lower()
        for candidate in candidates:
            if candidate.strip().lower() in low:
                return col

    return None


def load_listing() -> pd.DataFrame:
    from vnstock_data import Listing

    listing = Listing(source="vci")
    df = listing.all_symbols()

    if not isinstance(df, pd.DataFrame) or df.empty:
        raise RuntimeError("Listing(source='vci').all_symbols() không trả DataFrame hợp lệ.")

    return df


def main() -> None:
    df = load_listing()

    print({"stage": "listing_loaded", "shape": df.shape, "columns": list(df.columns)})

    symbol_col = find_col(df, ["symbol", "ticker", "code"])
    exchange_col = find_col(
        df,
        [
            "exchange",
            "exchange_code",
            "exchangeName",
            "exchange_name",
            "comGroupCode",
            "com_group_code",
            "floor",
            "market",
        ],
    )

    if not symbol_col or not exchange_col:
        raise RuntimeError(
            {
                "error": "cannot_detect_symbol_or_exchange_column",
                "symbol_col": symbol_col,
                "exchange_col": exchange_col,
                "columns": list(df.columns),
                "sample": df.head(5).to_dict("records"),
            }
        )

    rows: list[tuple[str, str]] = []

    for _, item in df.iterrows():
        symbol = norm_symbol(item.get(symbol_col))
        exchange = norm_exchange(item.get(exchange_col))

        if not symbol or not exchange:
            continue

        rows.append((symbol, exchange))

    rows = sorted(set(rows))

    print(
        {
            "stage": "normalized",
            "rows": len(rows),
            "sample": rows[:10],
            "exchange_counts": pd.DataFrame(rows, columns=["symbol", "exchange"])
            .groupby("exchange")
            .size()
            .to_dict(),
        }
    )

    if not rows:
        raise RuntimeError("Không có row symbol/exchange hợp lệ để update.")

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO company_master(symbol, exchange, updated_at)
                VALUES (%s, %s, now())
                ON CONFLICT (symbol)
                DO UPDATE SET
                    exchange = EXCLUDED.exchange,
                    updated_at = now()
                """,
                rows,
            )

            print({"stage": "company_master_upserted", "rows": cur.rowcount})

            cur.execute(
                """
                UPDATE screener_snapshot_latest s
                SET exchange = cm.exchange,
                    updated_at = now()
                FROM company_master cm
                WHERE UPPER(cm.symbol) = UPPER(s.symbol)
                  AND cm.exchange IS NOT NULL
                  AND TRIM(cm.exchange) <> ''
                """
            )

            print({"stage": "screener_snapshot_exchange_updated", "rows": cur.rowcount})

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

            print({"stage": "exchange_audit"})
            for row in cur.fetchall():
                print(dict(row))

        con.commit()


if __name__ == "__main__":
    main()
