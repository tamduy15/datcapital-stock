from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.signal_runtime_latest (
                    symbol text NOT NULL,
                    mode text NOT NULL,
                    timeframe text NOT NULL,

                    price double precision,
                    signal text,
                    signal_code text,
                    signal_side text,
                    signal_label text,
                    candle_state text,
                    action text,

                    holding boolean,
                    entry_price double precision,
                    stop_loss double precision,
                    trailing_stop double precision,
                    target1 double precision,
                    target2 double precision,
                    target3 double precision,
                    target4 double precision,

                    last_signal_time timestamptz,
                    snapshot_time timestamptz,
                    source text,
                    is_live boolean NOT NULL DEFAULT true,
                    raw_payload jsonb,
                    updated_at timestamptz NOT NULL DEFAULT now(),

                    PRIMARY KEY (symbol, mode, timeframe)
                )
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_signal_runtime_updated_at
                ON public.signal_runtime_latest(updated_at DESC)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_signal_runtime_side
                ON public.signal_runtime_latest(mode, timeframe, signal_side)
            """)

        con.commit()

    print({"ok": True, "stage": "signal_runtime_schema_ready"})


if __name__ == "__main__":
    main()
