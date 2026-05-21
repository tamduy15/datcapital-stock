from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


DDL = """
CREATE TABLE IF NOT EXISTS public.market_signal_bars (
    id BIGSERIAL PRIMARY KEY,

    symbol TEXT NOT NULL,
    mode TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    trading_date DATE NOT NULL,

    signal_label TEXT NULL,
    signal_code TEXT NULL,
    signal_side TEXT NULL,
    candle_state TEXT NULL,

    entry_price NUMERIC NULL,
    target1 NUMERIC NULL,
    target2 NUMERIC NULL,
    target3 NUMERIC NULL,
    target4 NUMERIC NULL,
    stop_loss NUMERIC NULL,

    holding BOOLEAN NULL,
    is_provisional BOOLEAN NOT NULL DEFAULT FALSE,

    source TEXT NOT NULL DEFAULT 'datcap_signal_engine',
    raw_payload JSONB NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_market_signal_bars
    UNIQUE (symbol, mode, timeframe, trading_date)
);

CREATE INDEX IF NOT EXISTS idx_market_signal_bars_symbol_mode_tf_date
ON public.market_signal_bars (symbol, mode, timeframe, trading_date DESC);

CREATE INDEX IF NOT EXISTS idx_market_signal_bars_signal_date
ON public.market_signal_bars (mode, timeframe, signal_side, trading_date DESC);
"""


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(DDL)
        con.commit()

    print({"ok": True, "migration": "20260515_create_market_signal_bars"})


if __name__ == "__main__":
    main()
