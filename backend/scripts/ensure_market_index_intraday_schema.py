from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.market_index_intraday (
                    symbol text NOT NULL,
                    snapshot_time timestamptz NOT NULL,

                    last_price double precision,
                    reference_price double precision,
                    open double precision,
                    high double precision,
                    low double precision,

                    change_value double precision,
                    change_pct double precision,

                    volume double precision,
                    value double precision,

                    advancers integer,
                    decliners integer,
                    unchanged integer,
                    ceiling integer,
                    floor integer,

                    source text,
                    created_at timestamptz NOT NULL DEFAULT now(),

                    PRIMARY KEY (symbol, snapshot_time)
                )
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_market_index_intraday_symbol_time
                ON public.market_index_intraday(symbol, snapshot_time DESC)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_market_index_intraday_created_at
                ON public.market_index_intraday(created_at DESC)
            """)

        con.commit()

    print({"ok": True, "stage": "market_index_intraday_schema_ready"})


if __name__ == "__main__":
    main()
