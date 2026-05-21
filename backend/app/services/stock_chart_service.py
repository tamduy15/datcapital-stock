from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
from vnstock_data import Market

from app.services.signal_engine.snapshot_builder import build_signal_snapshot_from_engine
from app.services.signal_engine.afl_port_short_term import run_short_term_engine
from app.services.signal_engine.afl_port_mid_term import run_mid_term_engine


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


def _get_history_start(timeframe: str) -> str:
    current_year = date.today().year

    if timeframe == "D":
        return f"{current_year - 10}-01-01"
    if timeframe == "W":
        return f"{current_year - 12}-01-01"
    if timeframe == "M":
        return f"{current_year - 15}-01-01"

    return f"{current_year - 10}-01-01"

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


def _is_index_symbol(symbol: str) -> bool:
    return _normalize_chart_symbol(symbol) in {
        "VNINDEX",
        "VN30",
        "HNXINDEX",
        "UPCOMINDEX",
    }


def _is_future_symbol(symbol: str) -> bool:
    clean = str(symbol or "").strip().upper()

    return clean.startswith("VN30F") or clean.startswith("41I")


def _load_ohlcv(
    *,
    market: Market,
    symbol: str,
    start: str,
    interval: str,
) -> pd.DataFrame:
    normalized = _normalize_chart_symbol(symbol)

    if _is_index_symbol(normalized):
        return market.index(normalized).ohlcv(
            start=start,
            interval=interval,
        )

    if _is_future_symbol(normalized):
        return market.futures(normalized).ohlcv(
            start=start,
            interval=interval,
        )

    return market.equity(normalized).ohlcv(
        start=start,
        interval=interval,
    )

def _normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    column_map = {
        "time": ["time", "date", "trading_date"],
        "open": ["open", "open_price"],
        "high": ["high", "high_price"],
        "low": ["low", "low_price"],
        "close": ["close", "close_price"],
        "volume": ["volume", "total_volume"],
    }

    normalized = {}
    for target, candidates in column_map.items():
        for col in candidates:
            if col in out.columns:
                normalized[target] = out[col]
                break

    result = pd.DataFrame(normalized)

    for col in ["open", "high", "low", "close", "volume"]:
        if col in result.columns:
            result[col] = result[col].apply(_safe_float)

    if "time" in result.columns:
        result["time"] = pd.to_datetime(result["time"]).dt.strftime("%Y-%m-%d")

    result = result.dropna(subset=["time", "open", "high", "low", "close"], how="any")

    # sort + bỏ trùng time để lightweight-charts không lỗi
    result = result.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)

    return result


def _apply_current_daily_overlay(
    df: pd.DataFrame,
    current_overlay: dict[str, Any] | None,
) -> pd.DataFrame:
    """
    Patch cây nến ngày hiện tại từ DNSE vào OHLC lịch sử.
    Dùng cho D trực tiếp, và dùng làm đầu vào resample cho W/M realtime.
    """
    if not current_overlay:
        return df

    if df is None or df.empty:
        base = pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])
    else:
        base = df.copy()

    candle_time = _clean_json_scalar(current_overlay.get("time"))
    if not candle_time:
        return base

    candle_time = str(candle_time)[:10]

    close_price = _safe_float(
        current_overlay.get("close")
        or current_overlay.get("price")
        or current_overlay.get("last_price")
    )
    if close_price is None:
        return base

    existing = None
    if not base.empty and "time" in base.columns:
        matched = base[base["time"] == candle_time]
        if not matched.empty:
            existing = matched.iloc[-1]

    open_price = _safe_float(current_overlay.get("open"))
    if open_price is None:
        open_price = _safe_float(existing.get("open")) if existing is not None else close_price

    high_price = _safe_float(current_overlay.get("high"))
    low_price = _safe_float(current_overlay.get("low"))

    candidates_high = [
        value for value in [
            high_price,
            open_price,
            close_price,
            _safe_float(existing.get("high")) if existing is not None else None,
        ]
        if value is not None
    ]

    candidates_low = [
        value for value in [
            low_price,
            open_price,
            close_price,
            _safe_float(existing.get("low")) if existing is not None else None,
        ]
        if value is not None
    ]

    volume = _safe_float(current_overlay.get("volume"))
    if volume is None and existing is not None:
        volume = _safe_float(existing.get("volume"))

    row = {
        "time": candle_time,
        "open": open_price,
        "high": max(candidates_high) if candidates_high else close_price,
        "low": min(candidates_low) if candidates_low else close_price,
        "close": close_price,
        "volume": volume,
    }

    if not base.empty:
        base = base[base["time"] != candle_time]

    out = pd.concat([base, pd.DataFrame([row])], ignore_index=True)
    out = out.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)

    return out


