from __future__ import annotations

import argparse
from datetime import datetime, timezone
from typing import Any

import pandas as pd
from vnstock_data import Market

from app.db.postgres_sync import get_postgres_connection
from scripts.build_screener_snapshot import (
    _infer_action_from_snapshot,
    _interval_from_timeframe,
    _map_signal_from_snapshot,
    _normalize_ohlcv,
    _resolve_last_signal_time_from_engine,
    _safe_float,
    _safe_text,
    _run_engine,
)
from app.services.signal_engine.snapshot_builder import build_signal_snapshot_from_engine


DEFAULT_HOT_LIMIT = 200
DEFAULT_COMBOS = [("mid", "D"), ("short", "D")]


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "t"}

    try:
        if pd.isna(value):
            return False
    except Exception:
        pass

    return bool(value)


def _to_datetime(value: Any):
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    try:
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return None

        if hasattr(parsed, "to_pydatetime"):
            parsed = parsed.to_pydatetime()

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed
    except Exception:
        return None


def _get_hot_symbols(limit: int = DEFAULT_HOT_LIMIT) -> list[str]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT wi.symbol
                FROM watchlist_items wi
                JOIN watchlist_lists wl
                  ON wl.id = wi.list_id
                WHERE wi.symbol IS NOT NULL
                  AND TRIM(wi.symbol) <> ''
                """
            )
            watchlist_rows = cur.fetchall()

            cur.execute(
                """
                SELECT DISTINCT symbol
                FROM signal_snapshot_latest
                WHERE holding = TRUE
                  AND symbol IS NOT NULL
                  AND TRIM(symbol) <> ''
                """
            )
            holding_rows = cur.fetchall()

            cur.execute(
                """
                SELECT
                    symbol
                FROM (
                    SELECT
                        symbol,
                        MAX(COALESCE(volume, 0)) AS max_volume
                    FROM screener_snapshot_latest
                    WHERE symbol IS NOT NULL
                      AND TRIM(symbol) <> ''
                    GROUP BY symbol
                ) ranked
                ORDER BY max_volume DESC, symbol ASC
                LIMIT %(limit)s
                """,
                {"limit": max(limit, 50)},
            )
            active_rows = cur.fetchall()

    ordered: list[str] = []
    seen: set[str] = set()

    def add_rows(rows):
        for row in rows:
            symbol = str(row.get("symbol") or "").strip().upper()
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            ordered.append(symbol)

    add_rows(watchlist_rows)
    add_rows(holding_rows)
    add_rows(active_rows)

    return ordered[:limit]


def _filter_symbols_by_exchange(symbols: list[str], exchange: str | None) -> list[str]:
    if not exchange or not symbols:
        return symbols

    exchange_filter = exchange.strip().upper()

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT symbol
                FROM company_master
                WHERE symbol = ANY(%(symbols)s)
                  AND UPPER(exchange) = %(exchange)s
                """,
                {
                    "symbols": symbols,
                    "exchange": exchange_filter,
                },
            )
            rows = cur.fetchall()

    return [str(row["symbol"]).strip().upper() for row in rows if row.get("symbol")]


def _build_bool_series(engine_df: pd.DataFrame, columns: list[str]) -> pd.Series:
    series = pd.Series(False, index=engine_df.index, dtype=bool)

    for col in columns:
        if col in engine_df.columns:
            current = engine_df[col]

            try:
                current = current.infer_objects(copy=False)
            except Exception:
                pass

            current = current.fillna(False).astype(bool)
            series = series | current

    return series


def _has_any_true(series: pd.Series, lookback: int) -> bool:
    if series is None or series.empty:
        return False

    try:
        series = series.infer_objects(copy=False)
    except Exception:
        pass

    return bool(series.fillna(False).astype(bool).tail(lookback).any())


