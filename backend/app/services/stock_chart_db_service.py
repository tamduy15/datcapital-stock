from __future__ import annotations

from typing import Any

import pandas as pd

from app.services.market_data.ohlc_db_service import load_ohlc_bars_df
from app.services.signal_engine.snapshot_builder import build_signal_snapshot_from_engine
from app.services.signal_engine.afl_port_short_term import run_short_term_engine
from app.services.signal_engine.afl_port_mid_term import run_mid_term_engine


INDEX_SYMBOL_ALIASES = {
    "VNINDEX": "VNINDEX",
    "VN30": "VN30",
    "VN30INDEX": "VN30",
    "HNX": "HNXINDEX",
    "HNXINDEX": "HNXINDEX",
    "UPCOM": "UPCOMINDEX",
    "UPCOMINDEX": "UPCOMINDEX",
}


def _normalize_chart_symbol(symbol: str) -> str:
    clean = str(symbol or "").strip().upper()
    return INDEX_SYMBOL_ALIASES.get(clean, clean)


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
        return float(value)
    except Exception:
        return None


def _clean_json_scalar(value: Any):
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    return value


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False

    try:
        if pd.isna(value):
            return False
    except Exception:
        pass

    return bool(value)


def _normalize_ohlcv_from_db(df: pd.DataFrame) -> pd.DataFrame:
    """
    Chuẩn hóa OHLC DB thành đúng input mà AFL engine cũ đang dùng:
    time/open/high/low/close/volume.
    """
    if df is None or df.empty:
        return pd.DataFrame(
            columns=["time", "open", "high", "low", "close", "volume"]
        )

    out = df.copy()

    if "time" not in out.columns:
        if "trading_date" in out.columns:
            out["time"] = pd.to_datetime(out["trading_date"], errors="coerce").dt.strftime(
                "%Y-%m-%d"
            )
        else:
            out["time"] = None
    else:
        out["time"] = pd.to_datetime(out["time"], errors="coerce").dt.strftime(
            "%Y-%m-%d"
        )

    result = pd.DataFrame(
        {
            "time": out.get("time"),
            "open": out.get("open"),
            "high": out.get("high"),
            "low": out.get("low"),
            "close": out.get("close"),
            "volume": out.get("volume"),
        }
    )

    for col in ["open", "high", "low", "close", "volume"]:
        result[col] = pd.to_numeric(result[col], errors="coerce")

    result = result.dropna(
        subset=["time", "open", "high", "low", "close"],
        how="any",
    )

    result = (
        result.sort_values("time")
        .drop_duplicates(subset=["time"], keep="last")
        .reset_index(drop=True)
    )

    return result


def _map_candle_color(candle_state: Any) -> str | None:
    state = _clean_json_scalar(candle_state)
    if state is None:
        return None

    if state in {"BUY_HOLD", "HOLDING", "BUY", "BUY_ZONE", "HOLD"}:
        return "#22c55e"

    if state in {"SELL_IDLE", "OUT", "SELL", "SELL_ZONE"}:
        return "#dc2626"

    return None


def _bool_cell(row, *keys: str) -> bool:
    for key in keys:
        if key in row:
            value = row.get(key)
            try:
                if pd.isna(value):
                    continue
            except Exception:
                pass
            return bool(value)

    return False


