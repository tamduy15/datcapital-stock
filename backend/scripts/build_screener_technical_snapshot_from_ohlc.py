from __future__ import annotations

import argparse
import math
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from app.db.postgres_sync import get_postgres_connection


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    if not math.isfinite(number):
        return None

    return number


def _safe_bool(value: Any) -> bool | None:
    if value is None:
        return None
    return bool(value)


def _load_symbols(timeframe: str, symbols_arg: str, limit: int, offset: int) -> list[str]:
    if symbols_arg.strip():
        symbols = [
            item.strip().upper()
            for item in symbols_arg.split(",")
            if item.strip()
        ]
        return symbols

    sql = """
        SELECT symbol, COUNT(*) AS rows
        FROM public.market_ohlc_bars
        WHERE UPPER(timeframe)=UPPER(%s)
          AND source='vnstock'
          AND is_adjusted=FALSE
        GROUP BY symbol
        HAVING COUNT(*) >= 60
        ORDER BY symbol
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, (timeframe,))
            rows = cur.fetchall()

    symbols = [row["symbol"] if isinstance(row, dict) else row[0] for row in rows]

    if offset > 0:
        symbols = symbols[offset:]

    if limit > 0:
        symbols = symbols[:limit]

    return symbols


def _load_ohlc(symbol: str, timeframe: str) -> pd.DataFrame:
    sql = """
        SELECT trading_date, open, high, low, close, volume
        FROM public.market_ohlc_bars
        WHERE UPPER(symbol)=UPPER(%s)
          AND UPPER(timeframe)=UPPER(%s)
          AND source='vnstock'
          AND is_adjusted=FALSE
        ORDER BY trading_date ASC
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, (symbol, timeframe))
            rows = cur.fetchall()

    if not rows:
        return pd.DataFrame(
            columns=["trading_date", "open", "high", "low", "close", "volume"]
        )

    normalized_rows: list[dict[str, Any]] = []

    for row in rows:
        if isinstance(row, dict):
            normalized_rows.append(
                {
                    "trading_date": row.get("trading_date"),
                    "open": row.get("open"),
                    "high": row.get("high"),
                    "low": row.get("low"),
                    "close": row.get("close"),
                    "volume": row.get("volume"),
                }
            )
        else:
            normalized_rows.append(
                {
                    "trading_date": row[0],
                    "open": row[1],
                    "high": row[2],
                    "low": row[3],
                    "close": row[4],
                    "volume": row[5],
                }
            )

    df = pd.DataFrame(normalized_rows)

    if df.empty:
        return df

    df["trading_date"] = pd.to_datetime(df["trading_date"], errors="coerce")

    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["trading_date", "open", "high", "low", "close"])
    df = df.sort_values("trading_date").reset_index(drop=True)

    return df


def _rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()

    rs = avg_gain / avg_loss.replace(0, pd.NA)
    return 100 - (100 / (1 + rs))


