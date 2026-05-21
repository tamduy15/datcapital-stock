from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.market_index_latest (
                    symbol text PRIMARY KEY,
                    name text,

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
                    is_live boolean NOT NULL DEFAULT false,
                    snapshot_time timestamptz,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
            """)

            cur.execute("CREATE INDEX IF NOT EXISTS idx_market_index_updated_at ON public.market_index_latest(updated_at)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_market_index_snapshot_time ON public.market_index_latest(snapshot_time)")

        con.commit()

    print({"ok": True, "stage": "market_index_schema_ready"})


if __name__ == "__main__":
    main()
