from __future__ import annotations

import numpy as np
import pandas as pd


def _cross_above(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a > b) & (a.shift(1) <= b.shift(1))


def _cross_below(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a < b) & (a.shift(1) >= b.shift(1))


def _bars_since(condition: pd.Series) -> pd.Series:
    result = []
    last_true = -1
    for i, val in enumerate(condition.fillna(False).astype(bool).tolist()):
        if val:
            last_true = i
            result.append(0)
        else:
            result.append(i - last_true if last_true >= 0 else np.nan)
    return pd.Series(result, index=condition.index, dtype="float64")


def run_short_term_engine(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy().reset_index(drop=True)

    C = out["close"]
    H = out["high"]
    L = out["low"]
    V = out["volume"]

    out["ma10"] = C.rolling(10).mean()
    out["ma20"] = C.rolling(20).mean()
    out["ma50"] = C.rolling(50).mean()
    out["ma150"] = C.rolling(150).mean()
    out["ma200"] = C.rolling(200).mean()

    MA10 = out["ma10"]
    MA20 = out["ma20"]
    MA50 = out["ma50"]
    MA150 = out["ma150"]
    MA200 = out["ma200"]

    out["pinbar"] = (C - L) > 0.5 * (H - L)

    out["uptrend"] = ((C > MA20) & (MA20 > MA50)) | ((C > MA50) & (MA50 > MA200))
    out["trendOK"] = ((C > MA50) & (MA50 > MA150)) | ((C > MA50) & (MA50 > MA200))

    out["vol_avg15"] = V.rolling(15).mean()
    out["vol_cond"] = V > out["vol_avg15"]

    out["dip_to_ma10"] = (C.shift(1) < MA10.shift(1)) & (C > MA10) & (C > MA20)
    out["dip_to_ma20"] = (C.shift(1) < MA20.shift(1)) & (C > MA20)
    out["dip_to_ma50"] = (C.shift(1) < MA50.shift(1)) & (C > MA50)

    out["touch_bounce_ma10"] = (L <= MA10) & (C > MA10) & (C > MA20)
    out["touch_bounce_ma20"] = (L <= MA20) & (C > MA20)
    out["touch_bounce_ma50"] = (L <= MA50) & (C > MA50)

    out["buy1"] = (
        (
            (
                ((out["dip_to_ma10"] | out["touch_bounce_ma10"]) & (MA10 > MA20))
                | out["dip_to_ma20"]
                | out["touch_bounce_ma20"]
            )
            & out["uptrend"]
        )
        | out["dip_to_ma50"]
        | out["touch_bounce_ma50"]
    ) & out["pinbar"]

    # Pocket Pivot
    down_vols = []
    for n in range(1, 11):
        cond = C.shift(n) < C.shift(n + 1)
        down_vols.append(np.where(cond, V.shift(n), 0))

    pp0 = np.logical_and.reduce([V > pd.Series(arr, index=out.index) for arr in down_vols])
    pp1 = C > C.shift(1)
    pp2 = (
        ((L <= (MA10 + 0.01 * MA10)) | (C.shift(1) < MA10))
        & (C >= MA50)
        & (C > MA10)
    )
    pp3 = (
        ((L <= MA50) & (C > MA50))
        | ((C.shift(1) <= MA50) & (C >= MA50))
    ) & (MA50 >= MA200)
    pp4 = V > 20000

    out["buy_pp"] = ( (pp0 & pp1 & pp2 & pp4) | (pp0 & pp1 & pp3 & pp4) ) & out["pinbar"]

    # VCP / breakout
    period = 25
    high_base = H.rolling(period).max().shift(1)
    low_base = L.rolling(period).min()

    out["high_range"] = high_base
    out["low_range"] = low_base

    range_ = high_base - low_base
    out["base_tight"] = (range_ / low_base) < 0.15

    max_ext_pct = 20.0
    dist_from_ma20 = (C - MA20) / MA20 * 100.0
    cond_not_extended = dist_from_ma20 <= max_ext_pct

    avg_vol = V.rolling(15).mean()
    breakout = (C > high_base) & (V > avg_vol)
    bars_since_close_below_highbase = _bars_since(C <= high_base)

    out["first_breakout"] = (
        breakout
        & (bars_since_close_below_highbase > 0)
        & (bars_since_close_below_highbase < 3)
        & out["pinbar"]
        & cond_not_extended
        & (C > MA50)
    )

    out["buy_condition"] = out["base_tight"] & out["first_breakout"] & out["trendOK"]

    out["buy_raw"] = out["buy1"] | out["buy_pp"] | out["first_breakout"] | out["buy_condition"]

    # Sell logic
    cond_above_ma10 = C > MA10
    hold_ma10_7weeks = cond_above_ma10.rolling(35).min().fillna(0).astype(bool)
    sell_action = _cross_below(C, MA10)
    trend_uptrend = (MA20.shift(1) >= MA50.shift(1)) & (MA10.shift(1) >= MA20.shift(1))
    sell_super_uptrend = sell_action & hold_ma10_7weeks.shift(1).fillna(False) & trend_uptrend

    sell_raw = _cross_below(C, MA20) | _cross_below(C, MA50) | sell_super_uptrend

    buy = pd.Series(False, index=out.index)
    sell = pd.Series(False, index=out.index)
    in_trade = False
    entry_price = pd.Series(np.nan, index=out.index)

    current_entry = np.nan
    for i in range(len(out)):
        if (not in_trade) and bool(out.loc[i, "buy_raw"]):
            buy.loc[i] = True
            in_trade = True
            current_entry = float(C.loc[i])
        elif in_trade and bool(sell_raw.loc[i]):
            sell.loc[i] = True
            in_trade = False

        if in_trade:
            entry_price.loc[i] = current_entry

    sell_on_ma20 = _cross_below(C, MA20)
    sell_on_ma50 = _cross_below(C, MA50)

    out["sell1"] = (sell_on_ma20 & (MA20 > MA50)) | (sell_on_ma50 & (MA50 > MA20)) | sell_super_uptrend
    out["sell2"] = (sell_on_ma20 & (MA20 < MA50)) | (sell_on_ma50 & (MA50 < MA20))

    sell_condition = out["sell1"] | out["sell2"]

    # final sell series should include sell condition
    sell = sell | sell_condition

    holding = pd.Series(False, index=out.index)
    in_trade = False
    current_entry = np.nan

    for i in range(len(out)):
        if bool(buy.loc[i]) and not in_trade:
            in_trade = True
            current_entry = float(C.loc[i])
        elif bool(sell.loc[i]) and in_trade:
            in_trade = False

        holding.loc[i] = in_trade
        if in_trade:
            entry_price.loc[i] = current_entry

    out["buy"] = buy
    out["sell"] = sell
    out["holding"] = holding
    out["entry_price"] = entry_price
    out["trailing_stop"] = np.nan  # short-term AFL này chưa có trailing stop riêng

    # signal code theo đúng màu / loại marker
    signal_code = pd.Series([None] * len(out), dtype="object")
    signal_side = pd.Series([None] * len(out), dtype="object")

    signal_code[out["buy1"]] = "BUY1"
    signal_side[out["buy1"]] = "BUY"

    signal_code[out["buy_pp"]] = "BUY2"
    signal_side[out["buy_pp"]] = "BUY"

    # firstBreakout tím, BuyCondition vàng
    signal_code[out["first_breakout"]] = "BUY3_PURPLE"
    signal_side[out["first_breakout"]] = "BUY"

    signal_code[out["buy_condition"]] = "BUY3_GOLD"
    signal_side[out["buy_condition"]] = "BUY"

    signal_code[out["sell1"]] = "SELL1"
    signal_side[out["sell1"]] = "SELL"

    signal_code[out["sell2"]] = "SELL2"
    signal_side[out["sell2"]] = "SELL"

    out["signal_code"] = signal_code
    out["signal_side"] = signal_side

    out["candle_state"] = np.where(out["holding"] | out["buy"], "BUY_ZONE", "SELL_ZONE")

    return out