def _compute(df: pd.DataFrame) -> dict[str, Any] | None:
    if df.empty or len(df) < 20:
        return None

    df = df.copy()

    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]

    df["ma20"] = close.rolling(20).mean()
    df["ma50"] = close.rolling(50).mean()
    df["ma100"] = close.rolling(100).mean()
    df["ma200"] = close.rolling(200).mean()

    df["avg_volume_20"] = volume.rolling(20).mean()
    df["volume_spike_20d_pct"] = (
        (volume / df["avg_volume_20"].replace(0, pd.NA) - 1) * 100
    )

    ema12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False, min_periods=9).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    df["rsi14"] = _rsi(close, 14)

    df["bb_middle"] = df["ma20"]
    bb_std = close.rolling(20).std()
    df["bb_upper"] = df["bb_middle"] + 2 * bb_std
    df["bb_lower"] = df["bb_middle"] - 2 * bb_std

    for window in [5, 20, 60, 120, 250]:
        df[f"high_{window}"] = high.rolling(window, min_periods=1).max()
        df[f"low_{window}"] = low.rolling(window, min_periods=1).min()

    df["all_time_high"] = high.cummax()
    df["all_time_low"] = low.cummin()

    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else None

    last_close = _safe_float(last["close"])
    last_high = _safe_float(last["high"])
    last_low = _safe_float(last["low"])
    last_volume = _safe_float(last["volume"])
    avg_volume_20 = _safe_float(last.get("avg_volume_20"))

    def gt(a: Any, b: Any) -> bool | None:
        a = _safe_float(a)
        b = _safe_float(b)
        if a is None or b is None:
            return None
        return a > b

    def ge(a: Any, b: Any) -> bool | None:
        a = _safe_float(a)
        b = _safe_float(b)
        if a is None or b is None:
            return None
        return a >= b

    def le(a: Any, b: Any) -> bool | None:
        a = _safe_float(a)
        b = _safe_float(b)
        if a is None or b is None:
            return None
        return a <= b

    def cross_up(prev_a: Any, prev_b: Any, now_a: Any, now_b: Any) -> bool | None:
        prev_a = _safe_float(prev_a)
        prev_b = _safe_float(prev_b)
        now_a = _safe_float(now_a)
        now_b = _safe_float(now_b)

        if None in {prev_a, prev_b, now_a, now_b}:
            return None

        return prev_a <= prev_b and now_a > now_b

    volume_spike_20d_pct = _safe_float(last.get("volume_spike_20d_pct"))

    if avg_volume_20 is None:
        avg_volume_bucket = None
    elif avg_volume_20 < 100_000:
        avg_volume_bucket = "lt_100k"
    elif avg_volume_20 < 500_000:
        avg_volume_bucket = "100k_500k"
    else:
        avg_volume_bucket = "gte_500k"

    prev_close = prev["close"] if prev is not None else None

    result = {
        "trading_date": last["trading_date"].date(),
        "price": last_close,
        "volume": last_volume,

        "avg_volume_20": avg_volume_20,
        "volume_spike_20d_pct": volume_spike_20d_pct,
        "avg_volume_bucket": avg_volume_bucket,
        "is_volume_spike": (
            volume_spike_20d_pct is not None and volume_spike_20d_pct >= 50
        ),

        "ma20": _safe_float(last.get("ma20")),
        "ma50": _safe_float(last.get("ma50")),
        "ma100": _safe_float(last.get("ma100")),
        "ma200": _safe_float(last.get("ma200")),

        "rsi14": _safe_float(last.get("rsi14")),

        "macd": _safe_float(last.get("macd")),
        "macd_signal": _safe_float(last.get("macd_signal")),
        "macd_hist": _safe_float(last.get("macd_hist")),

        "bb_upper": _safe_float(last.get("bb_upper")),
        "bb_middle": _safe_float(last.get("bb_middle")),
        "bb_lower": _safe_float(last.get("bb_lower")),

        "high_5": _safe_float(last.get("high_5")),
        "low_5": _safe_float(last.get("low_5")),
        "high_20": _safe_float(last.get("high_20")),
        "low_20": _safe_float(last.get("low_20")),
        "high_60": _safe_float(last.get("high_60")),
        "low_60": _safe_float(last.get("low_60")),
        "high_120": _safe_float(last.get("high_120")),
        "low_120": _safe_float(last.get("low_120")),
        "high_250": _safe_float(last.get("high_250")),
        "low_250": _safe_float(last.get("low_250")),
        "all_time_high": _safe_float(last.get("all_time_high")),
        "all_time_low": _safe_float(last.get("all_time_low")),

        "is_week_high": ge(last_high, last.get("high_5")),
        "is_week_low": le(last_low, last.get("low_5")),
        "is_month_high": ge(last_high, last.get("high_20")),
        "is_month_low": le(last_low, last.get("low_20")),
        "is_quarter_high": ge(last_high, last.get("high_60")),
        "is_quarter_low": le(last_low, last.get("low_60")),
        "is_six_month_high": ge(last_high, last.get("high_120")),
        "is_six_month_low": le(last_low, last.get("low_120")),
        "is_year_high": ge(last_high, last.get("high_250")),
        "is_year_low": le(last_low, last.get("low_250")),
        "is_all_time_high": ge(last_high, last.get("all_time_high")),
        "is_all_time_low": le(last_low, last.get("all_time_low")),

        "ma50_above_ma200": gt(last.get("ma50"), last.get("ma200")),
        "ma50_cross_up_ma200": (
            cross_up(prev.get("ma50"), prev.get("ma200"), last.get("ma50"), last.get("ma200"))
            if prev is not None
            else None
        ),

        "price_above_ma20": gt(last_close, last.get("ma20")),
        "price_above_ma50": gt(last_close, last.get("ma50")),
        "price_above_ma100": gt(last_close, last.get("ma100")),
        "price_above_ma200": gt(last_close, last.get("ma200")),

        "price_cross_up_ma20": (
            cross_up(prev_close, prev.get("ma20"), last_close, last.get("ma20"))
            if prev is not None
            else None
        ),
        "price_cross_up_ma50": (
            cross_up(prev_close, prev.get("ma50"), last_close, last.get("ma50"))
            if prev is not None
            else None
        ),
        "price_cross_up_ma100": (
            cross_up(prev_close, prev.get("ma100"), last_close, last.get("ma100"))
            if prev is not None
            else None
        ),
        "price_cross_up_ma200": (
            cross_up(prev_close, prev.get("ma200"), last_close, last.get("ma200"))
            if prev is not None
            else None
        ),

        "macd_above_signal": gt(last.get("macd"), last.get("macd_signal")),
        "macd_cross_up_signal": (
            cross_up(prev.get("macd"), prev.get("macd_signal"), last.get("macd"), last.get("macd_signal"))
            if prev is not None
            else None
        ),

        "bb_break_upper": gt(last_close, last.get("bb_upper")),
        "bb_break_lower": le(last_close, last.get("bb_lower")),
        "bb_touch_upper": ge(last_high, last.get("bb_upper")),
        "bb_touch_lower": le(last_low, last.get("bb_lower")),

        "rsi_ge_70": ge(last.get("rsi14"), 70),
        "rsi_le_30": le(last.get("rsi14"), 30),

        # Chưa tính PSAR/Ichimoku ở builder đầu tiên.
        # Bảng hiện tại đang NOT NULL cho các cột này, nên tạm để False.
        # Sau này khi bổ sung PSAR/Ichimoku thật thì thay bằng giá trị tính toán.
        "psar_cross_up": False,
        "price_above_psar": False,
        "price_above_ichimoku_cloud": False,
    }

    return result