def _get_signal_payload(symbol: str, mode: str, timeframe: str, market: Market) -> dict | None:
    interval = _interval_from_timeframe(timeframe)
    raw_df = market.equity(symbol).ohlcv(start="2016-01-01", interval=interval)
    df = _normalize_ohlcv(raw_df)

    min_bars = 220 if timeframe.upper() == "D" else 80
    if df.empty or len(df) < min_bars:
        return None

    engine_df = _run_engine(df, mode)
    if engine_df is None or engine_df.empty:
        return None

    snapshot = build_signal_snapshot_from_engine(engine_df, mode=mode) or {}

    buy_cols = [
        "buy1",
        "buyPP",
        "buyCondition",
        "firstBreakout",
        "buyFromMA20",
        "buyFromMA50",
        "buyOnCrossTrailAFL",
        "buy_pp",
        "buy_condition",
        "first_breakout",
    ]
    sell_cols = ["sell1", "sell2", "sell"]

    buy_series = _build_bool_series(engine_df, buy_cols)
    sell_series = _build_bool_series(engine_df, sell_cols)

    signal = _map_signal_from_snapshot(snapshot)
    action = _safe_text(snapshot.get("action")) or _infer_action_from_snapshot(snapshot)

    signal_code = _safe_text(
        snapshot.get("signal_code")
        or snapshot.get("last_signal_label")
        or snapshot.get("last_signal_code")
    )

    last_signal_label = _safe_text(
        snapshot.get("last_signal_label")
        or snapshot.get("signal_code")
        or snapshot.get("last_signal_code")
        or signal_code
        or signal
    )

    last_signal_time = _to_datetime(snapshot.get("last_signal_time"))

    if last_signal_time is None:
        last_signal_time = _resolve_last_signal_time_from_engine(
            engine_df=engine_df,
            buy_series=buy_series,
            sell_series=sell_series,
        )
        last_signal_time = _to_datetime(last_signal_time)

    snapshot_time = datetime.now(timezone.utc)

    return {
        "symbol": symbol,
        "mode": mode,
        "timeframe": timeframe,
        "signal": signal,
        "signal_code": signal_code,
        "action": action,
        "candle_state": _safe_text(snapshot.get("candle_state")),
        "last_signal_label": last_signal_label,
        "last_signal_time": last_signal_time,
        "signal_side": _safe_text(snapshot.get("signal_side")),
        "is_buy_signal_today": _safe_bool(snapshot.get("is_buy_signal_today")),
        "is_sell_signal_today": _safe_bool(snapshot.get("is_sell_signal_today")),
        "is_signal_today": _safe_bool(snapshot.get("is_signal_today")),
        "holding": _safe_bool(snapshot.get("holding")),
        "entry_price": _safe_float(snapshot.get("entry_price")),
        "stop_loss": _safe_float(snapshot.get("stop_loss")),
        "target1": _safe_float(snapshot.get("target1")),
        "target2": _safe_float(snapshot.get("target2")),
        "target3": _safe_float(snapshot.get("target3")),
        "target4": _safe_float(snapshot.get("target4")),
        "trailing_stop": _safe_float(snapshot.get("trailing_stop")),
        "rs_value": _safe_float(snapshot.get("rs_value")),
        "score": _safe_float(snapshot.get("score")),
        "snapshot_time": snapshot_time,
        "has_buy_today": _has_any_true(buy_series, 1),
        "has_sell_today": _has_any_true(sell_series, 1),
        "has_buy_5": _has_any_true(buy_series, 5),
        "has_sell_5": _has_any_true(sell_series, 5),
        "has_buy_10": _has_any_true(buy_series, 10),
        "has_sell_10": _has_any_true(sell_series, 10),
        "has_buy_20": _has_any_true(buy_series, 20),
        "has_sell_20": _has_any_true(sell_series, 20),
        "has_buy_60": _has_any_true(buy_series, 60),
        "has_sell_60": _has_any_true(sell_series, 60),
    }


