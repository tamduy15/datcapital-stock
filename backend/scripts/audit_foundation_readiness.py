from __future__ import annotations

import json
from typing import Any

from app.db.postgres_sync import get_postgres_connection
from app.services.stock_chart_runtime_service import get_stock_chart_payload_runtime


TIMEFRAMES = ["D", "W", "M"]
MODES = ["mid", "short"]
SAMPLE_SYMBOLS = ["FPT", "HPG", "SSI", "MBB", "YEG"]


def _print_title(title: str) -> None:
    print("\n" + "=" * 90)
    print(title)
    print("=" * 90)


def _fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    return [dict(row) if isinstance(row, dict) else dict(row) for row in rows]


def _fetch_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    rows = _fetch_all(sql, params)
    return rows[0] if rows else None


def table_exists(table_name: str) -> bool:
    row = _fetch_one(
        """
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema='public'
              AND table_name=%s
        ) AS exists
        """,
        (table_name,),
    )
    return bool(row and row.get("exists"))


def column_exists(table_name: str, column_name: str) -> bool:
    row = _fetch_one(
        """
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name=%s
              AND column_name=%s
        ) AS exists
        """,
        (table_name, column_name),
    )
    return bool(row and row.get("exists"))


def audit_ohlc() -> None:
    _print_title("1. OHLC DB COVERAGE: public.market_ohlc_bars")

    if not table_exists("market_ohlc_bars"):
        print({"ok": False, "error": "missing_table_market_ohlc_bars"})
        return

    rows = _fetch_all(
        """
        SELECT
            timeframe,
            COUNT(DISTINCT symbol) AS symbols,
            COUNT(*) AS rows,
            MIN(trading_date) AS first_date,
            MAX(trading_date) AS last_date,
            COUNT(volume) AS volume_rows,
            SUM(CASE WHEN volume IS NULL THEN 1 ELSE 0 END) AS missing_volume,
            COUNT(DISTINCT source_provider) AS source_providers
        FROM public.market_ohlc_bars
        WHERE source='vnstock'
          AND is_adjusted=FALSE
        GROUP BY timeframe
        ORDER BY timeframe
        """
    )

    for row in rows:
        print(row)

    print("\n--- Weak OHLC symbols by timeframe ---")
    for timeframe in TIMEFRAMES:
        min_rows = {"D": 200, "W": 60, "M": 24}[timeframe]
        weak = _fetch_all(
            """
            SELECT
                symbol,
                timeframe,
                COUNT(*) AS rows,
                MIN(trading_date) AS first_date,
                MAX(trading_date) AS last_date,
                SUM(CASE WHEN volume IS NULL THEN 1 ELSE 0 END) AS missing_volume
            FROM public.market_ohlc_bars
            WHERE timeframe=%s
              AND source='vnstock'
              AND is_adjusted=FALSE
            GROUP BY symbol, timeframe
            HAVING COUNT(*) < %s
                OR SUM(CASE WHEN volume IS NULL THEN 1 ELSE 0 END) > 0
            ORDER BY rows ASC, symbol
            LIMIT 30
            """,
            (timeframe, min_rows),
        )

        print(f"\n[{timeframe}] weak count sample:")
        for row in weak:
            print(row)


