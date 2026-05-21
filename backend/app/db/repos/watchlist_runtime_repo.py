from __future__ import annotations

from typing import Any

from app.db.postgres_sync import get_postgres_connection


def list_watchlist_symbols_for_user(user_id: str) -> list[str]:
    clean_user_id = str(user_id or "").strip()
    if not clean_user_id:
        return []

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT UPPER(TRIM(wi.symbol)) AS symbol
                FROM watchlist_items wi
                JOIN watchlist_lists wl
                  ON wl.id = wi.list_id
                WHERE wl.user_id = %(user_id)s
                  AND wi.symbol IS NOT NULL
                  AND TRIM(wi.symbol) <> ''
                ORDER BY symbol ASC
                """,
                {"user_id": clean_user_id},
            )
            rows = cur.fetchall()

    return [str(row["symbol"]).strip().upper() for row in rows if row.get("symbol")]


def list_watchlist_signal_runtime_for_user(user_id: str) -> list[dict[str, Any]]:
    clean_user_id = str(user_id or "").strip()
    if not clean_user_id:
        return []

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    UPPER(TRIM(wi.symbol)) AS symbol,

                    sr.signal,
                    sr.signal_status,
                    sr.signal_code,
                    sr.signal_side,
                    sr.system_signal,
                    sr.system_signal_label,
                    sr.system_signal_status,
                    sr.event_signal_code,
                    sr.event_signal_side,
                    sr.event_signal_date,
                    sr.latest_signal_code,
                    sr.latest_signal_side,
                    sr.latest_signal_time,
                    sr.recommendation,
                    sr.action,
                    sr.holding,
                    sr.entry_price,
                    sr.target1,
                    sr.target2,
                    sr.target3,
                    sr.target4,
                    sr.stop_loss,
                    sr.candle_state,
                    sr.source AS signal_source,
                    sr.is_live AS signal_is_live,
                    sr.is_provisional AS signal_is_provisional,
                    sr.updated_at AS signal_updated_at,

                    mq.price,
                    mq.price AS last_price,
                    mq.reference_price,
                    mq.change_value,
                    mq.change_pct,
                    mq.volume,
                    mq.value,
                    mq.snapshot_time AS quote_snapshot_time,
                    mq.updated_at AS quote_updated_at,
                    mq.quote_source,
                    mq.quote_is_live

                FROM watchlist_items wi
                JOIN watchlist_lists wl
                  ON wl.id = wi.list_id

                LEFT JOIN signal_runtime_latest sr
                  ON UPPER(sr.symbol) = UPPER(wi.symbol)
                 AND sr.mode = 'mid'
                 AND sr.timeframe = 'D'

                LEFT JOIN market_quote_latest mq
                  ON UPPER(mq.symbol) = UPPER(wi.symbol)

                WHERE wl.user_id = %(user_id)s
                  AND wi.symbol IS NOT NULL
                  AND TRIM(wi.symbol) <> ''

                ORDER BY wi.sort_order ASC NULLS LAST, UPPER(wi.symbol) ASC
                """,
                {"user_id": clean_user_id},
            )
            rows = cur.fetchall()

    output: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        for key, value in list(item.items()):
            if hasattr(value, "isoformat"):
                item[key] = value.isoformat()
        output.append(item)

    return output