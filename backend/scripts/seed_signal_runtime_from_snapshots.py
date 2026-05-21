from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute("""
                INSERT INTO signal_runtime_latest (
                    symbol, mode, timeframe,
                    price,
                    signal, signal_code, signal_side, signal_label,
                    candle_state, action,
                    holding, entry_price, stop_loss, trailing_stop,
                    target1, target2, target3, target4,
                    last_signal_time,
                    snapshot_time,
                    source,
                    is_live,
                    raw_payload,
                    updated_at
                )
                SELECT
                    s.symbol,
                    s.mode,
                    s.timeframe,
                    COALESCE(q.price, s.price) AS price,
                    s.signal,
                    s.signal_code,
                    s.signal_side,
                    COALESCE(s.last_signal_label, s.signal_code) AS signal_label,
                    NULL AS candle_state,
                    s.action,
                    s.holding,
                    s.entry_price,
                    s.stop_loss,
                    s.trailing_stop,
                    s.target1,
                    s.target2,
                    s.target3,
                    s.target4,
                    s.last_signal_time,
                    COALESCE(s.signal_snapshot_time, s.snapshot_time) AS snapshot_time,
                    'seed_from_screener_snapshot_latest',
                    false,
                    jsonb_build_object(
                        'snapshot_updated_at', s.updated_at,
                        'quote_updated_at', q.updated_at
                    ),
                    now()
                FROM screener_snapshot_latest s
                LEFT JOIN market_quote_latest q
                  ON UPPER(q.symbol) = UPPER(s.symbol)
                WHERE UPPER(s.mode) = 'MID'
                  AND UPPER(s.timeframe) = 'D'
                ON CONFLICT (symbol, mode, timeframe)
                DO UPDATE SET
                    price = COALESCE(EXCLUDED.price, signal_runtime_latest.price),
                    signal = COALESCE(EXCLUDED.signal, signal_runtime_latest.signal),
                    signal_code = COALESCE(EXCLUDED.signal_code, signal_runtime_latest.signal_code),
                    signal_side = COALESCE(EXCLUDED.signal_side, signal_runtime_latest.signal_side),
                    signal_label = COALESCE(EXCLUDED.signal_label, signal_runtime_latest.signal_label),
                    action = COALESCE(EXCLUDED.action, signal_runtime_latest.action),
                    holding = COALESCE(EXCLUDED.holding, signal_runtime_latest.holding),
                    entry_price = COALESCE(EXCLUDED.entry_price, signal_runtime_latest.entry_price),
                    stop_loss = COALESCE(EXCLUDED.stop_loss, signal_runtime_latest.stop_loss),
                    trailing_stop = COALESCE(EXCLUDED.trailing_stop, signal_runtime_latest.trailing_stop),
                    target1 = COALESCE(EXCLUDED.target1, signal_runtime_latest.target1),
                    target2 = COALESCE(EXCLUDED.target2, signal_runtime_latest.target2),
                    target3 = COALESCE(EXCLUDED.target3, signal_runtime_latest.target3),
                    target4 = COALESCE(EXCLUDED.target4, signal_runtime_latest.target4),
                    last_signal_time = COALESCE(EXCLUDED.last_signal_time, signal_runtime_latest.last_signal_time),
                    snapshot_time = COALESCE(EXCLUDED.snapshot_time, signal_runtime_latest.snapshot_time),
                    source = EXCLUDED.source,
                    is_live = false,
                    raw_payload = EXCLUDED.raw_payload,
                    updated_at = now()
            """)
            print({"stage": "seed_signal_runtime_from_screener", "rows": cur.rowcount})

        con.commit()


if __name__ == "__main__":
    main()
