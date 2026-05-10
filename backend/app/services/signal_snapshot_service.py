from __future__ import annotations

from typing import Any

import pandas as pd
from vnstock_data import Market

from app.services.signal_engine.afl_port_mid_term import run_mid_term_engine
from app.services.signal_engine.afl_port_short_term import run_short_term_engine
from app.services.signal_engine.snapshot_builder import build_signal_snapshot_from_engine


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    try:
        return float(value)
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    text = str(value).strip()
    return text or None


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
    result = result.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)
    return result


def infer_action_from_snapshot(snapshot: dict) -> str:
    signal_code = (
        _safe_text(snapshot.get("signal_code"))
        or _safe_text(snapshot.get("last_signal_label"))
        or _safe_text(snapshot.get("last_signal_code"))
    )
    holding = bool(snapshot.get("holding") or False)

    if signal_code:
        upper = signal_code.upper()

        if upper == "BUY1":
            return "Có thể mua thăm dò"
        if upper == "BUY2":
            return "Có thể mua"
        if upper == "BUY3":
            return "Có thể mua khi xác nhận"
        if upper.startswith("SELL"):
            return "Giảm tỷ trọng"

    if holding:
        return "Tiếp tục nắm giữ"

    return "Tiếp tục theo dõi"


def map_signal_from_snapshot(snapshot: dict) -> str:
    signal_code = (
        _safe_text(snapshot.get("signal_code"))
        or _safe_text(snapshot.get("last_signal_label"))
        or _safe_text(snapshot.get("last_signal_code"))
    )
    holding = bool(snapshot.get("holding") or False)

    if signal_code:
        upper = signal_code.upper()

        if upper.startswith("SELL"):
            return "SELL"

        if upper.startswith("BUY"):
            if holding:
                return "HOLD"
            return "BUY"

    if holding:
        return "HOLD"

    return "HOLD"


def load_signal_snapshot(symbol: str, mode: str = "mid", timeframe: str = "D") -> dict:
    interval_map = {
        "D": "1D",
        "W": "1W",
        "M": "1M",
    }
    interval = interval_map.get(timeframe.upper(), "1D")

    market = Market()
    raw_df = market.equity(symbol.upper()).ohlcv(start="2016-01-01", interval=interval)
    df = _normalize_ohlcv(raw_df)

    if df.empty:
        return {}

    if mode == "short":
        engine_df = run_short_term_engine(df)
    else:
        engine_df = run_mid_term_engine(df)

    if engine_df is None or engine_df.empty:
        return {}

    snapshot = build_signal_snapshot_from_engine(engine_df, mode=mode)
    return snapshot or {}