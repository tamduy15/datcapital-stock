from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            print("=== OHLC SUMMARY BY TIMEFRAME ===")
            cur.execute("""
                SELECT
                    timeframe,
                    COUNT(DISTINCT symbol) AS symbols,
                    COUNT(*) AS rows,
                    MIN(trading_date) AS first_date,
                    MAX(trading_date) AS last_date,
                    COUNT(volume) AS volume_rows,
                    SUM(CASE WHEN volume IS NULL THEN 1 ELSE 0 END) AS missing_volume
                FROM public.market_ohlc_bars
                GROUP BY timeframe
                ORDER BY timeframe
            """)
            for row in cur.fetchall():
                print(dict(row))

            print("\n=== SYMBOL QUALITY SAMPLE ===")
            cur.execute("""
                SELECT
                    symbol,
                    timeframe,
                    COUNT(*) AS rows,
                    MIN(trading_date) AS first_date,
                    MAX(trading_date) AS last_date,
                    COUNT(volume) AS volume_rows,
                    SUM(CASE WHEN volume IS NULL THEN 1 ELSE 0 END) AS missing_volume
                FROM public.market_ohlc_bars
                GROUP BY symbol, timeframe
                ORDER BY rows DESC
                LIMIT 30
            """)
            for row in cur.fetchall():
                print(dict(row))

            print("\n=== FAILED SYNC STATE ===")
            cur.execute("""
                SELECT symbol, timeframe, source, rows_count, last_error, updated_at
                FROM public.market_ohlc_sync_state
                WHERE last_error IS NOT NULL
                ORDER BY updated_at DESC
                LIMIT 30
            """)
            for row in cur.fetchall():
                print(dict(row))

            print("\n=== RECENT SYNC STATE ===")
            cur.execute("""
                SELECT symbol, timeframe, source, rows_count,
                       first_trading_date, last_trading_date,
                       last_full_sync_at, last_error
                FROM public.market_ohlc_sync_state
                ORDER BY updated_at DESC
                LIMIT 30
            """)
            for row in cur.fetchall():
                print(dict(row))


if __name__ == "__main__":
    main()