def _build_bars(df: pd.DataFrame, mode: str) -> list[dict]:
    bars: list[dict] = []

    last_buy_date = None
    last_buy_price = None
    last_sell_date = None
    last_sell_price = None
    bars_since_buy = None

    for _, row in df.iterrows():
        candle_state = row.get("candle_state")
        bar_time = row["time"]
        close_price = _safe_float(row.get("close"))

        signal_label = None
        signal_side = None

        buy1_any = (
            _bool_cell(row, "buy1")
            or _bool_cell(row, "buyFromMA20", "buy_from_ma20")
            or _bool_cell(row, "buyFromMA50", "buy_from_ma50")
            or _bool_cell(row, "buyOnCrossTrailAFL", "buy_on_cross_trail")
        )

        if buy1_any:
            signal_label = "BUY 1"
            signal_side = "BUY"
        elif _bool_cell(row, "buyPP", "buy_pp", "buyPPShort"):
            signal_label = "BUY 2"
            signal_side = "BUY"
        elif _bool_cell(row, "firstBreakout", "first_breakout", "firstBreakoutShort"):
            signal_label = "BUY 3"
            signal_side = "BUY"
        elif _bool_cell(row, "buyCondition", "buy_condition", "buyConditionShort"):
            signal_label = "BUY 3"
            signal_side = "BUY"
        elif _bool_cell(row, "sell1", "sell1Short"):
            signal_label = "SELL 1"
            signal_side = "SELL"
        elif _bool_cell(row, "sell2", "sell2Short"):
            signal_label = "SELL 2"
            signal_side = "SELL"

        buy_exec = _safe_bool(row.get("buy")) or _safe_bool(row.get("buyAFL"))
        sell_exec = _safe_bool(row.get("sell")) or _safe_bool(row.get("sellAFL"))
        is_holding = _safe_bool(row.get("holding")) or _safe_bool(row.get("statusHoldAFL"))

        if buy_exec:
            last_buy_date = bar_time
            last_buy_price = close_price
            bars_since_buy = 0
            last_sell_date = None
            last_sell_price = None
        elif bars_since_buy is not None:
            bars_since_buy += 1

        if sell_exec:
            last_sell_date = bar_time
            last_sell_price = close_price

        stop_loss = None
        target1 = None
        target2 = None
        target3 = None
        target4 = None

        if last_buy_price is not None:
            stop_loss = round(last_buy_price * 0.93, 4)
            target1 = round(last_buy_price * 1.10, 4)
            target2 = round(last_buy_price * 1.15, 4)
            target3 = round(last_buy_price * 1.25, 4)
            target4 = round(last_buy_price * 1.40, 4)

        bars.append(
            {
                "time": bar_time,
                "open": _safe_float(row["open"]),
                "high": _safe_float(row["high"]),
                "low": _safe_float(row["low"]),
                "close": close_price,
                "volume": _safe_float(row.get("volume")),

                "candle_color": _map_candle_color(candle_state),

                "signal_label": signal_label,
                "signal_side": signal_side,

                "is_holding": is_holding,
                "entry_date": last_buy_date,
                "entry_price": last_buy_price,
                "exit_date": last_sell_date,
                "exit_price": last_sell_price,
                "bars_held": bars_since_buy,

                "stop_loss": stop_loss,
                "target1": target1,
                "target2": target2,
                "target3": target3,
                "target4": target4,
            }
        )

    return bars


def _build_line(df: pd.DataFrame, col: str | None) -> list[dict]:
    if not col or col not in df.columns:
        return []

    points: list[dict] = []

    for _, row in df.iterrows():
        value = _safe_float(row.get(col))
        if value is None:
            continue

        points.append(
            {
                "time": row["time"],
                "value": value,
            }
        )

    return points


def _build_base_zone(df: pd.DataFrame) -> list[dict]:
    high_col = (
        "high_range"
        if "high_range" in df.columns
        else "highRange"
        if "highRange" in df.columns
        else None
    )
    low_col = (
        "low_range"
        if "low_range" in df.columns
        else "lowRange"
        if "lowRange" in df.columns
        else None
    )
    tight_col = (
        "base_tight"
        if "base_tight" in df.columns
        else "baseTight"
        if "baseTight" in df.columns
        else None
    )

    if high_col is None or low_col is None:
        return []

    zones: list[dict] = []

    for _, row in df.iterrows():
        low_val = _safe_float(row.get(low_col))
        high_val = _safe_float(row.get(high_col))

        if low_val is None or high_val is None:
            continue

        is_tight = _safe_bool(row.get(tight_col)) if tight_col else False

        zones.append(
            {
                "time": row["time"],
                "low": low_val,
                "high": high_val,
                "is_tight": is_tight,
                "cloud_color": "#22c55e" if is_tight else "#9ca3af",
            }
        )

    return zones