def _ensure_screener_row(symbol: str, mode: str, timeframe: str) -> None:
    query = """
        INSERT INTO public.screener_snapshot_latest (
            symbol,
            mode,
            timeframe,
            updated_at
        )
        SELECT %(symbol)s, %(mode)s, %(timeframe)s, now()
        WHERE NOT EXISTS (
            SELECT 1
            FROM public.screener_snapshot_latest
            WHERE UPPER(symbol)=UPPER(%(symbol)s)
              AND UPPER(mode)=UPPER(%(mode)s)
              AND UPPER(timeframe)=UPPER(%(timeframe)s)
        )
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                query,
                {
                    "symbol": symbol,
                    "mode": mode,
                    "timeframe": timeframe,
                },
            )
        con.commit()


BOOLEAN_TECHNICAL_COLUMNS = [
    "is_volume_spike",

    "is_week_high",
    "is_week_low",
    "is_month_high",
    "is_month_low",
    "is_quarter_high",
    "is_quarter_low",
    "is_six_month_high",
    "is_six_month_low",
    "is_year_high",
    "is_year_low",
    "is_all_time_high",
    "is_all_time_low",

    "ma50_cross_up_ma200",
    "ma50_above_ma200",

    "price_cross_up_ma20",
    "price_above_ma20",
    "price_cross_up_ma50",
    "price_above_ma50",
    "price_cross_up_ma100",
    "price_above_ma100",
    "price_cross_up_ma200",
    "price_above_ma200",

    "macd_cross_up_signal",
    "macd_above_signal",

    "bb_break_upper",
    "bb_break_lower",
    "bb_touch_upper",
    "bb_touch_lower",

    "rsi_ge_70",
    "rsi_le_30",

    "psar_cross_up",
    "price_above_psar",
    "price_above_ichimoku_cloud",
]


def _coerce_not_null_booleans(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Một số cột boolean trong screener_snapshot_latest đang NOT NULL.
    Với M/W hoặc mã ít lịch sử, MA100/MA200 có thể chưa đủ để tính cross/above.
    Khi chưa tính được thì ghi False thay vì None để không rollback toàn bộ update.
    """
    next_payload = dict(payload)

    for col in BOOLEAN_TECHNICAL_COLUMNS:
        if next_payload.get(col) is None:
            next_payload[col] = False

    return next_payload


