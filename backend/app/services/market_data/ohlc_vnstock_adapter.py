from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd


def _normalize_timeframe(timeframe: str) -> str:
    value = str(timeframe or "D").strip().upper()

    if value in {"D", "1D"}:
        return "D"
    if value in {"W", "1W"}:
        return "W"
    if value in {"M", "1M"}:
        return "M"

    return "D"


def _interval_for_vnstock(timeframe: str) -> str:
    tf = _normalize_timeframe(timeframe)

    if tf == "W":
        return "1W"
    if tf == "M":
        return "1M"

    return "1D"


def _first_existing(columns: dict[str, str], candidates: list[str]) -> str | None:
    for candidate in candidates:
        key = candidate.lower()
        if key in columns:
            return columns[key]

    return None


def _to_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    if pd.isna(number):
        return None

    return number


def _normalize_ohlc_df(
    df: pd.DataFrame,
    *,
    symbol: str,
    timeframe: str,
    source: str,
) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    columns = {str(col).strip().lower(): col for col in df.columns}

    date_col = _first_existing(
        columns,
        ["time", "date", "trading_date", "datetime", "timestamp"],
    )
    open_col = _first_existing(columns, ["open", "open_price", "o"])
    high_col = _first_existing(columns, ["high", "high_price", "h"])
    low_col = _first_existing(columns, ["low", "low_price", "l"])
    close_col = _first_existing(columns, ["close", "close_price", "c"])
    volume_col = _first_existing(
        columns,
        ["volume", "total_volume", "match_volume", "vol"],
    )
    value_col = _first_existing(
        columns,
        ["value", "total_value", "match_value", "trading_value"],
    )

    required = [date_col, open_col, high_col, low_col, close_col]
    if any(col is None for col in required):
        raise ValueError(
            {
                "error": "missing_required_ohlc_columns",
                "columns": list(df.columns),
                "resolved": {
                    "date": date_col,
                    "open": open_col,
                    "high": high_col,
                    "low": low_col,
                    "close": close_col,
                    "volume": volume_col,
                    "value": value_col,
                },
            }
        )

    out = pd.DataFrame(index=df.index)
    out["symbol"] = str(symbol).upper().strip()
    out["timeframe"] = _normalize_timeframe(timeframe)

    parsed_dates = pd.to_datetime(df[date_col], errors="coerce")
    out["trading_date"] = parsed_dates.dt.date
    out["trading_time"] = parsed_dates

    out["open"] = df[open_col].map(_to_float)
    out["high"] = df[high_col].map(_to_float)
    out["low"] = df[low_col].map(_to_float)
    out["close"] = df[close_col].map(_to_float)

    out["volume"] = df[volume_col].map(_to_float) if volume_col else None
    out["value"] = df[value_col].map(_to_float) if value_col else None

    out["source"] = "vnstock"
    out["source_provider"] = source
    out["is_adjusted"] = False
    out["is_final"] = True

    out = out.dropna(subset=["trading_date", "open", "high", "low", "close"])
    out = out.sort_values("trading_date").drop_duplicates(
        subset=["symbol", "timeframe", "trading_date"],
        keep="last",
    )

    return out


def fetch_ohlc_history(
    *,
    symbol: str,
    start: str | date,
    end: str | date,
    timeframe: str = "D",
    source: str = "vci",
) -> pd.DataFrame:
    symbol = str(symbol or "").upper().strip()
    source = str(source or "vci").lower().strip()
    timeframe = _normalize_timeframe(timeframe)
    interval = _interval_for_vnstock(timeframe)

    start_s = start.isoformat() if isinstance(start, date) else str(start)
    end_s = end.isoformat() if isinstance(end, date) else str(end)

    errors: list[str] = []

    try:
        from vnstock_data import Quote

        quote = Quote(symbol=symbol, source=source)
        raw = quote.history(start=start_s, end=end_s, interval=interval)
        return _normalize_ohlc_df(
            raw,
            symbol=symbol,
            timeframe=timeframe,
            source=source,
        )
    except Exception as exc:
        errors.append(f"vnstock_data.Quote(...).history(interval={interval!r}): {repr(exc)}")

    try:
        from vnstock_data import Quote

        quote = Quote(symbol=symbol, source=source)
        raw = quote.history(start=start_s, end=end_s)
        return _normalize_ohlc_df(
            raw,
            symbol=symbol,
            timeframe=timeframe,
            source=source,
        )
    except Exception as exc:
        errors.append(f"vnstock_data.Quote(...).history(no interval): {repr(exc)}")

    try:
        from vnstock import Quote

        quote = Quote(symbol=symbol, source=source.upper())
        raw = quote.history(start=start_s, end=end_s, interval=interval)
        return _normalize_ohlc_df(
            raw,
            symbol=symbol,
            timeframe=timeframe,
            source=source,
        )
    except Exception as exc:
        errors.append(f"vnstock.Quote(...).history(interval={interval!r}): {repr(exc)}")

    raise RuntimeError(
        {
            "error": "all_vnstock_ohlc_methods_failed",
            "symbol": symbol,
            "source": source,
            "timeframe": timeframe,
            "errors": errors,
        }
    )
