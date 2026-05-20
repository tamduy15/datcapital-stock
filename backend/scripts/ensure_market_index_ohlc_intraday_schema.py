from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.market_index_ohlc_intraday (
                    symbol text NOT NULL,
                    resolution text NOT NULL,
                    candle_time timestamptz NOT NULL,

                    open double precision,
                    high double precision,
                    low double precision,
                    close double precision,
                    volume double precision,

                    source text,
                    snapshot_time timestamptz,
                    updated_at timestamptz NOT NULL DEFAULT now(),

                    PRIMARY KEY (symbol, resolution, candle_time)
                )
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_market_index_ohlc_intraday_symbol_time
                ON public.market_index_ohlc_intraday(symbol, resolution, candle_time DESC)
            """)

        con.commit()

    print({"ok": True, "stage": "market_index_ohlc_intraday_schema_ready"})


if __name__ == "__main__":
    main()
