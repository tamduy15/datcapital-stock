from __future__ import annotations

import math
from typing import Any

from app.db.repos.live_quote_repo import get_many_live_quotes


DISPLAY_ORDER = {
    "VNINDEX": 0,
    "VN30": 1,
    "HNXINDEX": 2,
    "UPCOMINDEX": 3,
}


INDEX_SOURCES = [
    ("VNINDEX", "VNINDEX"),
    ("VN30", "VN30"),
    ("HNXINDEX", "HNX"),
    ("UPCOMINDEX", "UPCOM"),
]


def _is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(math.isnan(value))
    except Exception:
        return False


def _safe_float(value: Any) -> float | None:
    if _is_nullish(value):
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    if _is_nullish(value):
        return None

    try:
        return int(float(value))
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if _is_nullish(value):
        return None

    text = str(value).strip()
    return text or None


def _first(payload: dict, *keys: str):
    for key in keys:
        value = payload.get(key)

        if value is not None:
            return value

    return None


def get_dashboard_indices_from_cache() -> list[dict]:
    quote_map = get_many_live_quotes([source for source, _display in INDEX_SOURCES])

    rows: list[dict] = []

    for source_symbol, display_symbol in INDEX_SOURCES:
        payload = quote_map.get(source_symbol) or {}

        if not payload:
            continue

        rows.append(
            {
                "symbol": display_symbol,
                "name": _safe_text(payload.get("name")) or display_symbol,
                "last_price": _safe_float(
                    _first(payload, "last_price", "price", "close_price")
                ),
                "change": _safe_float(
                    _first(payload, "change", "change_value")
                ),
                "change_pct": _safe_float(payload.get("change_pct")),
                "open": _safe_float(
                    _first(payload, "open", "open_price")
                ),
                "high": _safe_float(
                    _first(payload, "high", "high_price")
                ),
                "low": _safe_float(
                    _first(payload, "low", "low_price")
                ),
                "reference_price": _safe_float(payload.get("reference_price")),
                "volume": _safe_int(
                    _first(payload, "volume", "last_volume", "total_volume")
                ),
                "snapshot_time": _safe_text(
                    _first(payload, "snapshot_time", "updated_at")
                ),
                "_sort_order": DISPLAY_ORDER.get(source_symbol, 999),
            }
        )

    rows.sort(key=lambda item: (item["_sort_order"], item["symbol"] or ""))

    for item in rows:
        item.pop("_sort_order", None)

    return rows