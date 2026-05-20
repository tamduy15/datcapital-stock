from __future__ import annotations

import argparse
from typing import Any

import pandas as pd
from psycopg2.extras import execute_values

from app.db.postgres_sync import get_postgres_connection


def _load_symbols(limit: int = 0, offset: int = 0) -> list[str]:
    sql = """
        SELECT symbol, COUNT(*) AS rows
        FROM public.market_ohlc_bars
        WHERE timeframe='D'
          AND source='vnstock'
          AND is_adjusted=FALSE
        GROUP BY symbol
        HAVING COUNT(*) >= 60
        ORDER BY symbol
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()

    symbols = [row["symbol"] if isinstance(row, dict) else row[0] for row in rows]

    if offset > 0:
        symbols = symbols[offset:]

    if limit > 0:
        symbols = symbols[:limit]

    return symbols


def _load_daily(symbol: str) -> pd.DataFrame:
    sql = """
        SELECT trading_date, open, high, low, close, volume, value
        FROM public.market_ohlc_bars
        WHERE UPPER(symbol)=UPPER(%s)
          AND timeframe='D'
          AND source='vnstock'
          AND is_adjusted=FALSE
        ORDER BY trading_date ASC
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, (symbol,))
            rows = cur.fetchall()

    data: list[dict[str, Any]] = []

    for row in rows:
        item = dict(row) if isinstance(row, dict) else {
            "trading_date": row[0],
            "open": row[1],
            "high": row[2],
            "low": row[3],
            "close": row[4],
            "volume": row[5],
            "value": row[6],
        }
        data.append(item)

    df = pd.DataFrame(data)

    if df.empty:
        return df

    df["trading_date"] = pd.to_datetime(df["trading_date"], errors="coerce")
    for col in ["open", "high", "low", "close", "volume", "value"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["trading_date", "open", "high", "low", "close"])
    df = df.sort_values("trading_date").reset_index(drop=True)

    return df


def _resample(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    if df.empty:
        return df

    rule = "W-FRI" if timeframe == "W" else "ME"

    tmp = df.copy()
    tmp = tmp.set_index("trading_date")

    out = tmp.resample(rule).agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
            "value": "sum",
        }
    )

    out = out.dropna(subset=["open", "high", "low", "close"])
    out = out.reset_index()

    return out


def _upsert(symbol: str, timeframe: str, df: pd.DataFrame) -> int:
    if df.empty:
        return 0

    sql = """
        INSERT INTO public.market_ohlc_bars (
            symbol,
            timeframe,
            trading_date,
            trading_time,
            open,
            high,
            low,
            close,
            volume,
            value,
            source,
            source_provider,
            is_adjusted,
            is_final
        )
        VALUES %s
        ON CONFLICT (symbol, timeframe, trading_date, source, is_adjusted)
        DO UPDATE SET
            trading_time = EXCLUDED.trading_time,
            open = EXCLUDED.open,
            high = EXCLUDED.high,
            low = EXCLUDED.low,
            close = EXCLUDED.close,
            volume = EXCLUDED.volume,
            value = EXCLUDED.value,
            source_provider = EXCLUDED.source_provider,
            is_final = EXCLUDED.is_final,
            updated_at = now()
    """

    values = []

    for _, row in df.iterrows():
        trading_date = row["trading_date"]
        values.append(
            (
                symbol,
                timeframe,
                trading_date.date(),
                trading_date.to_pydatetime(),
                float(row["open"]),
                float(row["high"]),
                float(row["low"]),
                float(row["close"]),
                float(row["volume"]) if pd.notna(row.get("volume")) else None,
                float(row["value"]) if pd.notna(row.get("value")) else None,
                "vnstock",
                "resampled_from_daily",
                False,
                True,
            )
        )

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            execute_values(cur, sql, values, page_size=1000)
        con.commit()

    return len(values)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeframes", default="W,M")
    parser.add_argument("--symbols", default="")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    if args.symbols.strip():
        symbols = [
            item.strip().upper()
            for item in args.symbols.split(",")
            if item.strip()
        ]
    else:
        symbols = _load_symbols(limit=args.limit, offset=args.offset)

    timeframes = [
        item.strip().upper()
        for item in args.timeframes.split(",")
        if item.strip().upper() in {"W", "M"}
    ]

    print(
        {
            "stage": "resample_start",
            "symbols": len(symbols),
            "timeframes": timeframes,
        },
        flush=True,
    )

    written = 0
    failed = 0
    skipped = 0

    for index, symbol in enumerate(symbols, start=1):
        try:
            daily = _load_daily(symbol)

            if daily.empty:
                skipped += 1
                print(
                    {
                        "stage": "resample_skipped",
                        "index": index,
                        "total": len(symbols),
                        "symbol": symbol,
                        "reason": "no_daily",
                    },
                    flush=True,
                )
                continue

            for timeframe in timeframes:
                out = _resample(daily, timeframe)
                count = _upsert(symbol, timeframe, out)
                written += count

                print(
                    {
                        "stage": "resample_done",
                        "index": index,
                        "total": len(symbols),
                        "symbol": symbol,
                        "timeframe": timeframe,
                        "rows": count,
                    },
                    flush=True,
                )
        except Exception as exc:
            failed += 1
            print(
                {
                    "stage": "resample_failed",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "error": repr(exc),
                },
                flush=True,
            )

    print(
        {
            "stage": "resample_finished",
            "symbols": len(symbols),
            "written_rows": written,
            "skipped": skipped,
            "failed": failed,
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
