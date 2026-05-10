
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class SignalConfig:
    base_period: int = 25
    tight_range_pct: float = 15.0
    volume_breakout_factor: float = 1.0
    trailing_stop_pct: float = 7.0
    max_extension_from_ma20_pct: float = 20.0
    min_volume_pp: float = 20000.0

    stop_loss_pct: float = 7.0
    target1_pct: float = 10.0
    target2_pct: float = 15.0
    target3_pct: float = 25.0
    target4_pct: float = 40.0

def _safe_div(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    den = denominator.replace(0, np.nan)
    return numerator / den
    
def _sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(period, min_periods=period).mean()


def _cross_above(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a > b) & (a.shift(1) <= b.shift(1))


def _cross_below(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a < b) & (a.shift(1) >= b.shift(1))


def _bars_since(condition: pd.Series) -> pd.Series:
    out: list[float] = []
    last_true_index: int | None = None

    for i, value in enumerate(condition.fillna(False).astype(bool).tolist()):
        if value:
            last_true_index = i
            out.append(0.0)
        else:
            if last_true_index is None:
                out.append(math.inf)
            else:
                out.append(float(i - last_true_index))

    return pd.Series(out, index=condition.index, dtype="float64")


def _flip_like_amibroker(buy: list[bool], sell: list[bool]) -> list[bool]:
    """
    Bám đúng tinh thần chart Wyckoff AmiBroker:
    StatusHold = Flip(Buy, Sell)
    CandleColor = IIf(StatusHold OR Buy, green, red)
    """
    holding = False
    out: list[bool] = []

    for i in range(len(buy)):
        if buy[i]:
            holding = True

        current_hold = holding

        if sell[i]:
            current_hold = False
            holding = False

        out.append(current_hold)

    return out

def _build_short_term_state(
    c: pd.Series,
    h: pd.Series,
    l: pd.Series,
    v: pd.Series,
    ma10: pd.Series,
    ma20: pd.Series,
    ma50: pd.Series,
    ma150: pd.Series,
    ma200: pd.Series,
    pin_bar: pd.Series,
) -> dict[str, pd.Series]:
    """
    Bám đúng AFL short-term:
    - BuyRaw = Buy1 OR BuyPP OR firstBreakout OR BuyCondition
    - SellRaw = Cross(MA20, C) OR Cross(MA50, C) OR SellSUPERUPTREND
    - Có target/stoploss riêng:
      SL -7%, T1 +10%, T2 +15%, T3 +25%, T4 +40%
    """

    # --- Trend / Volume ---
    uptrend = ((c > ma20) & (ma20 > ma50)) | ((c > ma50) & (ma50 > ma200))
    trend_ok = ((c > ma50) & (ma50 > ma150)) | ((c > ma50) & (ma50 > ma200))
    vol_avg15 = _sma(v, 15)
    vol_cond = v > vol_avg15

    # --- Buy1 đúng AFL ---
    dip_to_ma10 = (c.shift(1) < ma10.shift(1)) & (c > ma10) & (c > ma20)
    dip_to_ma20 = (c.shift(1) < ma20.shift(1)) & (c > ma20)
    dip_to_ma50 = (c.shift(1) < ma50.shift(1)) & (c > ma50)

    touch_and_bounce_ma10 = (l <= ma10) & (c > ma10) & (c > ma20)
    touch_and_bounce_ma20 = (l <= ma20) & (c > ma20)
    touch_and_bounce_ma50 = (l <= ma50) & (c > ma50)

    buy1 = (
        (
            (
                (((dip_to_ma10 | touch_and_bounce_ma10) & (ma10 > ma20)) | dip_to_ma20 | touch_and_bounce_ma20)
                & uptrend
            )
            | dip_to_ma50
            | touch_and_bounce_ma50
        )
        & pin_bar
    ).fillna(False)

    # --- Pocket Pivot đúng AFL short-term ---
    down_vols = []
    for n in range(1, 11):
        down_vol = np.where(c.shift(n) < c.shift(n + 1), v.shift(n), 0.0)
        down_vols.append(pd.Series(down_vol, index=c.index))

    pp0 = pd.Series(True, index=c.index)
    for dv in down_vols:
        pp0 = pp0 & (v > dv)

    pp1 = c > c.shift(1)
    pp2 = ((l <= (ma10 + 0.01 * ma10)) | (c.shift(1) < ma10)) & (c >= ma50) & (c > ma10)
    pp3 = (((l <= ma50) & (c > ma50)) | ((c.shift(1) <= ma50) & (c >= ma50))) & (ma50 >= ma200)
    pp4 = v > 20000
    buy_pp = ((pp0 & pp1 & pp2 & pp4) | (pp0 & pp1 & pp3 & pp4)) & pin_bar

    # --- VCP / breakout đúng AFL short-term ---
    period = 25
    high_base = h.rolling(period, min_periods=period).max().shift(1)
    low_base = l.rolling(period, min_periods=period).min()
    range_base = high_base - low_base
    base_tight = _safe_div(range_base, low_base) < 0.15

    dist_from_ma20 = _safe_div(c - ma20, ma20) * 100.0
    cond_not_extended = dist_from_ma20 <= 20.0

    avg_vol = _sma(v, 15)
    breakout = (c > high_base) & (v > avg_vol)
    bars_since_close_le_highbase = _bars_since(c <= high_base)

    first_breakout = (
        breakout
        & (bars_since_close_le_highbase > 0)
        & (bars_since_close_le_highbase < 3)
        & pin_bar
        & cond_not_extended
        & (c > ma50)
    ).fillna(False)

    buy_condition = (base_tight & first_breakout & trend_ok).fillna(False)

    # --- BuyRaw đúng AFL ---
    buy_raw = (buy1 | buy_pp | first_breakout | buy_condition).fillna(False)

    # --- SellRaw đúng AFL ---
    cond_above_ma10 = c > ma10
    hold_ma10_7weeks = cond_above_ma10.rolling(35, min_periods=35).min().fillna(0).astype(bool)
    sell_action = _cross_below(c, ma10)
    trend_uptrend = (ma20.shift(1) >= ma50.shift(1)) & (ma10.shift(1) >= ma20.shift(1))
    sell_super_uptrend = (sell_action & hold_ma10_7weeks.shift(1).fillna(False) & trend_uptrend).fillna(False)

    sell_raw = (_cross_below(c, ma20) | _cross_below(c, ma50) | sell_super_uptrend).fillna(False)

    # --- TARGET / STOPLOSS đúng AFL ---
    buy_short = np.zeros(len(c), dtype=bool)
    sell_short = np.zeros(len(c), dtype=bool)

    stop_loss_short = np.full(len(c), np.nan, dtype=float)
    target1_short = np.full(len(c), np.nan, dtype=float)
    target2_short = np.full(len(c), np.nan, dtype=float)
    target3_short = np.full(len(c), np.nan, dtype=float)
    target4_short = np.full(len(c), np.nan, dtype=float)

    entry_price_short = np.full(len(c), np.nan, dtype=float)
    exit_price_short = np.full(len(c), np.nan, dtype=float)

    in_trade_short = False
    current_entry_price = np.nan

    buy_raw_values = buy_raw.to_numpy(dtype=bool)
    sell_raw_values = sell_raw.to_numpy(dtype=bool)
    close_values = c.to_numpy(dtype=float)

    for i in range(len(c)):
        if (not in_trade_short) and buy_raw_values[i]:
            buy_short[i] = True
            in_trade_short = True
            current_entry_price = close_values[i]

            entry_price_short[i] = current_entry_price
            stop_loss_short[i] = current_entry_price * 0.93
            target1_short[i] = current_entry_price * 1.10
            target2_short[i] = current_entry_price * 1.15
            target3_short[i] = current_entry_price * 1.25
            target4_short[i] = current_entry_price * 1.40

        elif in_trade_short:
            entry_price_short[i] = current_entry_price
            stop_loss_short[i] = stop_loss_short[i - 1]
            target1_short[i] = target1_short[i - 1]
            target2_short[i] = target2_short[i - 1]
            target3_short[i] = target3_short[i - 1]
            target4_short[i] = target4_short[i - 1]

            if sell_raw_values[i] or (close_values[i] < stop_loss_short[i]):
                sell_short[i] = True
                exit_price_short[i] = close_values[i]
                in_trade_short = False

    # --- Sell1 / Sell2 đúng AFL short-term ---
    sell_on_ma20 = _cross_below(c, ma20).fillna(False)
    sell_on_ma50 = _cross_below(c, ma50).fillna(False)

    sell1_short = ((sell_on_ma20 & (ma20 > ma50)) | (sell_on_ma50 & (ma50 > ma20)) | sell_super_uptrend).fillna(False)
    sell2_short = ((sell_on_ma20 & (ma20 < ma50)) | (sell_on_ma50 & (ma50 < ma20))).fillna(False)
    sell_condition_short = (sell1_short | sell2_short).fillna(False)

    # --- Hold / Candle color đúng AFL chart short-term ---
    status_hold_short = _flip_like_amibroker(
        buy_short.tolist(),
        sell_short.tolist(),
    )
    candle_color_short = [1 if (status_hold_short[i] or buy_short[i]) else 0 for i in range(len(c))]

    current_pnl_short = np.where(
        pd.Series(status_hold_short, index=c.index) | pd.Series(buy_short, index=c.index),
        ((c - pd.Series(entry_price_short, index=c.index)) / pd.Series(entry_price_short, index=c.index)) * 100.0,
        ((pd.Series(exit_price_short, index=c.index) - pd.Series(entry_price_short, index=c.index)) / pd.Series(entry_price_short, index=c.index)) * 100.0,
    )

    return {
        "buy1Short": buy1.astype(bool),
        "buyPPShort": buy_pp.astype(bool),
        "firstBreakoutShort": first_breakout.astype(bool),
        "buyConditionShort": buy_condition.astype(bool),
        "buyRawShort": buy_raw.astype(bool),

        "buyShortAFL": pd.Series(buy_short, index=c.index, dtype=bool),
        "sellShortAFL": pd.Series(sell_short, index=c.index, dtype=bool),
        "statusHoldShortAFL": pd.Series(status_hold_short, index=c.index, dtype=bool),
        "candleColorShortAFL": pd.Series(candle_color_short, index=c.index, dtype="int64"),

        "sell1Short": sell1_short.astype(bool),
        "sell2Short": sell2_short.astype(bool),
        "sellSuperUptrend": sell_super_uptrend.astype(bool),
        "sellConditionShort": sell_condition_short.astype(bool),

        "uptrendShort": uptrend.fillna(False).astype(bool),
        "trendOKShort": trend_ok.fillna(False).astype(bool),
        "volCondShort": vol_cond.fillna(False).astype(bool),
        "pinBarShort": pin_bar.fillna(False).astype(bool),

        "highBaseShort": high_base,
        "lowBaseShort": low_base,
        "baseTightShort": base_tight.fillna(False).astype(bool),

        "entryPriceShort": pd.Series(entry_price_short, index=c.index),
        "exitPriceShort": pd.Series(exit_price_short, index=c.index),
        "stopLossShort": pd.Series(stop_loss_short, index=c.index),
        "target1Short": pd.Series(target1_short, index=c.index),
        "target2Short": pd.Series(target2_short, index=c.index),
        "target3Short": pd.Series(target3_short, index=c.index),
        "target4Short": pd.Series(target4_short, index=c.index),
        "currentPnLShortPct": pd.Series(current_pnl_short, index=c.index),
    }

def _build_rs_state(c: pd.Series, benchmark_close: pd.Series | None, rs_period: int = 25) -> dict[str, pd.Series]:
    """
    Bám section: SO SANH SUC MANH VS VNINDEX.
    RS = ROC(C, 25) - ROC(IndexClose, 25)
    """
    if benchmark_close is None or len(benchmark_close) != len(c):
        empty_bool = pd.Series(False, index=c.index, dtype=bool)
        empty_float = pd.Series(np.nan, index=c.index, dtype="float64")
        empty_int = pd.Series(0, index=c.index, dtype="int64")
        return {
            "rsLine": empty_float,
            "rsStrong": empty_bool,
            "rsCrossUp": empty_bool,
            "leaderScore": empty_int,
            "breakout5w": empty_bool,
            "breakout52w": empty_bool,
            "ssDinh52w": empty_bool,
            "ssDay52w": empty_bool,
        }

    stock_roc = ((c / c.shift(rs_period)) - 1.0) * 100.0
    bench_roc = ((benchmark_close / benchmark_close.shift(rs_period)) - 1.0) * 100.0
    rs = stock_roc - bench_roc

    rs_strong = (rs > 0).fillna(False)
    rs_cross_up = _cross_above(rs, pd.Series(0.0, index=c.index))

    ma20 = _sma(c, 20)
    ma50 = _sma(c, 50)
    ma150 = _sma(c, 150)
    ma200 = _sma(c, 200)
    uptrend = ((c > ma50) & (ma50 > ma150)) | ((c > ma50) & (ma50 > ma200))
    uptrend_nganhan = (c > ma20) & (ma20 > ma50)

    avg_vol = _sma(pd.Series(np.ones(len(c)), index=c.index), 1)  # scaffold, overridden in main
    breakout5w = pd.Series(False, index=c.index, dtype=bool)
    breakout52w = pd.Series(False, index=c.index, dtype=bool)

    high52 = c.rolling(252, min_periods=1).max().shift(1)
    low52 = c.rolling(252, min_periods=1).min().shift(1)
    pct_from_high = ((c - high52) / high52) * 100.0
    pct_from_low = ((c - low52) / low52) * 100.0

    ss_dinh52w = (pct_from_high >= -15).fillna(False)
    ss_day52w = (pct_from_low >= 30).fillna(False)
    breakout52w = (c > high52).fillna(False)

    leader_score = (
        ss_dinh52w.astype(int) * 10
        + ss_day52w.astype(int) * 10
        + uptrend.fillna(False).astype(int) * 20
        + rs_strong.astype(int) * 20
        + uptrend_nganhan.fillna(False).astype(int) * 20
    )

    return {
        "rsLine": rs,
        "rsStrong": rs_strong.astype(bool),
        "rsCrossUp": rs_cross_up.fillna(False).astype(bool),
        "leaderScore": leader_score.astype("int64"),
        "breakout5w": breakout5w.astype(bool),
        "breakout52w": breakout52w.astype(bool),
        "ssDinh52w": ss_dinh52w.astype(bool),
        "ssDay52w": ss_day52w.astype(bool),
    }

def build_datcap_signals(df: pd.DataFrame, config: SignalConfig | None = None) -> pd.DataFrame:
    cfg = config or SignalConfig()

    required_cols = {"open", "high", "low", "close", "volume"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Thiếu cột OHLCV: {sorted(missing)}")

    result = df.copy().sort_index()

    o = result["open"].astype(float)
    h = result["high"].astype(float)
    l = result["low"].astype(float)
    c = result["close"].astype(float)
    v = result["volume"].astype(float)

    # =========================
    # Technical Indicators (bám AFL Wyckoff)
    # =========================
    high_range = h.rolling(cfg.base_period, min_periods=cfg.base_period).max().shift(1)
    low_range = l.rolling(cfg.base_period, min_periods=cfg.base_period).min()
    base_range = high_range - low_range
    base_tight = (base_range / low_range) < (cfg.tight_range_pct / 100.0)
    avg_vol = _sma(v, 15)

    ma10 = _sma(c, 10)
    ma20 = _sma(c, 20)
    ma50 = _sma(c, 50)
    ma150 = _sma(c, 150)
    ma200 = _sma(c, 200)

    trend_ok = ((c > ma50) & (ma50 > ma150)) | ((c > ma50) & (ma50 > ma200))
    pin_bar = (c - l) > 0.5 * (h - l)

    dist_from_ma20 = ((c - ma20) / ma20) * 100.0
    cond_not_extended = dist_from_ma20 <= cfg.max_extension_from_ma20_pct

    breakout = (c > high_range) & (v > cfg.volume_breakout_factor * avg_vol)

    # AmiBroker:
    # breakout AND BarsSince(Close <= highRange) > 0 AND < 3 AND PinBar AND Cond_NotExtended AND Close > MA50
    bars_since_close_below_highrange = _bars_since(c <= high_range)
    first_breakout = (
        breakout
        & (bars_since_close_below_highrange > 0)
        & (bars_since_close_below_highrange < 3)
        & pin_bar
        & cond_not_extended
        & (c > ma50)
    )

    buy_condition = base_tight & first_breakout & trend_ok

    cross_ma20 = _cross_above(c, ma20)
    touch_and_bounce_ma20 = (l <= ma20) & (c > ma20)
    buy_from_ma20 = (cross_ma20 | touch_and_bounce_ma20) & (c > ma20) & (ma20 > ma50) & pin_bar

    cross_ma50 = _cross_above(c, ma50)
    touch_and_bounce_ma50 = (l <= ma50) & (c > ma50)
    buy_from_ma50 = (cross_ma50 | touch_and_bounce_ma50) & (c > ma50) & pin_bar

    cross_trail_cond = (c > ma20) & (ma20 > ma50) & ((ma50 > ma200) | (ma50 > ma150))

    # =========================
    # Pocket Pivot (bám AFL)
    # =========================
    down_vols = []
    for n in range(1, 11):
        down_vol = np.where(c.shift(n) < c.shift(n + 1), v.shift(n), 0.0)
        down_vols.append(pd.Series(down_vol, index=c.index))

    pp0 = pd.Series(True, index=c.index)
    for dv in down_vols:
        pp0 = pp0 & (v > dv)

    pp1 = c > c.shift(1)
    pp2 = ((l <= (ma10 + 0.01 * ma10)) | (c.shift(1) < ma10)) & (c >= ma50) & (c > ma10)
    pp3 = (((l <= ma50) & (c > ma50)) | ((c.shift(1) <= ma50) & (c >= ma50))) & (ma50 >= ma200)
    pp4 = v > cfg.min_volume_pp

    buy_pp = ((pp0 & pp1 & pp2 & pp4) | (pp0 & pp1 & pp3 & pp4)) & pin_bar

    # =========================
    # Raw Buy theo AFL chart trung hạn
    # =========================
    buy_raw_afl = (buy_condition | buy_from_ma50 | buy_from_ma20 | first_breakout | buy_pp).fillna(False)

    # =========================
    # Manual Trailing Stop Logic (AFL raw chart)
    # =========================
    bar_count = len(result)

    buy_afl = np.zeros(bar_count, dtype=bool)
    buy_on_cross_trail_afl = np.zeros(bar_count, dtype=bool)
    trail_sell_afl = np.zeros(bar_count, dtype=bool)
    sell_afl = np.zeros(bar_count, dtype=bool)

    trail_stop_level = np.full(bar_count, np.nan)

    entry_price_arr = np.full(bar_count, np.nan)
    stop_loss_price_arr = np.full(bar_count, np.nan)
    target1_price_arr = np.full(bar_count, np.nan)
    target2_price_arr = np.full(bar_count, np.nan)
    target3_price_arr = np.full(bar_count, np.nan)
    target4_price_arr = np.full(bar_count, np.nan)
    trade_id_arr = np.full(bar_count, np.nan)

    in_trade = False
    highest_since_entry = 0.0
    current_entry_price = np.nan
    current_trade_id = 0

    close_values = c.to_numpy(dtype=float)
    buy_raw_values = buy_raw_afl.to_numpy(dtype=bool)
    cross_trail_values = cross_trail_cond.fillna(False).to_numpy(dtype=bool)

    for i in range(bar_count):
        if buy_raw_values[i] and not in_trade:
            buy_afl[i] = True
            in_trade = True
            highest_since_entry = close_values[i]
            current_entry_price = close_values[i]
            current_trade_id += 1

        elif (
            not in_trade
            and i > 0
            and not np.isnan(trail_stop_level[i - 1])
            and close_values[i] > trail_stop_level[i - 1]
            and close_values[i - 1] <= trail_stop_level[i - 1]
            and cross_trail_values[i]
        ):
            buy_on_cross_trail_afl[i] = True
            buy_afl[i] = True
            in_trade = True
            highest_since_entry = close_values[i]
            current_entry_price = close_values[i]
            current_trade_id += 1

        if in_trade:
            if close_values[i] > highest_since_entry:
                highest_since_entry = close_values[i]

            trail_stop_level[i] = highest_since_entry * (1.0 - cfg.trailing_stop_pct / 100.0)

            entry_price_arr[i] = current_entry_price
            stop_loss_price_arr[i] = current_entry_price * (1.0 - cfg.stop_loss_pct / 100.0)
            target1_price_arr[i] = current_entry_price * (1.0 + cfg.target1_pct / 100.0)
            target2_price_arr[i] = current_entry_price * (1.0 + cfg.target2_pct / 100.0)
            target3_price_arr[i] = current_entry_price * (1.0 + cfg.target3_pct / 100.0)
            target4_price_arr[i] = current_entry_price * (1.0 + cfg.target4_pct / 100.0)
            trade_id_arr[i] = current_trade_id

            if close_values[i] < trail_stop_level[i]:
                trail_sell_afl[i] = True
                sell_afl[i] = True
                in_trade = False

        else:
            if i > 0:
                trail_stop_level[i] = trail_stop_level[i - 1]

    status_hold_afl = _flip_like_amibroker(
        buy_afl.tolist(),
        sell_afl.tolist(),
    )
    candle_color_afl = [1 if (status_hold_afl[i] or buy_afl[i]) else 0 for i in range(bar_count)]
    candle_state_afl = ["BUY_HOLD" if x == 1 else "SELL_IDLE" for x in candle_color_afl]

    # =========================
    # Secondary sell arrays (phụ trợ, KHÃ”NG dùng tô màu chart)
    # =========================
    trail_series = pd.Series(trail_stop_level, index=result.index, dtype="float64")
    sell_on_trail = _cross_above(trail_series, c)
    sell_on_ma50 = _cross_above(ma50, c)

    sell1 = ((sell_on_trail & (trail_series > ma50)) | (sell_on_ma50 & (ma50 > trail_series))).fillna(False)
    sell2 = ((sell_on_trail & (trail_series < ma50)) | (sell_on_ma50 & (ma50 < trail_series))).fillna(False)

    # compat layer cho performance / recommendation
    # giữ sell_final riêng để các module khác dùng nếu muốn
    sell_final = (sell1 | sell2 | pd.Series(sell_afl, index=result.index)).fillna(False)

    # =========================
    # Short-term MA Trend AFL
    # =========================
    short_state = _build_short_term_state(
        c=c,
        h=h,
        l=l,
        v=v,
        ma10=ma10,
        ma20=ma20,
        ma50=ma50,
        ma150=ma150,
        ma200=ma200,
        pin_bar=pin_bar.fillna(False),
    )

    # =========================
    # RS vs VNINDEX (placeholder, benchmark inject ở main nếu cần)
    # =========================
    rs_state = _build_rs_state(c, benchmark_close=None, rs_period=25)
    # =========================
    # Build dataframe
    # =========================
    result["highRange"] = high_range
    result["lowRange"] = low_range
    result["baseRange"] = base_range
    result["baseTight"] = base_tight.fillna(False).astype(bool)

    result["avgVol"] = avg_vol

    result["ma10"] = ma10
    result["ma20"] = ma20
    result["ma50"] = ma50
    result["ma150"] = ma150
    result["ma200"] = ma200

    result["trendOK"] = trend_ok.fillna(False).astype(bool)
    result["pinBar"] = pin_bar.fillna(False).astype(bool)
    result["distFromMA20"] = dist_from_ma20
    result["condNotExtended"] = cond_not_extended.fillna(False).astype(bool)

    result["breakout"] = breakout.fillna(False).astype(bool)
    result["firstBreakout"] = first_breakout.fillna(False).astype(bool)
    result["buyCondition"] = buy_condition.fillna(False).astype(bool)

    result["crossMA20"] = cross_ma20.fillna(False).astype(bool)
    result["touchAndBounceMA20"] = touch_and_bounce_ma20.fillna(False).astype(bool)
    result["buyFromMA20"] = buy_from_ma20.fillna(False).astype(bool)

    result["crossMA50"] = cross_ma50.fillna(False).astype(bool)
    result["touchAndBounceMA50"] = touch_and_bounce_ma50.fillna(False).astype(bool)
    result["buyFromMA50"] = buy_from_ma50.fillna(False).astype(bool)

    result["crossTrailCond"] = cross_trail_cond.fillna(False).astype(bool)
    result["buyPP"] = buy_pp.fillna(False).astype(bool)

    # AFL raw chart state - nguồn chân lý cho web chart
    result["buyRawAFL"] = buy_raw_afl.astype(bool)
    result["buyAFL"] = pd.Series(buy_afl, index=result.index, dtype=bool)
    result["buyOnCrossTrailAFL"] = pd.Series(buy_on_cross_trail_afl, index=result.index, dtype=bool)
    result["trailSellAFL"] = pd.Series(trail_sell_afl, index=result.index, dtype=bool)
    result["sellAFL"] = pd.Series(sell_afl, index=result.index, dtype=bool)
    result["statusHoldAFL"] = pd.Series(status_hold_afl, index=result.index, dtype=bool)
    result["candleColorAFL"] = candle_color_afl
    result["candleStateAFL"] = candle_state_afl

    # compatibility với code hiện tại
    result["buyLoop"] = result["buyAFL"]
    result["buyCrossTrail"] = result["buyOnCrossTrailAFL"]
    result["sellTrail"] = result["trailSellAFL"]

    result["trailStopLevel"] = trail_series
    result["sell1"] = sell1.astype(bool)
    result["sell2"] = sell2.astype(bool)
    result["sell"] = sell_final.astype(bool)

    # để các module cũ còn chạy, nhưng chart phải dùng statusHoldAFL/candleStateAFL
    result["statusHold"] = result["statusHoldAFL"]
    result["candleState"] = result["candleStateAFL"]

    result["entryPrice"] = entry_price_arr
    result["stopLossPrice"] = stop_loss_price_arr
    result["target1Price"] = target1_price_arr
    result["target2Price"] = target2_price_arr
    result["target3Price"] = target3_price_arr
    result["target4Price"] = target4_price_arr
    result["tradeId"] = trade_id_arr

        # Short-term AFL state
    result["buy1Short"] = short_state["buy1Short"]
    result["buyShortAFL"] = short_state["buyShortAFL"]
    result["sellShortAFL"] = short_state["sellShortAFL"]
    result["statusHoldShortAFL"] = short_state["statusHoldShortAFL"]
    result["candleColorShortAFL"] = short_state["candleColorShortAFL"]
    result["sell1Short"] = short_state["sell1Short"]
    result["sell2Short"] = short_state["sell2Short"]
    result["sellSuperUptrend"] = short_state["sellSuperUptrend"]
    result["uptrendShort"] = short_state["uptrendShort"]
    result["volCondShort"] = short_state["volCondShort"]

    result["buyPPShort"] = short_state["buyPPShort"]
    result["firstBreakoutShort"] = short_state["firstBreakoutShort"]
    result["buyConditionShort"] = short_state["buyConditionShort"]
    result["buyRawShort"] = short_state["buyRawShort"]

    result["trendOKShort"] = short_state["trendOKShort"]
    result["pinBarShort"] = short_state["pinBarShort"]
    result["highBaseShort"] = short_state["highBaseShort"]
    result["lowBaseShort"] = short_state["lowBaseShort"]
    result["baseTightShort"] = short_state["baseTightShort"]
    result["sellConditionShort"] = short_state["sellConditionShort"]

    result["entryPriceShort"] = short_state["entryPriceShort"]
    result["exitPriceShort"] = short_state["exitPriceShort"]
    result["stopLossShort"] = short_state["stopLossShort"]
    result["target1Short"] = short_state["target1Short"]
    result["target2Short"] = short_state["target2Short"]
    result["target3Short"] = short_state["target3Short"]
    result["target4Short"] = short_state["target4Short"]
    result["currentPnLShortPct"] = short_state["currentPnLShortPct"]

    # RS default state (sẽ có route riêng tính chuậ©n với benchmark thậ­t)
    result["rsLine"] = rs_state["rsLine"]
    result["rsStrong"] = rs_state["rsStrong"]
    result["rsCrossUp"] = rs_state["rsCrossUp"]
    result["leaderScore"] = rs_state["leaderScore"]
    result["breakout5wRS"] = rs_state["breakout5w"]
    result["breakout52wRS"] = rs_state["breakout52w"]
    result["ssDinh52wRS"] = rs_state["ssDinh52w"]
    result["ssDay52wRS"] = rs_state["ssDay52w"]
    
    return result

