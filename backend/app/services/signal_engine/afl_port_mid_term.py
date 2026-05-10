from __future__ import annotations

import numpy as np
import pandas as pd

from app.services.signal_engine.datcap_signal_engine import build_datcap_signals


def run_mid_term_engine(df: pd.DataFrame) -> pd.DataFrame:
    """
    Mode trung hạn phải bám source of truth từ datcap_signal_engine.py
    vì file này đã có:
    - buyAFL
    - sellAFL
    - statusHoldAFL
    - candleStateAFL
    - trailStopLevel
    và ghi rõ chart phải dùng statusHoldAFL/candleStateAFL.
    """
    out = build_datcap_signals(df.copy())

    # Chuẩn hóa tên cột cho chart service hiện tại
    if "buyAFL" in out.columns:
        out["buy"] = out["buyAFL"].fillna(False).astype(bool)

    if "sellAFL" in out.columns:
        out["sell"] = out["sellAFL"].fillna(False).astype(bool)

    if "statusHoldAFL" in out.columns:
        out["holding"] = out["statusHoldAFL"].fillna(False).astype(bool)

    if "entryPrice" in out.columns:
        out["entry_price"] = out["entryPrice"]

    if "trailStopLevel" in out.columns:
        out["trailing_stop"] = out["trailStopLevel"]

    if "highRange" in out.columns:
        out["high_range"] = out["highRange"]

    if "lowRange" in out.columns:
        out["low_range"] = out["lowRange"]

    if "baseTight" in out.columns:
        out["base_tight"] = out["baseTight"].fillna(False).astype(bool)

    # candle state chuẩn AFL cho chart trung hạn
    if "candleStateAFL" in out.columns:
        out["candle_state"] = out["candleStateAFL"]
    else:
        out["candle_state"] = np.where(
            out.get("holding", pd.Series(False, index=out.index)).fillna(False)
            | out.get("buy", pd.Series(False, index=out.index)).fillna(False),
            "BUY_HOLD",
            "SELL_IDLE",
        )

    # signal_code / signal_side để marker builder dùng
    signal_code = pd.Series([None] * len(out), index=out.index, dtype="object")
    signal_side = pd.Series([None] * len(out), index=out.index, dtype="object")

    if "buyFromMA20" in out.columns:
        signal_code[out["buyFromMA20"].fillna(False)] = "BUY1_MA20"
        signal_side[out["buyFromMA20"].fillna(False)] = "BUY"

    if "buyFromMA50" in out.columns:
        signal_code[out["buyFromMA50"].fillna(False)] = "BUY1_MA50"
        signal_side[out["buyFromMA50"].fillna(False)] = "BUY"

    if "buyPP" in out.columns:
        signal_code[out["buyPP"].fillna(False)] = "BUY2"
        signal_side[out["buyPP"].fillna(False)] = "BUY"

    if "firstBreakout" in out.columns:
        signal_code[out["firstBreakout"].fillna(False)] = "BUY3_PURPLE"
        signal_side[out["firstBreakout"].fillna(False)] = "BUY"

    if "buyCondition" in out.columns:
        signal_code[out["buyCondition"].fillna(False)] = "BUY3_GOLD"
        signal_side[out["buyCondition"].fillna(False)] = "BUY"

    if "buyOnCrossTrailAFL" in out.columns:
        signal_code[out["buyOnCrossTrailAFL"].fillna(False)] = "BUY_CROSS_TRAIL"
        signal_side[out["buyOnCrossTrailAFL"].fillna(False)] = "BUY"

    if "sell1" in out.columns:
        signal_code[out["sell1"].fillna(False)] = "SELL1"
        signal_side[out["sell1"].fillna(False)] = "SELL"

    if "sell2" in out.columns:
        signal_code[out["sell2"].fillna(False)] = "SELL2"
        signal_side[out["sell2"].fillna(False)] = "SELL"

    out["signal_code"] = signal_code
    out["signal_side"] = signal_side

    return out