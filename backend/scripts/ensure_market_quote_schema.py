from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.market_quote_latest (
                    symbol text PRIMARY KEY,
                    company_name text,
                    exchange text,
                    industry text,
                    sector text,

                    price double precision,
                    reference_price double precision,
                    open double precision,
                    high double precision,
                    low double precision,
                    ceiling_price double precision,
                    floor_price double precision,

                    change_value double precision,
                    change_pct double precision,

                    volume double precision,
                    value double precision,

                    bid_price_1 double precision,
                    bid_volume_1 double precision,
                    ask_price_1 double precision,
                    ask_volume_1 double precision,

                    quote_source text,
                    quote_is_live boolean NOT NULL DEFAULT false,
                    snapshot_time timestamptz,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
            """)

            cur.execute("CREATE INDEX IF NOT EXISTS idx_market_quote_exchange ON public.market_quote_latest(exchange)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_market_quote_industry ON public.market_quote_latest(industry)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_market_quote_sector ON public.market_quote_latest(sector)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_market_quote_updated_at ON public.market_quote_latest(updated_at)")

        con.commit()

    print({"ok": True, "stage": "market_quote_schema_ready"})


if __name__ == "__main__":
    main()