def _update_screener(symbol: str, mode: str, timeframe: str, payload: dict[str, Any]) -> None:
    payload = _coerce_not_null_booleans(payload)
    _ensure_screener_row(symbol, mode, timeframe)

    query = """
        UPDATE public.screener_snapshot_latest
        SET
            price = %(price)s,
            volume = %(volume)s,

            avg_volume_20 = %(avg_volume_20)s,
            volume_spike_20d_pct = %(volume_spike_20d_pct)s,
            avg_volume_bucket = %(avg_volume_bucket)s,
            is_volume_spike = %(is_volume_spike)s,

            ma20 = %(ma20)s,
            ma50 = %(ma50)s,
            ma100 = %(ma100)s,
            ma200 = %(ma200)s,

            rsi14 = %(rsi14)s,

            macd = %(macd)s,
            macd_signal = %(macd_signal)s,
            macd_hist = %(macd_hist)s,

            bb_upper = %(bb_upper)s,
            bb_middle = %(bb_middle)s,
            bb_lower = %(bb_lower)s,

            high_5 = %(high_5)s,
            low_5 = %(low_5)s,
            high_20 = %(high_20)s,
            low_20 = %(low_20)s,
            high_60 = %(high_60)s,
            low_60 = %(low_60)s,
            high_120 = %(high_120)s,
            low_120 = %(low_120)s,
            high_250 = %(high_250)s,
            low_250 = %(low_250)s,
            all_time_high = %(all_time_high)s,
            all_time_low = %(all_time_low)s,

            is_week_high = %(is_week_high)s,
            is_week_low = %(is_week_low)s,
            is_month_high = %(is_month_high)s,
            is_month_low = %(is_month_low)s,
            is_quarter_high = %(is_quarter_high)s,
            is_quarter_low = %(is_quarter_low)s,
            is_six_month_high = %(is_six_month_high)s,
            is_six_month_low = %(is_six_month_low)s,
            is_year_high = %(is_year_high)s,
            is_year_low = %(is_year_low)s,
            is_all_time_high = %(is_all_time_high)s,
            is_all_time_low = %(is_all_time_low)s,

            ma50_cross_up_ma200 = %(ma50_cross_up_ma200)s,
            ma50_above_ma200 = %(ma50_above_ma200)s,

            price_cross_up_ma20 = %(price_cross_up_ma20)s,
            price_above_ma20 = %(price_above_ma20)s,
            price_cross_up_ma50 = %(price_cross_up_ma50)s,
            price_above_ma50 = %(price_above_ma50)s,
            price_cross_up_ma100 = %(price_cross_up_ma100)s,
            price_above_ma100 = %(price_above_ma100)s,
            price_cross_up_ma200 = %(price_cross_up_ma200)s,
            price_above_ma200 = %(price_above_ma200)s,

            macd_cross_up_signal = %(macd_cross_up_signal)s,
            macd_above_signal = %(macd_above_signal)s,

            bb_break_upper = %(bb_break_upper)s,
            bb_break_lower = %(bb_break_lower)s,
            bb_touch_upper = %(bb_touch_upper)s,
            bb_touch_lower = %(bb_touch_lower)s,

            rsi_ge_70 = %(rsi_ge_70)s,
            rsi_le_30 = %(rsi_le_30)s,

            psar_cross_up = %(psar_cross_up)s,
            price_above_psar = %(price_above_psar)s,
            price_above_ichimoku_cloud = %(price_above_ichimoku_cloud)s,

            snapshot_time = %(technical_snapshot_time)s,
            technical_snapshot_time = %(technical_snapshot_time)s,
            updated_at = now()
        WHERE UPPER(symbol)=UPPER(%(symbol)s)
          AND UPPER(mode)=UPPER(%(mode)s)
          AND UPPER(timeframe)=UPPER(%(timeframe)s)
    """

    params = {
        **payload,
        "symbol": symbol,
        "mode": mode,
        "timeframe": timeframe,
        "technical_snapshot_time": datetime.now(timezone.utc),
    }

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(query, params)
        con.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="")
    parser.add_argument("--timeframe", default="D", choices=["D", "W", "M"])
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()

    symbols = _load_symbols(
        timeframe=args.timeframe,
        symbols_arg=args.symbols,
        limit=args.limit,
        offset=args.offset,
    )

    print(
        {
            "stage": "technical_start",
            "symbols": len(symbols),
            "mode": args.mode,
            "timeframe": args.timeframe,
        },
        flush=True,
    )

    written = 0
    failed = 0
    skipped = 0

    for index, symbol in enumerate(symbols, start=1):
        try:
            df = _load_ohlc(symbol, args.timeframe)
            payload = _compute(df)

            if not payload:
                skipped += 1
                print(
                    {
                        "stage": "technical_skipped",
                        "index": index,
                        "total": len(symbols),
                        "symbol": symbol,
                        "reason": "not_enough_ohlc",
                    },
                    flush=True,
                )
                continue

            _update_screener(symbol, args.mode, args.timeframe, payload)
            written += 1

            print(
                {
                    "stage": "technical_done",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "price": payload.get("price"),
                    "volume": payload.get("volume"),
                    "avg_volume_20": payload.get("avg_volume_20"),
                    "price_above_ma20": payload.get("price_above_ma20"),
                    "macd_above_signal": payload.get("macd_above_signal"),
                    "rsi14": payload.get("rsi14"),
                },
                flush=True,
            )
        except Exception as exc:
            failed += 1
            print(
                {
                    "stage": "technical_failed",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "error": repr(exc),
                },
                flush=True,
            )

    print(
        {
            "stage": "technical_finished",
            "symbols": len(symbols),
            "written": written,
            "skipped": skipped,
            "failed": failed,
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