def audit_technical() -> None:
    _print_title("2. TECHNICAL SNAPSHOT: public.screener_snapshot_latest")

    if not table_exists("screener_snapshot_latest"):
        print({"ok": False, "error": "missing_table_screener_snapshot_latest"})
        return

    required_cols = [
        "technical_snapshot_time",
        "volume",
        "avg_volume_20",
        "ma20",
        "ma50",
        "ma100",
        "ma200",
        "rsi14",
        "macd",
        "macd_signal",
        "macd_above_signal",
        "price_above_ma20",
        "is_month_high",
        "is_month_low",
    ]

    missing_cols = [
        col for col in required_cols
        if not column_exists("screener_snapshot_latest", col)
    ]

    if missing_cols:
        print({"ok": False, "missing_technical_columns": missing_cols})
        return

    for mode in MODES:
        for timeframe in TIMEFRAMES:
            row = _fetch_one(
                """
                SELECT
                    %s AS mode,
                    %s AS timeframe,
                    COUNT(*) AS rows,
                    COUNT(DISTINCT symbol) AS symbols,
                    COUNT(technical_snapshot_time) AS technical_rows,
                    COUNT(volume) AS volume_rows,
                    COUNT(avg_volume_20) AS avg_volume_20_rows,
                    COUNT(ma20) AS ma20_rows,
                    COUNT(ma50) AS ma50_rows,
                    COUNT(ma100) AS ma100_rows,
                    COUNT(ma200) AS ma200_rows,
                    COUNT(rsi14) AS rsi14_rows,
                    COUNT(macd) AS macd_rows,
                    COUNT(macd_signal) AS macd_signal_rows,
                    SUM(CASE WHEN price_above_ma20 = TRUE THEN 1 ELSE 0 END) AS price_above_ma20_true,
                    SUM(CASE WHEN macd_above_signal = TRUE THEN 1 ELSE 0 END) AS macd_above_signal_true,
                    MAX(technical_snapshot_time) AS latest_technical_snapshot_time
                FROM public.screener_snapshot_latest
                WHERE UPPER(mode)=UPPER(%s)
                  AND UPPER(timeframe)=UPPER(%s)
                """,
                (mode, timeframe, mode, timeframe),
            )
            print(row)


def audit_signal_snapshot() -> None:
    _print_title("3. SIGNAL SNAPSHOT: public.screener_snapshot_latest")

    if not table_exists("screener_snapshot_latest"):
        print({"ok": False, "error": "missing_table_screener_snapshot_latest"})
        return

    required_cols = [
        "signal",
        "signal_code",
        "signal_side",
        "holding",
        "entry_price",
        "target1",
        "target2",
        "target3",
        "target4",
        "stop_loss",
        "last_signal_time",
        "signal_snapshot_time",
    ]

    missing_cols = [
        col for col in required_cols
        if not column_exists("screener_snapshot_latest", col)
    ]

    if missing_cols:
        print({"ok": False, "missing_signal_columns": missing_cols})
        return

    for mode in MODES:
        for timeframe in TIMEFRAMES:
            row = _fetch_one(
                """
                SELECT
                    %s AS mode,
                    %s AS timeframe,
                    COUNT(*) AS rows,
                    COUNT(DISTINCT symbol) AS symbols,
                    COUNT(signal_snapshot_time) AS signal_rows,
                    COUNT(last_signal_time) AS has_last_signal_time,
                    COUNT(DISTINCT last_signal_time) AS distinct_last_signal_time,
                    COUNT(signal_code) AS signal_code_rows,
                    SUM(CASE WHEN holding = TRUE THEN 1 ELSE 0 END) AS holding_true,
                    MAX(signal_snapshot_time) AS latest_signal_snapshot_time,
                    MAX(last_signal_time) AS latest_last_signal_time
                FROM public.screener_snapshot_latest
                WHERE UPPER(mode)=UPPER(%s)
                  AND UPPER(timeframe)=UPPER(%s)
                """,
                (mode, timeframe, mode, timeframe),
            )
            print(row)

    print("\n--- Signal counts by mode/timeframe ---")
    rows = _fetch_all(
        """
        SELECT
            mode,
            timeframe,
            signal,
            signal_code,
            holding,
            COUNT(*) AS count
        FROM public.screener_snapshot_latest
        WHERE signal_snapshot_time IS NOT NULL
        GROUP BY mode, timeframe, signal, signal_code, holding
        ORDER BY mode, timeframe, count DESC
        LIMIT 120
        """
    )

    for row in rows:
        print(row)


