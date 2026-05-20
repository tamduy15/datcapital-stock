from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


DDL = """
CREATE TABLE IF NOT EXISTS market_ohlc_bars (
    id BIGSERIAL PRIMARY KEY,

    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,

    trading_date DATE NOT NULL,
    trading_time TIMESTAMPTZ NULL,

    open NUMERIC NULL,
    high NUMERIC NULL,
    low NUMERIC NULL,
    close NUMERIC NULL,

    volume NUMERIC NULL,
    value NUMERIC NULL,

    reference_price NUMERIC NULL,
    change_value NUMERIC NULL,
    change_pct NUMERIC NULL,

    source TEXT NOT NULL DEFAULT 'vnstock',
    source_provider TEXT NULL,

    is_adjusted BOOLEAN NOT NULL DEFAULT FALSE,
    is_final BOOLEAN NOT NULL DEFAULT TRUE,

    raw_payload JSONB NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT uq_market_ohlc_bars UNIQUE (symbol, timeframe, trading_date, source, is_adjusted)
);

CREATE INDEX IF NOT EXISTS idx_market_ohlc_bars_symbol_tf_date
ON market_ohlc_bars (symbol, timeframe, trading_date DESC);

CREATE INDEX IF NOT EXISTS idx_market_ohlc_bars_tf_date
ON market_ohlc_bars (timeframe, trading_date DESC);

CREATE INDEX IF NOT EXISTS idx_market_ohlc_bars_symbol_date
ON market_ohlc_bars (symbol, trading_date DESC);

CREATE TABLE IF NOT EXISTS market_ohlc_sync_state (
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    source TEXT NOT NULL,
    is_adjusted BOOLEAN NOT NULL DEFAULT FALSE,

    first_trading_date DATE NULL,
    last_trading_date DATE NULL,
    rows_count INTEGER NOT NULL DEFAULT 0,

    last_full_sync_at TIMESTAMPTZ NULL,
    last_incremental_sync_at TIMESTAMPTZ NULL,
    last_error TEXT NULL,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    PRIMARY KEY (symbol, timeframe, source, is_adjusted)
);

CREATE TABLE IF NOT EXISTS market_ohlc_current_overlay (
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL DEFAULT 'D',

    trading_date DATE NOT NULL,

    open NUMERIC NULL,
    high NUMERIC NULL,
    low NUMERIC NULL,
    close NUMERIC NULL,

    volume NUMERIC NULL,
    value NUMERIC NULL,

    reference_price NUMERIC NULL,
    change_value NUMERIC NULL,
    change_pct NUMERIC NULL,

    source TEXT NOT NULL DEFAULT 'dnse_realtime',
    is_final BOOLEAN NOT NULL DEFAULT FALSE,

    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    PRIMARY KEY (symbol, timeframe, trading_date)
);

CREATE INDEX IF NOT EXISTS idx_market_ohlc_current_overlay_updated
ON market_ohlc_current_overlay (updated_at DESC);
"""


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(DDL)
        con.commit()

    print({"ok": True, "migration": "20260514_create_market_ohlc_tables"})


if __name__ == "__main__":
    main()
