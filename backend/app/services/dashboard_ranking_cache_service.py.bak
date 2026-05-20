from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.duckdb import get_duckdb_connection


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return int(float(value))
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


def _normalize_index(index: str | None) -> str:
    if not index:
        return "VNINDEX"
    upper = str(index).upper().strip()
    if upper == "HNX":
        return "HNXINDEX"
    if upper == "UPCOM":
        return "UPCOMINDEX"
    return upper


def _build_exchange_filter(market_index: str) -> tuple[str, list[Any]]:
    upper = market_index.upper()

    if upper in {"VNINDEX", "VN30", "VN30INDEX"}:
        return "AND UPPER(COALESCE(s.exchange, '')) IN ('HSX', 'HOSE')", []

    if upper in {"HNX", "HNXINDEX"}:
        return "AND UPPER(COALESCE(s.exchange, '')) = 'HNX'", []

    if upper in {"UPCOM", "UPCOMINDEX"}:
        return "AND UPPER(COALESCE(s.exchange, '')) = 'UPCOM'", []

    return "", []


def _load_base_frame(market_index: str) -> pd.DataFrame:
    exchange_sql, exchange_params = _build_exchange_filter(market_index)

    sql = f"""
        SELECT
            s.symbol,
            COALESCE(q.exchange, s.exchange) AS exchange,
            COALESCE(q.last_price, s.price) AS price,
            COALESCE(q.change, s.change_value) AS change,
            COALESCE(q.change_pct, s.change_pct) AS change_pct,
            COALESCE(
                q.value,
                COALESCE(q.last_price, s.price, 0) * COALESCE(q.volume, s.volume, 0)
            ) AS value,
            COALESCE(q.volume, s.volume) AS volume,
            s.industry,
            COALESCE(q.snapshot_time, s.snapshot_time) AS last_updated
        FROM screener_snapshot_latest s
        LEFT JOIN quote_snapshot_latest q
          ON UPPER(q.symbol) = UPPER(s.symbol)
        WHERE UPPER(s.mode) = 'MID'
          AND UPPER(s.timeframe) = 'D'
          AND s.symbol IS NOT NULL
          AND TRIM(s.symbol) <> ''
          {exchange_sql}
    """

    with get_duckdb_connection() as con:
        return con.execute(sql, exchange_params).df()


def _frame_to_items(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []

    items: list[dict] = []
    for _, row in df.iterrows():
        items.append(
            {
                "symbol": _safe_text(row.get("symbol")),
                "exchange": _safe_text(row.get("exchange")),
                "price": _safe_float(row.get("price")),
                "change": _safe_float(row.get("change")),
                "change_pct": _safe_float(row.get("change_pct")),
                "value": _safe_float(row.get("value")),
                "volume": _safe_int(row.get("volume")),
                "industry": _safe_text(row.get("industry")),
                "last_updated": _safe_text(row.get("last_updated")),
            }
        )
    return items


def get_top_movers_from_cache(index: str | None = None, limit: int = 8) -> dict:
    market_index = _normalize_index(index)
    df = _load_base_frame(market_index)

    if df.empty:
        return {
            "index": market_index,
            "limit": limit,
            "gainers": [],
            "losers": [],
            "top_value": [],
            "top_volume": [],
        }

    gainers_df = df.sort_values(
        by=["change_pct", "volume", "symbol"],
        ascending=[False, False, True],
    ).head(limit)

    losers_df = df.sort_values(
        by=["change_pct", "volume", "symbol"],
        ascending=[True, False, True],
    ).head(limit)

    top_value_df = df.sort_values(
        by=["value", "change_pct", "symbol"],
        ascending=[False, False, True],
    ).head(limit)

    top_volume_df = df.sort_values(
        by=["volume", "change_pct", "symbol"],
        ascending=[False, False, True],
    ).head(limit)

    return {
        "index": market_index,
        "limit": limit,
        "gainers": _frame_to_items(gainers_df),
        "losers": _frame_to_items(losers_df),
        "top_value": _frame_to_items(top_value_df),
        "top_volume": _frame_to_items(top_volume_df),
    }