def audit_signal_bars() -> None:
    _print_title("4. SIGNAL BARS: public.market_signal_bars")

    if not table_exists("market_signal_bars"):
        print({"ok": False, "warning": "missing_table_market_signal_bars"})
        return

    rows = _fetch_all(
        """
        SELECT
            mode,
            timeframe,
            COUNT(DISTINCT symbol) AS symbols,
            COUNT(*) AS rows,
            MIN(trading_date) AS first_signal_date,
            MAX(trading_date) AS last_signal_date,
            COUNT(signal_code) AS signal_code_rows
        FROM public.market_signal_bars
        GROUP BY mode, timeframe
        ORDER BY mode, timeframe
        """
    )

    for row in rows:
        print(row)


def audit_chart_db_first() -> None:
    _print_title("5. CHART DB-FIRST CONTRACT TEST")

    for symbol in SAMPLE_SYMBOLS:
        for mode in MODES:
            for timeframe in TIMEFRAMES:
                try:
                    payload = get_stock_chart_payload_runtime(
                        symbol=symbol,
                        mode=mode,
                        timeframe=timeframe,
                        limit=300 if timeframe != "D" else 700,
                        include_current_overlay=False,
                        allow_legacy_fallback=False,
                    )

                    bars = payload.get("bars") or []
                    ma_lines = payload.get("ma_lines") or {}
                    current_position = payload.get("current_position")
                    target_levels = payload.get("target_levels")
                    markers = payload.get("markers") or []

                    ok = bool(
                        payload.get("runtime_source") == "db_first"
                        and payload.get("source") == "market_ohlc_bars"
                        and isinstance(bars, list)
                        and isinstance(ma_lines, dict)
                        and isinstance(current_position, dict)
                        and isinstance(target_levels, dict)
                    )

                    print(
                        {
                            "symbol": symbol,
                            "mode": mode,
                            "timeframe": timeframe,
                            "ok": ok,
                            "runtime_source": payload.get("runtime_source"),
                            "source": payload.get("source"),
                            "bars": len(bars),
                            "bars_total": payload.get("bars_total"),
                            "markers": len(markers),
                            "current_position_exists": isinstance(current_position, dict),
                            "target_levels_exists": isinstance(target_levels, dict),
                            "last_time": bars[-1].get("time") if bars else None,
                            "last_close": bars[-1].get("close") if bars else None,
                        }
                    )
                except Exception as exc:
                    print(
                        {
                            "symbol": symbol,
                            "mode": mode,
                            "timeframe": timeframe,
                            "ok": False,
                            "error": repr(exc),
                        }
                    )


def audit_failures() -> None:
    _print_title("6. KNOWN FAILURES / GAPS")

    if table_exists("market_ohlc_sync_state"):
        rows = _fetch_all(
            """
            SELECT
                symbol,
                timeframe,
                rows_count,
                last_error,
                updated_at
            FROM public.market_ohlc_sync_state
            WHERE last_error IS NOT NULL
            ORDER BY updated_at DESC
            LIMIT 50
            """
        )

        print("\n--- OHLC sync failures ---")
        for row in rows:
            print(row)

    print("\n--- Rows missing technical/signal ---")
    rows = _fetch_all(
        """
        SELECT
            mode,
            timeframe,
            COUNT(*) AS rows,
            SUM(CASE WHEN technical_snapshot_time IS NULL THEN 1 ELSE 0 END) AS missing_technical,
            SUM(CASE WHEN signal_snapshot_time IS NULL THEN 1 ELSE 0 END) AS missing_signal,
            SUM(CASE WHEN last_signal_time IS NULL THEN 1 ELSE 0 END) AS missing_last_signal_time,
            SUM(CASE WHEN volume IS NULL THEN 1 ELSE 0 END) AS missing_volume
        FROM public.screener_snapshot_latest
        GROUP BY mode, timeframe
        ORDER BY mode, timeframe
        """
    )

    for row in rows:
        print(row)


def main() -> None:
    audit_ohlc()
    audit_technical()
    audit_signal_snapshot()
    audit_signal_bars()
    audit_chart_db_first()
    audit_failures()


if __name__ == "__main__":
    main()
