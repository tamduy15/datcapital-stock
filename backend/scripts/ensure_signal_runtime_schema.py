from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.signal_runtime_latest (
                    symbol text NOT NULL,
                    mode text NOT NULL DEFAULT 'mid',
                    timeframe text NOT NULL DEFAULT 'D',

                    price double precision,
                    last_price double precision,
                    reference_price double precision,
                    change_value double precision,
                    change_pct double precision,
                    volume double precision,

                    signal text,
                    signal_status text,
                    signal_code text,
                    signal_side text,
                    signal_label text,

                    system_signal text,
                    system_signal_label text,
                    system_signal_status text,

                    event_signal_code text,
                    event_signal_side text,
                    event_signal_date date,

                    latest_signal_code text,
                    latest_signal_side text,
                    latest_signal_time timestamptz,

                    candle_state text,
                    candle_is_green boolean,
                    action text,
                    recommendation text,

                    holding boolean,
                    entry_price double precision,
                    stop_loss double precision,
                    trailing_stop double precision,
                    target1 double precision,
                    target2 double precision,
                    target3 double precision,
                    target4 double precision,

                    signal_date date,
                    signal_snapshot_time timestamptz,
                    snapshot_time timestamptz,
                    source text,
                    is_live boolean NOT NULL DEFAULT true,
                    is_provisional boolean NOT NULL DEFAULT true,
                    raw_payload jsonb,
                    updated_at timestamptz NOT NULL DEFAULT now(),

                    PRIMARY KEY (symbol, mode, timeframe)
                )
            """)

            # Bảng có thể đã tồn tại từ bản cũ, nên cần ADD COLUMN an toàn.
            columns = {
                "last_price": "double precision",
                "reference_price": "double precision",
                "change_value": "double precision",
                "change_pct": "double precision",
                "volume": "double precision",

                "signal_status": "text",
                "system_signal": "text",
                "system_signal_label": "text",
                "system_signal_status": "text",

                "event_signal_code": "text",
                "event_signal_side": "text",
                "event_signal_date": "date",

                "latest_signal_code": "text",
                "latest_signal_side": "text",
                "latest_signal_time": "timestamptz",

                "candle_is_green": "boolean",
                "recommendation": "text",

                "signal_date": "date",
                "signal_snapshot_time": "timestamptz",
                "is_provisional": "boolean NOT NULL DEFAULT true",
            }

            for name, ddl in columns.items():
                cur.execute(
                    f"ALTER TABLE public.signal_runtime_latest "
                    f"ADD COLUMN IF NOT EXISTS {name} {ddl}"
                )

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_signal_runtime_updated_at
                ON public.signal_runtime_latest(updated_at DESC)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_signal_runtime_side
                ON public.signal_runtime_latest(mode, timeframe, signal_side)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_signal_runtime_status
                ON public.signal_runtime_latest(mode, timeframe, system_signal_status)
            """)

            cur.execute("""
                CREATE INDEX IF NOT EXISTS idx_signal_runtime_event
                ON public.signal_runtime_latest(mode, timeframe, event_signal_date, event_signal_side)
            """)

        con.commit()

    print({"ok": True, "stage": "signal_runtime_schema_ready"})


if __name__ == "__main__":
    main()