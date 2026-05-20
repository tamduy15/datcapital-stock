from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                WITH ranked AS (
                    SELECT
                        symbol,
                        timeframe,
                        trading_date,
                        open,
                        high,
                        low,
                        close,
                        volume,
                        value,
                        ROW_NUMBER() OVER (
                            PARTITION BY UPPER(symbol), UPPER(timeframe)
                            ORDER BY trading_date DESC
                        ) AS rn
                    FROM market_ohlc_bars
                    WHERE UPPER(timeframe) = 'D'
                      AND symbol IS NOT NULL
                      AND TRIM(symbol) <> ''
                      AND UPPER(symbol) NOT IN ('NAN', 'NONE', 'NULL', 'SYMBOL')
                ),
                latest AS (
                    SELECT *
                    FROM ranked
                    WHERE rn = 1
                ),
                previous AS (
                    SELECT *
                    FROM ranked
                    WHERE rn = 2
                )
                INSERT INTO market_quote_latest (
                    symbol,
                    company_name,
                    exchange,
                    industry,
                    sector,

                    price,
                    reference_price,
                    open,
                    high,
                    low,

                    change_value,
                    change_pct,
                    volume,
                    value,

                    quote_source,
                    quote_is_live,
                    snapshot_time,
                    updated_at
                )
                SELECT
                    UPPER(l.symbol) AS symbol,
                    cm.company_name,
                    cm.exchange,
                    cm.industry,
                    cm.sector,

                    l.close AS price,
                    p.close AS reference_price,
                    l.open,
                    l.high,
                    l.low,

                    CASE
                        WHEN l.close IS NOT NULL AND p.close IS NOT NULL
                        THEN l.close - p.close
                        ELSE NULL
                    END AS change_value,

                    CASE
                        WHEN l.close IS NOT NULL
                         AND p.close IS NOT NULL
                         AND p.close <> 0
                        THEN ((l.close - p.close) / p.close) * 100
                        ELSE NULL
                    END AS change_pct,

                    l.volume,

                    COALESCE(
                        l.value,
                        CASE
                            WHEN l.close IS NOT NULL AND l.volume IS NOT NULL
                            THEN l.close * 1000 * l.volume
                            ELSE NULL
                        END
                    ) AS value,

                    'market_ohlc_bars_latest' AS quote_source,
                    false AS quote_is_live,
                    l.trading_date::timestamptz AS snapshot_time,
                    now()
                FROM latest l
                LEFT JOIN previous p
                  ON UPPER(p.symbol) = UPPER(l.symbol)
                 AND UPPER(p.timeframe) = UPPER(l.timeframe)
                LEFT JOIN company_master cm
                  ON UPPER(cm.symbol) = UPPER(l.symbol)
                ON CONFLICT (symbol)
                DO UPDATE SET
                    company_name = COALESCE(EXCLUDED.company_name, market_quote_latest.company_name),
                    exchange = COALESCE(EXCLUDED.exchange, market_quote_latest.exchange),
                    industry = COALESCE(EXCLUDED.industry, market_quote_latest.industry),
                    sector = COALESCE(EXCLUDED.sector, market_quote_latest.sector),

                    price = EXCLUDED.price,
                    reference_price = EXCLUDED.reference_price,
                    open = EXCLUDED.open,
                    high = EXCLUDED.high,
                    low = EXCLUDED.low,

                    change_value = EXCLUDED.change_value,
                    change_pct = EXCLUDED.change_pct,
                    volume = EXCLUDED.volume,
                    value = EXCLUDED.value,

                    quote_source = EXCLUDED.quote_source,
                    quote_is_live = EXCLUDED.quote_is_live,
                    snapshot_time = EXCLUDED.snapshot_time,
                    updated_at = now()
            """)

            print({"stage": "market_quote_backfilled_from_ohlc", "rows": cur.rowcount})

            cur.execute("""
                SELECT
                    COUNT(*) AS rows,
                    COUNT(price) AS price_rows,
                    COUNT(reference_price) AS reference_price_rows,
                    COUNT(change_pct) AS change_pct_rows,
                    COUNT(volume) AS volume_rows,
                    COUNT(value) AS value_rows,
                    COUNT(exchange) AS exchange_rows,
                    COUNT(industry) AS industry_rows,
                    COUNT(sector) AS sector_rows,
                    MIN(snapshot_time) AS min_snapshot_time,
                    MAX(snapshot_time) AS max_snapshot_time
                FROM market_quote_latest
            """)
            print(dict(cur.fetchone()))

            print("\n=== OUTLIER CHANGE_PCT SAMPLE ===")
            cur.execute("""
                SELECT symbol, price, reference_price, change_pct, quote_source, snapshot_time
                FROM market_quote_latest
                WHERE change_pct IS NOT NULL
                  AND ABS(change_pct) > 20
                ORDER BY ABS(change_pct) DESC
                LIMIT 30
            """)
            for row in cur.fetchall():
                print(dict(row))

        con.commit()


if __name__ == "__main__":
    main()