def _build_markers(df: pd.DataFrame) -> list[dict]:
    markers: list[dict] = []

    def add_marker(
        time,
        side,
        color,
        digit,
        signal_code,
        price,
        anchor_price,
    ):
        markers.append(
            {
                "time": time,
                "side": side,
                "color": color,
                "digit": digit,
                "signal_code": signal_code,
                "price": price,
                "anchor_price": anchor_price,
            }
        )

    for _, row in df.iterrows():
        time = row["time"]
        low_price = _safe_float(row.get("low"))
        high_price = _safe_float(row.get("high"))

        buy_exec = _safe_bool(row.get("buy")) or _safe_bool(row.get("buyAFL"))
        sell_exec = _safe_bool(row.get("sell")) or _safe_bool(row.get("sellAFL"))

        close_price = _safe_float(row.get("close"))

        entry_price = _safe_float(row.get("entry_price"))
        if entry_price is None:
            entry_price = _safe_float(row.get("entryPrice"))

        buy_marker_price = (
            entry_price if entry_price is not None else close_price
        ) if buy_exec else None

        sell_marker_price = close_price if sell_exec else None

        buy1_any = (
            _bool_cell(row, "buy1")
            or _bool_cell(row, "buyFromMA20", "buy_from_ma20")
            or _bool_cell(row, "buyFromMA50", "buy_from_ma50")
            or _bool_cell(row, "buyOnCrossTrailAFL", "buy_on_cross_trail")
        )
        if buy1_any:
            add_marker(time, "BUY", "#22c55e", "1", "BUY1", buy_marker_price, low_price)

        if _bool_cell(row, "buyPP", "buy_pp", "buyPPShort"):
            add_marker(time, "BUY", "#2563eb", "2", "BUY2", buy_marker_price, low_price)

        if _bool_cell(row, "firstBreakout", "first_breakout", "firstBreakoutShort"):
            add_marker(
                time,
                "BUY",
                "#9333ea",
                "3",
                "BUY3_BREAKOUT",
                buy_marker_price,
                low_price,
            )

        if _bool_cell(row, "buyCondition", "buy_condition", "buyConditionShort"):
            add_marker(
                time,
                "BUY",
                "#eab308",
                "3",
                "BUY3_PIVOT",
                buy_marker_price,
                low_price,
            )

        if _bool_cell(row, "sell1", "sell1Short"):
            add_marker(
                time,
                "SELL",
                "#dc2626",
                "1",
                "SELL1",
                sell_marker_price,
                high_price,
            )

        if _bool_cell(row, "sell2", "sell2Short"):
            add_marker(
                time,
                "SELL",
                "#b91c1c",
                "2",
                "SELL2",
                sell_marker_price,
                high_price,
            )

    return markers


def _apply_response_limit(payload: dict[str, Any], limit: int | None) -> dict[str, Any]:
    """
    Chỉ cắt response sau khi đã chạy engine full lịch sử.
    Không được cắt OHLC trước khi tính engine, vì sẽ sai MA/signal/entry.
    """
    if not limit or limit <= 0:
        payload["bars_total"] = len(payload.get("bars") or [])
        payload["bars_returned"] = len(payload.get("bars") or [])
        payload["bars_limit"] = limit
        return payload

    bars = payload.get("bars")
    if not isinstance(bars, list):
        return payload

    total = len(bars)
    if total <= limit:
        payload["bars_total"] = total
        payload["bars_returned"] = total
        payload["bars_limit"] = limit
        return payload

    next_payload = dict(payload)
    next_payload["bars"] = bars[-limit:]
    next_payload["bars_total"] = total
    next_payload["bars_returned"] = len(next_payload["bars"])
    next_payload["bars_limit"] = limit

    # Các series phụ cũng phải cắt theo cùng window để frontend không render thừa.
    visible_times = {bar["time"] for bar in next_payload["bars"]}

    ma_lines = next_payload.get("ma_lines")
    if isinstance(ma_lines, dict):
        next_payload["ma_lines"] = {
            key: [
                point
                for point in value
                if isinstance(point, dict) and point.get("time") in visible_times
            ]
            for key, value in ma_lines.items()
        }

    for key in ["trailing_stop", "base_zone", "markers"]:
        value = next_payload.get(key)
        if isinstance(value, list):
            next_payload[key] = [
                item
                for item in value
                if isinstance(item, dict) and item.get("time") in visible_times
            ]

    return next_payload