def _upsert_signal_snapshot_rows(payloads: list[dict]) -> None:
    if not payloads:
        return

    sql = """
    INSERT INTO signal_snapshot_latest (
        symbol,
        timeframe,
        mode,
        action,
        candle_state,
        last_signal_label,
        last_signal_time,
        signal_side,
        is_buy_signal_today,
        is_sell_signal_today,
        is_signal_today,
        holding,
        entry_price,
        stop_loss,
        target1,
        target2,
        target3,
        target4,
        trailing_stop,
        rs_value,
        score,
        snapshot_time,
        updated_at
    )
    VALUES (
        %(symbol)s,
        %(timeframe)s,
        %(mode)s,
        %(action)s,
        %(candle_state)s,
        %(last_signal_label)s,
        %(last_signal_time)s,
        %(signal_side)s,
        %(is_buy_signal_today)s,
        %(is_sell_signal_today)s,
        %(is_signal_today)s,
        %(holding)s,
        %(entry_price)s,
        %(stop_loss)s,
        %(target1)s,
        %(target2)s,
        %(target3)s,
        %(target4)s,
        %(trailing_stop)s,
        %(rs_value)s,
        %(score)s,
        %(snapshot_time)s,
        now()
    )
    ON CONFLICT (symbol, timeframe, mode) DO UPDATE SET
        action = EXCLUDED.action,
        candle_state = EXCLUDED.candle_state,
        last_signal_label = EXCLUDED.last_signal_label,
        last_signal_time = EXCLUDED.last_signal_time,
        signal_side = EXCLUDED.signal_side,
        is_buy_signal_today = EXCLUDED.is_buy_signal_today,
        is_sell_signal_today = EXCLUDED.is_sell_signal_today,
        is_signal_today = EXCLUDED.is_signal_today,
        holding = EXCLUDED.holding,
        entry_price = EXCLUDED.entry_price,
        stop_loss = EXCLUDED.stop_loss,
        target1 = EXCLUDED.target1,
        target2 = EXCLUDED.target2,
        target3 = EXCLUDED.target3,
        target4 = EXCLUDED.target4,
        trailing_stop = EXCLUDED.trailing_stop,
        rs_value = EXCLUDED.rs_value,
        score = EXCLUDED.score,
        snapshot_time = EXCLUDED.snapshot_time,
        updated_at = now()
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for item in payloads:
                cur.execute(sql, item)

        con.commit()


def _apply_signal_overlay_to_screener(payloads: list[dict]) -> None:
    if not payloads:
        return

    sql = """
    UPDATE screener_snapshot_latest
    SET
        signal = %(signal)s,
        signal_code = %(signal_code)s,
        signal_side = %(signal_side)s,
        holding = %(holding)s,
        action = %(action)s,
        entry_price = %(entry_price)s,
        stop_loss = %(stop_loss)s,
        target1 = %(target1)s,
        target2 = %(target2)s,
        target3 = %(target3)s,
        target4 = %(target4)s,
        trailing_stop = %(trailing_stop)s,
        has_buy_today = %(has_buy_today)s,
        has_sell_today = %(has_sell_today)s,
        has_buy_5 = %(has_buy_5)s,
        has_sell_5 = %(has_sell_5)s,
        has_buy_10 = %(has_buy_10)s,
        has_sell_10 = %(has_sell_10)s,
        has_buy_20 = %(has_buy_20)s,
        has_sell_20 = %(has_sell_20)s,
        has_buy_60 = %(has_buy_60)s,
        has_sell_60 = %(has_sell_60)s,
        last_signal_label = %(last_signal_label)s,
        last_signal_time = %(last_signal_time)s,
        signal_snapshot_time = %(snapshot_time)s,
        updated_at = now()
    WHERE UPPER(symbol) = UPPER(%(symbol)s)
      AND UPPER(mode) = UPPER(%(mode)s)
      AND UPPER(timeframe) = UPPER(%(timeframe)s)
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for item in payloads:
                cur.execute(sql, item)

        con.commit()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=DEFAULT_HOT_LIMIT)
    parser.add_argument("--exchange", type=str, default=None)
    parser.add_argument(
        "--include-wm",
        action="store_true",
        help="Cập nhật thêm W/M cho hot symbols. Mặc định chỉ cập nhật D.",
    )
    args = parser.parse_args()

    symbols = _get_hot_symbols(limit=args.limit)
    symbols = _filter_symbols_by_exchange(symbols, args.exchange)

    combos = list(DEFAULT_COMBOS)
    if args.include_wm:
        combos.extend(
            [
                ("mid", "W"),
                ("mid", "M"),
                ("short", "W"),
                ("short", "M"),
            ]
        )

    market = Market()
    payloads: list[dict] = []
    success = 0
    failed = 0

    for symbol in symbols:
        for mode, timeframe in combos:
            try:
                payload = _get_signal_payload(symbol, mode, timeframe, market)
                if not payload:
                    print(f"[skip] {symbol} mode={mode} timeframe={timeframe}")
                    continue

                payloads.append(payload)
                success += 1
                print(f"[ok] {symbol} mode={mode} timeframe={timeframe}")
            except Exception as exc:
                failed += 1
                print(f"[fail] {symbol} mode={mode} timeframe={timeframe}: {exc}")

    _upsert_signal_snapshot_rows(payloads)
    _apply_signal_overlay_to_screener(payloads)

    print(
        {
            "ok": True,
            "symbols": len(symbols),
            "combos": len(combos),
            "updated": len(payloads),
            "success": success,
            "failed": failed,
        }
    )


if __name__ == "__main__":
    main()