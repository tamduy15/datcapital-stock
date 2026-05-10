from typing import Any

import pandas as pd
from vnstock_data import Insights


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


def _pick(row: pd.Series, candidates: list[str]) -> Any:
    for key in candidates:
        if key in row and row.get(key) is not None and not pd.isna(row.get(key)):
            return row.get(key)
    return None


def _normalize_ranking_df(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty:
        return []

    results: list[dict] = []

    for _, row in df.iterrows():
        symbol = _pick(row, ["symbol", "ticker", "code", "stock_symbol"])
        exchange = _pick(row, ["exchange"])
        price = _pick(row, ["last_price", "price", "match_price", "close_price", "close"])
        change = _pick(row, ["price_change_1d", "change", "price_change", "change_value"])
        change_pct = _pick(
            row,
            ["price_change_pct_1d", "change_pct", "percent_change", "pct_change", "change_percent"],
        )
        value = _pick(row, ["total_value", "value", "trading_value", "matched_value"])
        avg_volume_20d = _pick(row, ["avg_volume_20d"])
        volume_spike_20d_pct = _pick(row, ["volume_spike_20d_pct"])
        last_updated = _pick(row, ["last_updated"])

        results.append(
            {
                "symbol": symbol,
                "exchange": exchange,
                "price": _safe_float(price),
                "change": _safe_float(change),
                "change_pct": _safe_float(change_pct),
                "value": _safe_float(value),
                "avg_volume_20d": _safe_int(avg_volume_20d),
                "volume_spike_20d_pct": _safe_float(volume_spike_20d_pct),
                "last_updated": last_updated,
            }
        )

    return results


def get_top_movers(index: str | None = None, limit: int = 8) -> dict:
    ins = Insights().ranking()

    gainers_df = ins.gainer(index=index, limit=limit)
    losers_df = ins.loser(index=index, limit=limit)
    value_df = ins.value(index=index, limit=limit)
    volume_df = ins.volume(index=index, limit=limit)

    return {
        "index": index,
        "limit": limit,
        "gainers": _normalize_ranking_df(gainers_df),
        "losers": _normalize_ranking_df(losers_df),
        "top_value": _normalize_ranking_df(value_df),
        "top_volume": _normalize_ranking_df(volume_df),
    }