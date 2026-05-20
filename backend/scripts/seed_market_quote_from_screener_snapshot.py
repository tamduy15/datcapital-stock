from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                INSERT INTO market_quote_latest (
                    symbol,
                    company_name,
                    exchange,
                    industry,
                    sector,

                    price,
                    reference_price,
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
                    s.symbol,
                    COALESCE(NULLIF(TRIM(s.company_name), ''), cm.company_name) AS company_name,
                    COALESCE(NULLIF(TRIM(s.exchange), ''), cm.exchange) AS exchange,
                    COALESCE(NULLIF(TRIM(s.industry), ''), cm.industry) AS industry,
                    cm.sector AS sector,

                    s.price,
                    s.reference_price,

                    COALESCE(
                        s.change_value,
                        CASE
                            WHEN s.price IS NOT NULL AND s.reference_price IS NOT NULL
                            THEN s.price - s.reference_price
                            ELSE NULL
                        END
                    ) AS change_value,

                    COALESCE(
                        s.change_pct,
                        CASE
                            WHEN s.price IS NOT NULL
                             AND s.reference_price IS NOT NULL
                             AND s.reference_price <> 0
                            THEN ((s.price - s.reference_price) / s.reference_price) * 100
                            ELSE NULL
                        END
                    ) AS change_pct,

                    s.volume,
                    CASE
                        WHEN s.price IS NOT NULL AND s.volume IS NOT NULL
                        THEN s.price * 1000 * s.volume
                        ELSE NULL
                    END AS value,

                    'screener_snapshot_latest' AS quote_source,
                    false AS quote_is_live,
                    s.snapshot_time,
                    now()
                FROM screener_snapshot_latest s
                LEFT JOIN company_master cm
                  ON UPPER(cm.symbol) = UPPER(s.symbol)
                WHERE UPPER(s.mode)='MID'
                  AND UPPER(s.timeframe)='D'
                ON CONFLICT (symbol)
                DO UPDATE SET
                    company_name = EXCLUDED.company_name,
                    exchange = EXCLUDED.exchange,
                    industry = EXCLUDED.industry,
                    sector = EXCLUDED.sector,
                    price = EXCLUDED.price,
                    reference_price = EXCLUDED.reference_price,
                    change_value = EXCLUDED.change_value,
                    change_pct = EXCLUDED.change_pct,
                    volume = EXCLUDED.volume,
                    value = EXCLUDED.value,
                    quote_source = EXCLUDED.quote_source,
                    quote_is_live = EXCLUDED.quote_is_live,
                    snapshot_time = EXCLUDED.snapshot_time,
                    updated_at = now()
            """)

            print({"stage": "market_quote_seeded", "rows": cur.rowcount})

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
                    COUNT(sector) AS sector_rows
                FROM market_quote_latest
            """)
            print(dict(cur.fetchone()))

            cur.execute("""
                SELECT exchange, COUNT(*) AS count
                FROM market_quote_latest
                GROUP BY exchange
                ORDER BY count DESC
            """)
            for row in cur.fetchall():
                print(dict(row))

        con.commit()


if __name__ == "__main__":
    main()
