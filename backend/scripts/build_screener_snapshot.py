from __future__ import annotations

import argparse
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from vnstock_data import Listing, Market

from app.db.repos.screener_snapshot_repo import upsert_screener_rows
from app.services.signal_engine.afl_port_mid_term import run_mid_term_engine
from app.services.signal_engine.afl_port_short_term import run_short_term_engine
from app.services.signal_engine.snapshot_builder import build_signal_snapshot_from_engine
from app.db.repos.company_reference_repo import upsert_company_reference_rows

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


def _safe_int(value: Any) -> int | None:
    value = _safe_float(value)
    if value is None:
        return None
    try:
        return int(value)
    except Exception:
        return None


def _scale_price(value: Any) -> float | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    return raw / 1000.0


def _normalize_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["time", "open", "high", "low", "close", "volume"])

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
        result["time"] = pd.to_datetime(result["time"], errors="coerce").dt.strftime("%Y-%m-%d")

    result = result.dropna(subset=["time", "open", "high", "low", "close"], how="any")
    result = result.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)
    return result


def _interval_from_timeframe(timeframe: str) -> str:
    tf = timeframe.upper()
    if tf == "D":
        return "1D"
    if tf == "W":
        return "1W"
    if tf == "M":
        return "1M"
    return "1D"


def _run_engine(df: pd.DataFrame, mode: str) -> pd.DataFrame:
    if mode == "short":
        return run_short_term_engine(df)
    return run_mid_term_engine(df)


def _ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def _cross_above(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a > b) & (a.shift(1) <= b.shift(1))


