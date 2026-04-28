from __future__ import annotations

import argparse
from datetime import datetime
from typing import Any

import pandas as pd
from vnstock_data import Market

from app.db.duckdb import get_duckdb_connection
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
    try:
        if pd.isna(value):
            return False
    except Exception:
        pass
    return bool(value)


def _get_hot_symbols(limit: int = DEFAULT_HOT_LIMIT) -> list[str]:
    with get_duckdb_connection() as con:
        watchlist_rows = con.execute(
            """
            SELECT DISTINCT symbol
            FROM watchlists
            WHERE symbol IS NOT NULL
              AND TRIM(symbol) <> ''
            """
        ).fetchall()

        holding_rows = con.execute(
            """
            SELECT DISTINCT symbol
            FROM signal_snapshot_latest
            WHERE holding = TRUE
              AND symbol IS NOT NULL
              AND TRIM(symbol) <> ''
            """
        ).fetchall()

        active_rows = con.execute(
            """
            SELECT DISTINCT symbol
            FROM screener_snapshot_latest
            WHERE symbol IS NOT NULL
              AND TRIM(symbol) <> ''
            ORDER BY COALESCE(volume, 0) DESC
            LIMIT ?
            """,
            [max(limit, 50)],
        ).fetchall()

    ordered: list[str] = []
    seen: set[str] = set()

    def add_rows(rows):
        for row in rows:
            symbol = str(row[0]).strip().upper() if row and row[0] else ""
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            ordered.append(symbol)

    add_rows(watchlist_rows)
    add_rows(holding_rows)
    add_rows(active_rows)

    return ordered[:limit]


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

    last_signal_time = snapshot.get("last_signal_time")
    try:
        if last_signal_time is not None:
            last_signal_time = pd.to_datetime(last_signal_time, errors="coerce")
            if pd.isna(last_signal_time):
                last_signal_time = None
    except Exception:
        last_signal_time = None

    if last_signal_time is None:
        last_signal_time = _resolve_last_signal_time_from_engine(
            engine_df=engine_df,
            buy_series=buy_series,
            sell_series=sell_series,
        )

    snapshot_time = datetime.now()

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

    rows = [
        (
            item["symbol"],
            item["timeframe"],
            item["mode"],
            item["action"],
            item["candle_state"],
            item["last_signal_label"],
            item["last_signal_time"],
            item["signal_side"],
            item["is_buy_signal_today"],
            item["is_sell_signal_today"],
            item["is_signal_today"],
            item["holding"],
            item["entry_price"],
            item["stop_loss"],
            item["target1"],
            item["target2"],
            item["target3"],
            item["target4"],
            item["trailing_stop"],
            item["rs_value"],
            item["score"],
            item["snapshot_time"],
        )
        for item in payloads
    ]

    sql = """
    INSERT OR REPLACE INTO signal_snapshot_latest (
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
      snapshot_time
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    with get_duckdb_connection() as con:
        con.executemany(sql, rows)
        con.commit()


def _apply_signal_overlay_to_screener(payloads: list[dict]) -> None:
    if not payloads:
        return

    rows = [
        (
            item["signal"],
            item["signal_code"],
            item["signal_side"],
            item["holding"],
            item["action"],
            item["entry_price"],
            item["stop_loss"],
            item["target1"],
            item["target2"],
            item["target3"],
            item["target4"],
            item["trailing_stop"],
            item["has_buy_today"],
            item["has_sell_today"],
            item["has_buy_5"],
            item["has_sell_5"],
            item["has_buy_10"],
            item["has_sell_10"],
            item["has_buy_20"],
            item["has_sell_20"],
            item["has_buy_60"],
            item["has_sell_60"],
            item["last_signal_label"],
            item["last_signal_time"],
            item["snapshot_time"],
            item["symbol"],
            item["mode"],
            item["timeframe"],
        )
        for item in payloads
    ]

    sql = """
    UPDATE screener_snapshot_latest
    SET
      signal = ?,
      signal_code = ?,
      signal_side = ?,
      holding = ?,
      action = ?,
      entry_price = ?,
      stop_loss = ?,
      target1 = ?,
      target2 = ?,
      target3 = ?,
      target4 = ?,
      trailing_stop = ?,
      has_buy_today = ?,
      has_sell_today = ?,
      has_buy_5 = ?,
      has_sell_5 = ?,
      has_buy_10 = ?,
      has_sell_10 = ?,
      has_buy_20 = ?,
      has_sell_20 = ?,
      has_buy_60 = ?,
      has_sell_60 = ?,
      last_signal_label = ?,
      last_signal_time = ?,
      signal_snapshot_time = ?
    WHERE symbol = ?
      AND UPPER(mode) = UPPER(?)
      AND UPPER(timeframe) = UPPER(?)
    """

    with get_duckdb_connection() as con:
        con.executemany(sql, rows)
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
    if args.exchange:
        exchange_filter = args.exchange.strip().upper()
        with get_duckdb_connection() as con:
            placeholders = ", ".join(["?"] * len(symbols)) if symbols else "''"
            rows = con.execute(
                f"""
                SELECT DISTINCT symbol
                FROM company_reference_cache
                WHERE symbol IN ({placeholders})
                  AND UPPER(exchange) = ?
                """,
                symbols + [exchange_filter],
            ).fetchall()
        symbols = [str(row[0]).strip().upper() for row in rows if row and row[0]]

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