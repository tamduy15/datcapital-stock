from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd

from app.db.postgres_sync import get_postgres_connection


def _safe_text(value: Any) -> str:
    return str(value or "").strip().upper()


def load_ohlc_bars_df(
    *,
    symbol: str,
    timeframe: str = "D",
    limit: int | None = None,
    include_current_overlay: bool = False,
) -> pd.DataFrame:
    """
    Nguồn OHLC chính thức từ Postgres.

    market_ohlc_bars:
      - dữ liệu final từ Vnstock
      - dùng cho EOD, chart, technical, signal nền

    market_ohlc_current_overlay:
      - nến hiện tại trong phiên từ DNSE
      - chỉ merge nếu include_current_overlay=True
    """
    clean_symbol = _safe_text(symbol)
    clean_timeframe = _safe_text(timeframe) or "D"

    if not clean_symbol:
        return _empty_df()

    sql = """
        SELECT
            trading_date,
            open,
            high,
            low,
            close,
            volume,
            value,
            reference_price,
            change_value,
            change_pct,
            is_final,
            source,
            source_provider
        FROM public.market_ohlc_bars
        WHERE UPPER(symbol)=UPPER(%s)
          AND UPPER(timeframe)=UPPER(%s)
          AND source='vnstock'
          AND is_adjusted=FALSE
        ORDER BY trading_date ASC
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, (clean_symbol, clean_timeframe))
            rows = cur.fetchall()

    data = [_row_to_dict(row) for row in rows]
    df = pd.DataFrame(data)

    if df.empty:
        df = _empty_df()
    else:
        df = _normalize_df(df)

    if include_current_overlay and clean_timeframe == "D":
        overlay = load_current_overlay_df(symbol=clean_symbol, timeframe=clean_timeframe)
        if not overlay.empty:
            df = _merge_overlay(df, overlay)

    if limit and limit > 0 and len(df) > limit:
        df = df.tail(limit).reset_index(drop=True)

    return df


def load_current_overlay_df(
    *,
    symbol: str,
    timeframe: str = "D",
) -> pd.DataFrame:
    clean_symbol = _safe_text(symbol)
    clean_timeframe = _safe_text(timeframe) or "D"

    sql = """
        SELECT
            trading_date,
            open,
            high,
            low,
            close,
            volume,
            value,
            reference_price,
            change_value,
            change_pct,
            is_final,
            source,
            NULL::text AS source_provider
        FROM public.market_ohlc_current_overlay
        WHERE UPPER(symbol)=UPPER(%s)
          AND UPPER(timeframe)=UPPER(%s)
        ORDER BY trading_date ASC
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, (clean_symbol, clean_timeframe))
            rows = cur.fetchall()

    data = [_row_to_dict(row) for row in rows]
    df = pd.DataFrame(data)

    if df.empty:
        return _empty_df()

    return _normalize_df(df)


def latest_ohlc_date(
    *,
    symbol: str,
    timeframe: str = "D",
) -> date | None:
    clean_symbol = _safe_text(symbol)
    clean_timeframe = _safe_text(timeframe) or "D"

    sql = """
        SELECT MAX(trading_date) AS latest_date
        FROM public.market_ohlc_bars
        WHERE UPPER(symbol)=UPPER(%s)
          AND UPPER(timeframe)=UPPER(%s)
          AND source='vnstock'
          AND is_adjusted=FALSE
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, (clean_symbol, clean_timeframe))
            row = cur.fetchone()

    if not row:
        return None

    value = row.get("latest_date") if isinstance(row, dict) else row[0]
    return value


def _row_to_dict(row: Any) -> dict[str, Any]:
    if isinstance(row, dict):
        return dict(row)

    keys = [
        "trading_date",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "value",
        "reference_price",
        "change_value",
        "change_pct",
        "is_final",
        "source",
        "source_provider",
    ]

    return {key: row[index] for index, key in enumerate(keys)}


def _empty_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "trading_date",
            "time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "value",
            "reference_price",
            "change_value",
            "change_pct",
            "is_final",
            "source",
            "source_provider",
        ]
    )


def _normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    df["trading_date"] = pd.to_datetime(df["trading_date"], errors="coerce")
    df["time"] = df["trading_date"].dt.strftime("%Y-%m-%d")

    for col in [
        "open",
        "high",
        "low",
        "close",
        "volume",
        "value",
        "reference_price",
        "change_value",
        "change_pct",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = None

    if "is_final" not in df.columns:
        df["is_final"] = True

    if "source" not in df.columns:
        df["source"] = "vnstock"

    if "source_provider" not in df.columns:
        df["source_provider"] = None

    df = df.dropna(subset=["trading_date", "open", "high", "low", "close"])
    df = df.sort_values("trading_date")
    df = df.drop_duplicates(subset=["trading_date"], keep="last")
    df = df.reset_index(drop=True)

    return df


def _merge_overlay(base: pd.DataFrame, overlay: pd.DataFrame) -> pd.DataFrame:
    if base.empty:
        return overlay

    if overlay.empty:
        return base

    merged = pd.concat([base, overlay], ignore_index=True)
    merged = merged.sort_values("trading_date")
    merged = merged.drop_duplicates(subset=["trading_date"], keep="last")
    merged = merged.reset_index(drop=True)

    return merged