def _resample_ohlcv(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """
    Tạo W/M realtime từ chuỗi D đã được patch current D.
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])

    clean_timeframe = str(timeframe or "D").upper()
    if clean_timeframe == "D":
        return df

    rule = "W-FRI" if clean_timeframe == "W" else "ME"

    tmp = df.copy()
    tmp["trading_date"] = pd.to_datetime(tmp["time"], errors="coerce")
    tmp = tmp.dropna(subset=["trading_date", "open", "high", "low", "close"])
    tmp = tmp.set_index("trading_date")

    out = tmp.resample(rule).agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    )

    out = out.dropna(subset=["open", "high", "low", "close"]).reset_index()
    out["time"] = out["trading_date"].dt.strftime("%Y-%m-%d")
    out = out[["time", "open", "high", "low", "close", "volume"]]

    return out.reset_index(drop=True)



def _map_candle_color(candle_state: Any) -> str | None:
    state = _clean_json_scalar(candle_state)
    if state is None:
        return None

    if state in {"BUY_HOLD", "HOLDING", "BUY", "BUY_ZONE", "HOLD"}:
        return "#22c55e"

    if state in {"SELL_IDLE", "OUT", "SELL", "SELL_ZONE"}:
        return "#dc2626"

    return None


def _build_bars(df: pd.DataFrame, mode: str) -> list[dict]:
    bars = []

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

        # Bám AFL:
        # EntryPrice = ValueWhen(Buy, C)
        # ExitPrice  = ValueWhen(Sell, C)
        # BarsHeld   = BarsSince(Buy)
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

        # Levels bám theo entry hiện tại của trade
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

                # signal của chính bar đó
                "signal_label": signal_label,
                "signal_side": signal_side,

                # state chuẩn AFL để info box dùng
                "is_holding": is_holding,
                "entry_date": last_buy_date,
                "entry_price": last_buy_price,
                "exit_date": last_sell_date,
                "exit_price": last_sell_price,
                "bars_held": bars_since_buy,

                # levels theo entry
                "stop_loss": stop_loss,
                "target1": target1,
                "target2": target2,
                "target3": target3,
                "target4": target4,
            }
        )

    return bars

def _build_line(df: pd.DataFrame, col: str) -> list[dict]:
    if col not in df.columns:
        return []
    points = []
    for _, row in df.iterrows():
        value = _safe_float(row.get(col))
        if value is None:
            continue
        points.append({"time": row["time"], "value": value})
    return points


def _build_base_zone(df: pd.DataFrame) -> list[dict]:
    high_col = "high_range" if "high_range" in df.columns else "highRange" if "highRange" in df.columns else None
    low_col = "low_range" if "low_range" in df.columns else "lowRange" if "lowRange" in df.columns else None
    tight_col = "base_tight" if "base_tight" in df.columns else "baseTight" if "baseTight" in df.columns else None

    if high_col is None or low_col is None:
        return []

    zones = []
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


def _build_markers(df: pd.DataFrame) -> list[dict]:
    """
    Chỉ ngày buy/sell thực thi mới có price.
    Marker loại tín hiệu vẫn hiện số + mũi tên, nhưng price = None nếu không phải ngày vào/ra lệnh.
    """
    markers = []

    def add_marker(time, side, color, digit, signal_code, price, anchor_price):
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

        # Theo AFL:
        # - Buy day -> entry giá tại cây Buy
        # - Sell day -> exit giá tại cây Sell, thực tế dùng Close của chính cây sell
        buy_marker_price = (entry_price if entry_price is not None else close_price) if buy_exec else None
        sell_marker_price = close_price if sell_exec else None

        # ===== BUY #1 =====
        buy1_any = (
            _bool_cell(row, "buy1")
            or _bool_cell(row, "buyFromMA20", "buy_from_ma20")
            or _bool_cell(row, "buyFromMA50", "buy_from_ma50")
            or _bool_cell(row, "buyOnCrossTrailAFL", "buy_on_cross_trail")
        )
        if buy1_any:
            add_marker(time, "BUY", "#22c55e", "1", "BUY1", buy_marker_price, low_price)

        # ===== BUY #2 =====
        if _bool_cell(row, "buyPP", "buy_pp", "buyPPShort"):
            add_marker(time, "BUY", "#2563eb", "2", "BUY2", buy_marker_price, low_price)

        # ===== BUY #3 tím =====
        if _bool_cell(row, "firstBreakout", "first_breakout", "firstBreakoutShort"):
            add_marker(time, "BUY", "#9333ea", "3", "BUY3_BREAKOUT", buy_marker_price, low_price)

        # ===== BUY #3 vàng =====
        if _bool_cell(row, "buyCondition", "buy_condition", "buyConditionShort"):
            add_marker(time, "BUY", "#eab308", "3", "BUY3_PIVOT", buy_marker_price, low_price)

        # ===== SELL #1 =====
        if _bool_cell(row, "sell1", "sell1Short"):
            add_marker(time, "SELL", "#dc2626", "1", "SELL1", sell_marker_price, high_price)

        # ===== SELL #2 =====
        if _bool_cell(row, "sell2", "sell2Short"):
            add_marker(time, "SELL", "#b91c1c", "2", "SELL2", sell_marker_price, high_price)

    return markers

def get_stock_chart_payload(
    symbol: str,
    mode: str = "mid",
    timeframe: str = "D",
    current_overlay: dict[str, Any] | None = None,
) -> dict:
    symbol = _normalize_chart_symbol(symbol)
    timeframe = timeframe.upper()

    market = Market()

    interval_map = {
        "D": "1D",
        "W": "1W",
        "M": "1M",
    }
    interval = interval_map.get(timeframe, "1D")
    start = _get_history_start(timeframe)

    if current_overlay and timeframe in {"W", "M"}:
        # W/M realtime: lấy D từ Vnstock, patch current D từ DNSE, sau đó resample.
        raw_df = _load_ohlcv(
            market=market,
            symbol=symbol,
            start=start,
            interval="1D",
        )
        daily_df = _normalize_ohlcv(raw_df)
        daily_df = _apply_current_daily_overlay(daily_df, current_overlay)
        df = _resample_ohlcv(daily_df, timeframe)
    else:
        raw_df = _load_ohlcv(
            market=market,
            symbol=symbol,
            start=start,
            interval=interval,
        )

        df = _normalize_ohlcv(raw_df)

        if current_overlay and timeframe == "D":
            df = _apply_current_daily_overlay(df, current_overlay)

    if mode == "short":
        engine_df = run_short_term_engine(df)
    elif mode == "mid":
        engine_df = run_mid_term_engine(df)
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    snapshot = build_signal_snapshot_from_engine(engine_df, mode=mode)

    bars = _build_bars(engine_df, mode=mode)

    ma_lines = {
        "ma10": _build_line(engine_df, "ma10"),
        "ma20": _build_line(engine_df, "ma20"),
        "ma50": _build_line(engine_df, "ma50"),
        "ma150": _build_line(engine_df, "ma150"),
        "ma200": _build_line(engine_df, "ma200"),
    }

    trailing_col = "trailing_stop" if "trailing_stop" in engine_df.columns else "trailStopLevel" if "trailStopLevel" in engine_df.columns else None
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

    return {
        "symbol": symbol,
        "mode": mode,
        "timeframe": timeframe,
        "source": "vnstock_data_market",
        "runtime_source": "vnstock_first_dnse_overlay" if current_overlay else "vnstock_first",
        "has_current_overlay": bool(current_overlay),
        "current_overlay": {
            "enabled": bool(current_overlay),
            "source": current_overlay.get("source") if current_overlay else None,
            "time": current_overlay.get("time") if current_overlay else None,
        },
        "bars": bars,
        "ma_lines": ma_lines,
        "trailing_stop": trailing_stop,
        "base_zone": base_zone,
        "markers": markers,
        "current_position": current_position,
        "target_levels": target_levels,
    }