def _compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def _compute_macd(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    macd = _ema(close, 12) - _ema(close, 26)
    signal = _ema(macd, 9)
    return macd, signal


def _compute_bollinger(close: pd.Series, period: int = 20, num_std: float = 2.0):
    middle = close.rolling(period, min_periods=period).mean()
    std = close.rolling(period, min_periods=period).std()
    upper = middle + num_std * std
    lower = middle - num_std * std
    return middle, upper, lower


def _compute_psar(high: pd.Series, low: pd.Series, step: float = 0.02, max_step: float = 0.2) -> pd.Series:
    if len(high) < 2:
        return pd.Series(np.nan, index=high.index)

    psar = np.full(len(high), np.nan, dtype=float)
    bull = True
    af = step
    ep = high.iloc[0]
    psar[0] = low.iloc[0]

    for i in range(1, len(high)):
        prev_psar = psar[i - 1]

        if bull:
            psar[i] = prev_psar + af * (ep - prev_psar)
            psar[i] = min(psar[i], low.iloc[i - 1], low.iloc[i])

            if high.iloc[i] > ep:
                ep = high.iloc[i]
                af = min(af + step, max_step)

            if low.iloc[i] < psar[i]:
                bull = False
                psar[i] = ep
                ep = low.iloc[i]
                af = step
        else:
            psar[i] = prev_psar + af * (ep - prev_psar)
            psar[i] = max(psar[i], high.iloc[i - 1], high.iloc[i])

            if low.iloc[i] < ep:
                ep = low.iloc[i]
                af = min(af + step, max_step)

            if high.iloc[i] > psar[i]:
                bull = True
                psar[i] = ep
                ep = high.iloc[i]
                af = step

    return pd.Series(psar, index=high.index)


def _compute_ichimoku(high: pd.Series, low: pd.Series):
    tenkan = (high.rolling(9).max() + low.rolling(9).min()) / 2
    kijun = (high.rolling(26).max() + low.rolling(26).min()) / 2
    span_a = ((tenkan + kijun) / 2).shift(26)
    span_b = ((high.rolling(52).max() + low.rolling(52).min()) / 2).shift(26)
    return tenkan, kijun, span_a, span_b


def _avg_volume_bucket(avg_volume: float | None) -> str | None:
    if avg_volume is None:
        return None
    if avg_volume < 100_000:
        return "lt_100k"
    if avg_volume < 500_000:
        return "100k_500k"
    return "gte_500k"


def _resolve_display_price(quote_row: pd.Series | None) -> float | None:
    if quote_row is None:
        return None

    candidates = [
        _scale_price(quote_row.get("close_price")),
        _scale_price(quote_row.get("last_price")),
        _scale_price(quote_row.get("reference_price")),
        _scale_price(quote_row.get("open_price")),
        _scale_price(quote_row.get("high_price")),
        _scale_price(quote_row.get("low_price")),
        _scale_price(quote_row.get("ask_price_1")),
        _scale_price(quote_row.get("bid_price_1")),
    ]

    for value in candidates:
        if value is not None and value > 0:
            return value
    return None


def _has_any_true(series: pd.Series, lookback: int) -> bool:
    if series is None or series.empty:
        return False
    return bool(series.fillna(False).astype(bool).tail(lookback).any())


def _map_signal_from_snapshot(snapshot: dict) -> str:
    signal_code = _safe_text(
        snapshot.get("signal_code")
        or snapshot.get("last_signal_label")
        or snapshot.get("last_signal_code")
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


def _infer_action_from_snapshot(snapshot: dict) -> str:
    signal_code = _safe_text(
        snapshot.get("signal_code")
        or snapshot.get("last_signal_label")
        or snapshot.get("last_signal_code")
    )
    holding = bool(snapshot.get("holding") or False)

    if signal_code:
        upper = signal_code.upper()

        if upper == "BUY1":
            return "Có thể mua thăm dò"
        if upper == "BUY2":
            return "Có thể mua"
        if upper.startswith("BUY3"):
            return "Có thể mua khi xác nhận"
        if upper.startswith("SELL"):
            return "Giảm tỷ trọng"

    if holding:
        return "Tiếp tục nắm giữ"

    return "Tiếp tục theo dõi"


def _build_universe(exchange: str | None = None, limit: int | None = None) -> list[dict]:
    listing = Listing(source="vci")

    all_symbols_df = listing.all_symbols()
    by_exchange_df = listing.symbols_by_exchange()
    by_industry_df = listing.symbols_by_industries()

    all_symbols_df["symbol"] = all_symbols_df["symbol"].astype(str).str.upper().str.strip()
    by_exchange_df["symbol"] = by_exchange_df["symbol"].astype(str).str.upper().str.strip()
    by_industry_df["symbol"] = by_industry_df["symbol"].astype(str).str.upper().str.strip()

    industry_level4 = by_industry_df[by_industry_df["icb_level"] == 4][["symbol", "icb_name"]].rename(
        columns={"icb_name": "industry"}
    )
    industry_level2 = by_industry_df[by_industry_df["icb_level"] == 2][["symbol", "icb_name"]].rename(
        columns={"icb_name": "sector"}
    )

    merged = all_symbols_df.rename(columns={"organ_name": "company_name"}).merge(
        by_exchange_df[["symbol", "exchange", "organ_name", "type"]].rename(
            columns={"organ_name": "exchange_company_name"}
        ),
        on="symbol",
        how="left",
    )

    merged = merged.merge(industry_level4, on="symbol", how="left")
    merged = merged.merge(industry_level2, on="symbol", how="left")
    merged = merged.drop_duplicates(subset=["symbol"], keep="first").reset_index(drop=True)

    rows: list[dict] = []
    for _, row in merged.iterrows():
        symbol = _safe_text(row.get("symbol"))
        ex = _safe_text(row.get("exchange"))
        stock_type = _safe_text(row.get("type"))

        if not symbol or stock_type != "STOCK":
            continue
        if ex not in {"HSX", "HNX", "UPCOM"}:
            continue
        if len(symbol) > 5:
            continue
        if exchange and ex != exchange.upper():
            continue

        rows.append(
            {
                "symbol": symbol,
                "company_name": _safe_text(row.get("company_name")) or _safe_text(row.get("exchange_company_name")),
                "exchange": ex,
                "industry": _safe_text(row.get("industry")),
                "sector": _safe_text(row.get("sector")),
            }
        )

    if limit:
        rows = rows[:limit]

    return rows

def _build_reference_rows(universe: list[dict]) -> list[tuple]:
    rows: list[tuple] = []

    for meta in universe:
        symbol = _safe_text(meta.get("symbol"))
        if not symbol:
            continue

        rows.append(
            (
                symbol,
                _safe_text(meta.get("company_name")),
                _safe_text(meta.get("exchange")),
                _safe_text(meta.get("industry")),
                _safe_text(meta.get("sector")),
            )
        )

    return rows

def _resolve_last_signal_time_from_engine(
    engine_df: pd.DataFrame,
    buy_series: pd.Series,
    sell_series: pd.Series,
) -> pd.Timestamp | None:
    if engine_df is None or engine_df.empty:
        return None

    signal_points = (
        buy_series.fillna(False).astype(bool)
        | sell_series.fillna(False).astype(bool)
    )

    recent = engine_df.loc[signal_points]
    if recent.empty:
        return None

    value = recent.iloc[-1].get("time")
    try:
        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return None
        return parsed
    except Exception:
        return None

def build_snapshot_row(meta: dict, market: Market, mode: str, timeframe: str) -> tuple | None:
    symbol = meta["symbol"]

    interval = _interval_from_timeframe(timeframe)
    raw_df = market.equity(symbol).ohlcv(start="2016-01-01", interval=interval)
    df = _normalize_ohlcv(raw_df)

    min_bars = 220 if timeframe.upper() == "D" else 80
    if df.empty or len(df) < min_bars:
        return None

    engine_df = _run_engine(df, mode)
    if engine_df is None or engine_df.empty:
        return None

    snapshot = build_signal_snapshot_from_engine(engine_df, mode=mode)

    quote_df = market.equity(symbol).quote()
    quote_row = quote_df.iloc[0] if quote_df is not None and not quote_df.empty else None

    price = _resolve_display_price(quote_row)
    if price is None:
        price = _safe_float(df.iloc[-1].get("close"))

    reference_price = _scale_price(quote_row.get("reference_price")) if quote_row is not None else None
    if reference_price is None and len(df) >= 2:
        reference_price = _safe_float(df.iloc[-2].get("close"))

    change_value = None
    change_pct = None
    if price is not None and reference_price not in (None, 0):
        change_value = price - reference_price
        change_pct = (change_value / reference_price) * 100.0

    volume = _safe_int(quote_row.get("total_volume") if quote_row is not None else None)
    if volume is None:
        volume = _safe_int(df.iloc[-1].get("volume"))

    close = df["close"]
    high = df["high"]
    low = df["low"]
    last = engine_df.iloc[-1]

    ma20 = engine_df["ma20"] if "ma20" in engine_df.columns else close.rolling(20).mean()
    ma50 = engine_df["ma50"] if "ma50" in engine_df.columns else close.rolling(50).mean()
    ma150 = engine_df["ma150"] if "ma150" in engine_df.columns else close.rolling(150).mean()
    ma200 = engine_df["ma200"] if "ma200" in engine_df.columns else close.rolling(200).mean()
    ma100 = close.rolling(100, min_periods=100).mean()

    avg_volume_15 = _safe_float(last.get("avgVol")) if "avgVol" in engine_df.columns else None
    if avg_volume_15 is None and "vol_avg15" in engine_df.columns:
        avg_volume_15 = _safe_float(last.get("vol_avg15"))
    if avg_volume_15 is None:
        avg_volume_15 = _safe_float(df["volume"].tail(15).mean())

    avg_volume_bucket = _avg_volume_bucket(avg_volume_15)
    is_volume_spike = bool(
        volume is not None
        and avg_volume_15 is not None
        and avg_volume_15 > 0
        and volume > avg_volume_15 * 1.5
    )

    macd, macd_signal = _compute_macd(close)
    bb_middle, bb_upper, bb_lower = _compute_bollinger(close)
    rsi = _compute_rsi(close, 14)
    psar = _compute_psar(high, low)
    _, _, ichimoku_span_a, ichimoku_span_b = _compute_ichimoku(high, low)

    last_close = _safe_float(close.iloc[-1])
    last_high = _safe_float(high.iloc[-1])
    last_low = _safe_float(low.iloc[-1])

    signal = _map_signal_from_snapshot(snapshot)
    action = _infer_action_from_snapshot(snapshot)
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
    )

    last_signal_time = snapshot.get("last_signal_time")
    try:
        if last_signal_time is not None:
            last_signal_time = pd.to_datetime(last_signal_time, errors="coerce")
            if pd.isna(last_signal_time):
                last_signal_time = None
    except Exception:
        last_signal_time = None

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

    buy_series = pd.Series(False, index=engine_df.index)
    for col in buy_cols:
        if col in engine_df.columns:
            buy_series = buy_series | engine_df[col].fillna(False).astype(bool)

    sell_series = pd.Series(False, index=engine_df.index)
    for col in sell_cols:
        if col in engine_df.columns:
            sell_series = sell_series | engine_df[col].fillna(False).astype(bool)

    if last_signal_time is None:
        last_signal_time = _resolve_last_signal_time_from_engine(
            engine_df=engine_df,
            buy_series=buy_series,
            sell_series=sell_series,
        )

    def _gt_recent_max(series: pd.Series, lookback: int) -> bool:
        if len(series) <= lookback:
            return False
        prev = _safe_float(series.iloc[:-1].tail(lookback).max())
        cur = _safe_float(series.iloc[-1])
        return bool(cur is not None and prev is not None and cur > prev)

    def _lt_recent_min(series: pd.Series, lookback: int) -> bool:
        if len(series) <= lookback:
            return False
        prev = _safe_float(series.iloc[:-1].tail(lookback).min())
        cur = _safe_float(series.iloc[-1])
        return bool(cur is not None and prev is not None and cur < prev)

    snapshot_time = datetime.now()

    return (
        symbol,
        snapshot_time,

        meta.get("company_name"),
        meta.get("exchange"),
        meta.get("industry"),
        meta.get("sector"),

        mode,
        timeframe,

        price,
        reference_price,
        change_value,
        change_pct,
        volume,
        avg_volume_15,
        avg_volume_bucket,
        is_volume_spike,

        signal,
        signal_code,
        _safe_text(snapshot.get("signal_side")),
        bool(snapshot.get("holding") or False),
        action,

        _safe_float(snapshot.get("entry_price")),
        _safe_float(snapshot.get("stop_loss")),
        _safe_float(snapshot.get("target1")),
        _safe_float(snapshot.get("target2")),
        _safe_float(snapshot.get("target3")),
        _safe_float(snapshot.get("target4")),
        _safe_float(snapshot.get("trailing_stop")),

        _has_any_true(buy_series, 1),
        _has_any_true(sell_series, 1),
        _has_any_true(buy_series, 5),
        _has_any_true(sell_series, 5),
        _has_any_true(buy_series, 10),
        _has_any_true(sell_series, 10),
        _has_any_true(buy_series, 20),
        _has_any_true(sell_series, 20),
        _has_any_true(buy_series, 60),
        _has_any_true(sell_series, 60),

        _gt_recent_max(high, 5),
        _lt_recent_min(low, 5),
        _gt_recent_max(high, 21),
        _lt_recent_min(low, 21),
        _gt_recent_max(high, 63),
        _lt_recent_min(low, 63),
        _gt_recent_max(high, 126),
        _lt_recent_min(low, 126),
        _gt_recent_max(high, 252),
        _lt_recent_min(low, 252),
        _gt_recent_max(high, len(high) - 1),
        _lt_recent_min(low, len(low) - 1),

        _safe_float(ma20.iloc[-1]),
        _safe_float(ma50.iloc[-1]),
        _safe_float(ma100.iloc[-1]),
        _safe_float(ma150.iloc[-1]),
        _safe_float(ma200.iloc[-1]),

        bool(_cross_above(ma50, ma200).iloc[-1]) if len(ma50) >= 2 and len(ma200) >= 2 else False,
        bool(_safe_float(ma50.iloc[-1]) is not None and _safe_float(ma200.iloc[-1]) is not None and ma50.iloc[-1] > ma200.iloc[-1]),
        bool(_cross_above(close, ma20).iloc[-1]) if len(close) >= 2 and len(ma20) >= 2 else False,
        bool(_safe_float(close.iloc[-1]) is not None and _safe_float(ma20.iloc[-1]) is not None and close.iloc[-1] > ma20.iloc[-1]),
        bool(_cross_above(close, ma50).iloc[-1]) if len(close) >= 2 and len(ma50) >= 2 else False,
        bool(_safe_float(close.iloc[-1]) is not None and _safe_float(ma50.iloc[-1]) is not None and close.iloc[-1] > ma50.iloc[-1]),
        bool(_cross_above(close, ma100).iloc[-1]) if len(close) >= 2 and len(ma100) >= 2 else False,
        bool(_safe_float(close.iloc[-1]) is not None and _safe_float(ma100.iloc[-1]) is not None and close.iloc[-1] > ma100.iloc[-1]),
        bool(_cross_above(close, ma200).iloc[-1]) if len(close) >= 2 and len(ma200) >= 2 else False,
        bool(_safe_float(close.iloc[-1]) is not None and _safe_float(ma200.iloc[-1]) is not None and close.iloc[-1] > ma200.iloc[-1]),

        _safe_float(macd.iloc[-1]),
        _safe_float(macd_signal.iloc[-1]),
        bool(_cross_above(macd, macd_signal).iloc[-1]) if len(macd) >= 2 and len(macd_signal) >= 2 else False,
        bool(_safe_float(macd.iloc[-1]) is not None and _safe_float(macd_signal.iloc[-1]) is not None and macd.iloc[-1] > macd_signal.iloc[-1]),

        _safe_float(bb_upper.iloc[-1]),
        _safe_float(bb_middle.iloc[-1]),
        _safe_float(bb_lower.iloc[-1]),
        bool(last_close is not None and _safe_float(bb_upper.iloc[-1]) is not None and last_close > _safe_float(bb_upper.iloc[-1])),
        bool(last_close is not None and _safe_float(bb_lower.iloc[-1]) is not None and last_close < _safe_float(bb_lower.iloc[-1])),
        bool(last_high is not None and _safe_float(bb_upper.iloc[-1]) is not None and last_high >= _safe_float(bb_upper.iloc[-1])),
        bool(last_low is not None and _safe_float(bb_lower.iloc[-1]) is not None and last_low <= _safe_float(bb_lower.iloc[-1])),

        _safe_float(rsi.iloc[-1]),
        bool(_safe_float(rsi.iloc[-1]) is not None and rsi.iloc[-1] >= 70),
        bool(_safe_float(rsi.iloc[-1]) is not None and rsi.iloc[-1] <= 30),

        _safe_float(psar.iloc[-1]),
        bool(_cross_above(close, psar).iloc[-1]) if len(close) >= 2 and len(psar) >= 2 else False,
        bool(last_close is not None and _safe_float(psar.iloc[-1]) is not None and last_close > _safe_float(psar.iloc[-1])),

        _safe_float(ichimoku_span_a.iloc[-1]),
        _safe_float(ichimoku_span_b.iloc[-1]),
        bool(
            last_close is not None
            and _safe_float(ichimoku_span_a.iloc[-1]) is not None
            and _safe_float(ichimoku_span_b.iloc[-1]) is not None
            and last_close > max(_safe_float(ichimoku_span_a.iloc[-1]), _safe_float(ichimoku_span_b.iloc[-1]))
        ),
        last_signal_label,
        last_signal_time,
        snapshot_time,
    )

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--exchange", type=str, default=None)
    parser.add_argument(
        "--full",
        action="store_true",
        help="Build all supported combos: mid/short x D/W/M",
    )
    args = parser.parse_args()

    combos = [
        ("mid", "D"),
        ("short", "D"),
    ]
    if args.full:
        combos.extend(
            [
                ("mid", "W"),
                ("mid", "M"),
                ("short", "W"),
                ("short", "M"),
            ]
        )

    universe = _build_universe(exchange=args.exchange, limit=args.limit)
    reference_rows = _build_reference_rows(universe)
    upsert_company_reference_rows(reference_rows)
    print(f"Reference cache upserted: {len(reference_rows)} rows")
    market = Market()

    rows: list[tuple] = []
    success = 0
    failed = 0

    for meta in universe:
        symbol = meta["symbol"]

        for mode, timeframe in combos:
            try:
                row = build_snapshot_row(meta, market, mode=mode, timeframe=timeframe)
                if row is None:
                    print(f"[skip] {symbol} mode={mode} timeframe={timeframe}")
                    continue

                rows.append(row)
                success += 1
                print(f"[ok] {symbol} mode={mode} timeframe={timeframe} len={len(row)}")

            except Exception as exc:
                failed += 1
                print(f"[fail] {symbol} mode={mode} timeframe={timeframe}: {exc}")

    upsert_screener_rows(rows)
    print(f"Done. success={success}, failed={failed}, upserted={len(rows)}")


if __name__ == "__main__":
    main()