def get_stock_chart_payload_from_db(
    *,
    symbol: str,
    mode: str = "mid",
    timeframe: str = "D",
    limit: int | None = None,
    include_current_overlay: bool = False,
) -> dict[str, Any]:
    clean_symbol = _normalize_chart_symbol(symbol)
    clean_mode = str(mode or "mid").strip().lower()
    clean_timeframe = str(timeframe or "D").strip().upper()

    if clean_mode not in {"mid", "short"}:
        clean_mode = "mid"

    if clean_timeframe not in {"D", "W", "M"}:
        clean_timeframe = "D"

    raw_df = load_ohlc_bars_df(
        symbol=clean_symbol,
        timeframe=clean_timeframe,
        limit=None,
        include_current_overlay=include_current_overlay,
    )

    df = _normalize_ohlcv_from_db(raw_df)

    if df.empty:
        empty_payload = {
            "symbol": clean_symbol,
            "mode": clean_mode,
            "timeframe": clean_timeframe,
            "source": "market_ohlc_bars",
            "runtime_source": "db_empty",
            "bars": [],
            "ma_lines": {
                "ma10": [],
                "ma20": [],
                "ma50": [],
                "ma150": [],
                "ma200": [],
            },
            "trailing_stop": [],
            "base_zone": [],
            "markers": [],
            "current_position": {
                "holding": False,
                "signal_code": None,
                "signal_side": None,
                "candle_state": None,
                "entry_price": None,
                "trailing_stop": None,
            },
            "target_levels": {
                "entry_price": None,
                "stop_loss": None,
                "target1": None,
                "target2": None,
                "target3": None,
                "target4": None,
            },
            "bars_total": 0,
            "bars_returned": 0,
            "bars_limit": limit,
            "meta": {
                "rows": 0,
                "has_data": False,
                "include_current_overlay": include_current_overlay,
            },
        }

        return empty_payload

    if clean_mode == "short":
        engine_df = run_short_term_engine(df)
    else:
        engine_df = run_mid_term_engine(df)

    snapshot = build_signal_snapshot_from_engine(engine_df, mode=clean_mode)

    bars = _build_bars(engine_df, mode=clean_mode)

    ma_lines = {
        "ma10": _build_line(engine_df, "ma10"),
        "ma20": _build_line(engine_df, "ma20"),
        "ma50": _build_line(engine_df, "ma50"),
        "ma150": _build_line(engine_df, "ma150"),
        "ma200": _build_line(engine_df, "ma200"),
    }

    trailing_col = (
        "trailing_stop"
        if "trailing_stop" in engine_df.columns
        else "trailStopLevel"
        if "trailStopLevel" in engine_df.columns
        else None
    )
    trailing_stop = _build_line(engine_df, trailing_col) if trailing_col else []

    base_zone = _build_base_zone(engine_df)
    markers = _build_markers(engine_df)

    current_position = {
        "holding": bool(snapshot.get("holding") or False),
        "signal_code": _clean_json_scalar(snapshot.get("signal_code")),
        "signal_side": _clean_json_scalar(snapshot.get("signal_side")),
        "candle_state": _clean_json_scalar(snapshot.get("candle_state")),
        "entry_price": _clean_json_scalar(snapshot.get("entry_price")),
        "trailing_stop": _clean_json_scalar(snapshot.get("trailing_stop")),
    }

    target_levels = {
        "entry_price": _clean_json_scalar(snapshot.get("entry_price")),
        "stop_loss": _clean_json_scalar(snapshot.get("stop_loss")),
        "target1": _clean_json_scalar(snapshot.get("target1")),
        "target2": _clean_json_scalar(snapshot.get("target2")),
        "target3": _clean_json_scalar(snapshot.get("target3")),
        "target4": _clean_json_scalar(snapshot.get("target4")),
    }

    payload = {
        "symbol": clean_symbol,
        "mode": clean_mode,
        "timeframe": clean_timeframe,
        "source": "market_ohlc_bars",
        "runtime_source": "db_first",
        "bars": bars,
        "ma_lines": ma_lines,
        "trailing_stop": trailing_stop,
        "base_zone": base_zone,
        "markers": markers,
        "current_position": current_position,
        "target_levels": target_levels,
        "bars_total": len(bars),
        "bars_returned": len(bars),
        "bars_limit": limit,
        "meta": {
            "rows": len(bars),
            "has_data": bool(bars),
            "first_time": bars[0]["time"] if bars else None,
            "last_time": bars[-1]["time"] if bars else None,
            "include_current_overlay": include_current_overlay,
            "markers": len(markers),
            "base_zone": len(base_zone),
            "trailing_stop": len(trailing_stop),
        },
    }

    return _apply_response_limit(payload, limit)
