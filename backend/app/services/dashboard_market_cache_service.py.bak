from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.duckdb import get_duckdb_connection


DISPLAY_ORDER = {
    "VNINDEX": 0,
    "VN30": 1,
    "HNXINDEX": 2,
    "UPCOMINDEX": 3,
}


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


def _normalize_symbol_for_overview(symbol: str | None) -> str | None:
    if not symbol:
        return None

    upper = symbol.upper()
    if upper == "HNXINDEX":
        return "HNX"
    if upper == "UPCOMINDEX":
        return "UPCOM"
    return upper


def get_dashboard_indices_from_cache() -> list[dict]:
    with get_duckdb_connection() as con:
        df = con.execute(
            """
            SELECT
              symbol,
              name,
              last_price,
              change,
              change_pct,
              open,
              high,
              low,
              reference_price,
              volume,
              snapshot_time
            FROM market_index_snapshot_latest
            """
        ).df()

    if df.empty:
        return []

    rows: list[dict] = []
    for _, row in df.iterrows():
        raw_symbol = _safe_text(row.get("symbol"))
        if not raw_symbol:
            continue

        rows.append(
            {
                "symbol": _normalize_symbol_for_overview(raw_symbol),
                "name": _safe_text(row.get("name")),
                "last_price": _safe_float(row.get("last_price")),
                "change": _safe_float(row.get("change")),
                "change_pct": _safe_float(row.get("change_pct")),
                "open": _safe_float(row.get("open")),
                "high": _safe_float(row.get("high")),
                "low": _safe_float(row.get("low")),
                "reference_price": _safe_float(row.get("reference_price")),
                "volume": _safe_int(row.get("volume")),
                "snapshot_time": _safe_text(row.get("snapshot_time")),
                "_sort_order": DISPLAY_ORDER.get(raw_symbol.upper(), 999),
            }
        )

    rows.sort(key=lambda x: (x["_sort_order"], x["symbol"] or ""))

    for item in rows:
        item.pop("_sort_order", None)

    return rows