from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


TECH_COLS = [
    "volume",
    "avg_volume_20",
    "volume_spike_20d_pct",
    "avg_volume_bucket",
    "is_volume_spike",
    "ma20",
    "ma50",
    "ma100",
    "ma200",
    "rsi14",
    "macd",
    "macd_signal",
    "macd_above_signal",
    "price_above_ma20",
    "price_above_ma50",
    "price_above_ma100",
    "price_above_ma200",
    "macd_cross_up_signal",
    "bb_break_upper",
    "bb_break_lower",
    "rsi_ge_70",
    "rsi_le_30",
    "is_month_high",
    "is_month_low",
    "technical_snapshot_time",
]


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            print("=== TECHNICAL SNAPSHOT SUMMARY ===")
            cur.execute("""
                SELECT
                    COUNT(*) AS rows,
                    COUNT(DISTINCT symbol) AS symbols,
                    COUNT(technical_snapshot_time) AS technical_rows,
                    MAX(technical_snapshot_time) AS latest_technical_snapshot_time
                FROM public.screener_snapshot_latest
                WHERE UPPER(mode)='MID'
                  AND UPPER(timeframe)='D'
            """)
            print(dict(cur.fetchone()))

            print("\n=== NON NULL / TRUE COUNTS ===")
            for col in TECH_COLS:
                cur.execute(f"""
                    SELECT
                        COUNT({col}) AS non_null,
                        SUM(
                            CASE
                                WHEN {col}::text = 'true' THEN 1
                                ELSE 0
                            END
                        ) AS true_count
                    FROM public.screener_snapshot_latest
                    WHERE UPPER(mode)='MID'
                      AND UPPER(timeframe)='D'
                """)
                print(col, dict(cur.fetchone()))

            print("\n=== SAMPLE TECHNICAL ROWS ===")
            cur.execute("""
                SELECT
                    symbol,
                    price,
                    volume,
                    avg_volume_20,
                    volume_spike_20d_pct,
                    avg_volume_bucket,
                    is_volume_spike,
                    ma20,
                    ma50,
                    ma100,
                    ma200,
                    rsi14,
                    macd,
                    macd_signal,
                    macd_above_signal,
                    price_above_ma20,
                    price_above_ma50,
                    is_month_high,
                    is_month_low,
                    technical_snapshot_time
                FROM public.screener_snapshot_latest
                WHERE UPPER(mode)='MID'
                  AND UPPER(timeframe)='D'
                  AND technical_snapshot_time IS NOT NULL
                ORDER BY symbol
                LIMIT 30
            """)
            for row in cur.fetchall():
                print(dict(row))


if __name__ == "__main__":
    main()
