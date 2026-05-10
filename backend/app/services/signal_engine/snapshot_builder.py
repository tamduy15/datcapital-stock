from __future__ import annotations

import math
from typing import Any

import pandas as pd

from app.services.signal_engine.afl_port_short_term import run_short_term_engine
from app.services.signal_engine.afl_port_mid_term import run_mid_term_engine
from app.services.signal_engine.target_stoploss import build_trade_levels


def _clean_scalar(value: Any):
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None

    return value


def _clean_text(value: Any) -> str | None:
    value = _clean_scalar(value)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _bool_cell(row: pd.Series, *keys: str) -> bool:
    for key in keys:
        if key in row:
            value = row.get(key)
            value = _clean_scalar(value)
            if value is None:
                continue
            return bool(value)
    return False


def _infer_last_signal_from_row(row: pd.Series) -> tuple[str | None, str | None]:
    buy1_any = (
        _bool_cell(row, "buy1")
        or _bool_cell(row, "buyFromMA20", "buy_from_ma20")
        or _bool_cell(row, "buyFromMA50", "buy_from_ma50")
        or _bool_cell(row, "buyOnCrossTrailAFL", "buy_on_cross_trail")
    )
    if buy1_any:
        return "BUY1", "BUY"

    if _bool_cell(row, "buyPP", "buy_pp", "buyPPShort"):
        return "BUY2", "BUY"

    if _bool_cell(row, "firstBreakout", "first_breakout", "firstBreakoutShort"):
        return "BUY3", "BUY"

    if _bool_cell(row, "buyCondition", "buy_condition", "buyConditionShort"):
        return "BUY3", "BUY"

    if _bool_cell(row, "sell1", "sell1Short"):
        return "SELL1", "SELL"

    if _bool_cell(row, "sell2", "sell2Short"):
        return "SELL2", "SELL"

    return None, None


def _infer_last_signal_from_engine_df(engine_df: pd.DataFrame) -> tuple[str | None, str | None]:
    for i in range(len(engine_df) - 1, -1, -1):
        row = engine_df.iloc[i]
        signal_code, signal_side = _infer_last_signal_from_row(row)
        if signal_code:
            return signal_code, signal_side
    return None, None


def _infer_state_signal(candle_state: str | None, holding: bool) -> tuple[str | None, str | None]:
    if candle_state:
        state = candle_state.upper()

        if state.startswith("BUY"):
            if holding:
                return "BUY_HOLD", "BUY"
            return "BUY_IDLE", "BUY"

        if state.startswith("SELL"):
            if holding:
                return "SELL_HOLD", "SELL"
            return "SELL_IDLE", "SELL"

    if holding:
        return "BUY_HOLD", "BUY"

    return None, None


def build_signal_snapshot_from_engine(engine_df: pd.DataFrame, mode: str) -> dict:
    if engine_df.empty:
        return {
            "mode": mode,
            "signal_code": None,
            "signal_side": None,
            "last_signal_label": None,
            "last_signal_code": None,
            "candle_state": None,
            "holding": False,
            "entry_price": None,
            "stop_loss": None,
            "target1": None,
            "target2": None,
            "target3": None,
            "target4": None,
            "trailing_stop": None,
        }

    last = engine_df.iloc[-1]

    candle_state = _clean_text(last.get("candle_state"))
    holding = bool(_clean_scalar(last.get("holding")) or False)

    raw_signal_code = _clean_text(last.get("signal_code"))
    raw_signal_side = _clean_text(last.get("signal_side"))

    backscan_signal_code, backscan_signal_side = _infer_last_signal_from_engine_df(engine_df)
    state_signal_code, state_signal_side = _infer_state_signal(candle_state, holding)

    signal_code = raw_signal_code or backscan_signal_code or state_signal_code
    signal_side = raw_signal_side or backscan_signal_side or state_signal_side

    entry_price = _clean_scalar(last.get("entry_price"))
    trailing_stop = _clean_scalar(last.get("trailing_stop"))

    levels = build_trade_levels(entry_price)

    return {
        "mode": mode,
        "signal_code": signal_code,
        "signal_side": signal_side,
        "last_signal_label": signal_code,
        "last_signal_code": signal_code,
        "candle_state": candle_state,
        "holding": holding,
        "entry_price": levels["entry_price"],
        "stop_loss": levels["stop_loss"],
        "target1": levels["target1"],
        "target2": levels["target2"],
        "target3": levels["target3"],
        "target4": levels["target4"],
        "trailing_stop": trailing_stop,
    }


def build_signal_snapshot(df: pd.DataFrame, mode: str) -> dict:
    if mode == "short":
        out = run_short_term_engine(df)
    elif mode == "mid":
        out = run_mid_term_engine(df)
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    return build_signal_snapshot_from_engine(out, mode=mode)