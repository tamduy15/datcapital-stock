from __future__ import annotations

import math
from typing import Any

from app.db.postgres_sync import get_postgres_connection
from app.db.repos.live_quote_repo import get_many_live_quotes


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


def _normalize_index(index: str | None) -> str:
    if not index:
        return "VNINDEX"

    upper = str(index).upper().strip()

    if upper == "HNX":
        return "HNXINDEX"

    if upper == "UPCOM":
        return "UPCOMINDEX"

    return upper


def _build_exchange_filter(market_index: str) -> str:
    upper = market_index.upper()

    if upper in {"VNINDEX", "VN30", "VN30INDEX"}:
        return "AND UPPER(COALESCE(s.exchange, '')) IN ('HSX', 'HOSE')"

    if upper in {"HNX", "HNXINDEX"}:
        return "AND UPPER(COALESCE(s.exchange, '')) = 'HNX'"

    if upper in {"UPCOM", "UPCOMINDEX"}:
        return "AND UPPER(COALESCE(s.exchange, '')) = 'UPCOM'"

    return ""


def _load_snapshot_rows(market_index: str) -> list[dict]:
    exchange_sql = _build_exchange_filter(market_index)

    sql = f"""
        SELECT
            s.symbol,
            s.exchange,
            s.price,
            s.change_value AS change,
            s.change_pct,
            COALESCE(s.price, 0) * COALESCE(s.volume, 0) AS value,
            s.volume,
            s.industry,
            s.snapshot_time AS last_updated
        FROM screener_snapshot_latest s
        WHERE UPPER(s.mode) = 'MID'
          AND UPPER(s.timeframe) = 'D'
          AND s.symbol IS NOT NULL
          AND TRIM(s.symbol) <> ''
          {exchange_sql}
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()

    return [dict(row) for row in rows]


def _apply_quote_overlay(rows: list[dict]) -> list[dict]:
    symbols = [
        str(row.get("symbol") or "").strip().upper()
        for row in rows
        if row.get("symbol")
    ]

    quote_map = get_many_live_quotes(symbols)

    out: list[dict] = []

    for row in rows:
        symbol = str(row.get("symbol") or "").strip().upper()
        quote = quote_map.get(symbol) or {}

        price = _safe_float(quote.get("price") or quote.get("last_price"))
        if price is None:
            price = _safe_float(row.get("price"))

        change = _safe_float(quote.get("change") or quote.get("change_value"))
        if change is None:
            change = _safe_float(row.get("change"))

        change_pct = _safe_float(quote.get("change_pct"))
        if change_pct is None:
            change_pct = _safe_float(row.get("change_pct"))

        volume = _safe_float(quote.get("volume") or quote.get("last_volume"))
        if volume is None:
            volume = _safe_float(row.get("volume"))

        value = _safe_float(quote.get("value"))
        if value is None:
            value = (price or 0) * (volume or 0)

        out.append(
            {
                "symbol": symbol,
                "exchange": _safe_text(quote.get("exchange")) or _safe_text(row.get("exchange")),
                "price": price,
                "change": change,
                "change_pct": change_pct,
                "value": value,
                "volume": volume,
                "industry": _safe_text(row.get("industry")),
                "last_updated": _safe_text(quote.get("snapshot_time") or quote.get("updated_at") or row.get("last_updated")),
            }
        )

    return out


def _row_to_item(row: dict) -> dict:
    return {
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


def _rows_to_items(rows: list[dict]) -> list[dict]:
    return [_row_to_item(row) for row in rows]


def _sort_float(row: dict, key: str, default: float = 0) -> float:
    value = _safe_float(row.get(key))
    return default if value is None else value


def _sort_int(row: dict, key: str, default: int = 0) -> int:
    value = _safe_int(row.get(key))
    return default if value is None else value


def get_top_movers_from_cache(index: str | None = None, limit: int = 8) -> dict:
    market_index = _normalize_index(index)
    rows = _apply_quote_overlay(_load_snapshot_rows(market_index))

    safe_limit = max(1, int(limit or 8))

    if not rows:
        return {
            "index": market_index,
            "limit": safe_limit,
            "gainers": [],
            "losers": [],
            "top_value": [],
            "top_volume": [],
        }

    gainers = sorted(
        rows,
        key=lambda row: (
            -_sort_float(row, "change_pct"),
            -_sort_int(row, "volume"),
            _safe_text(row.get("symbol")) or "",
        ),
    )[:safe_limit]

    losers = sorted(
        rows,
        key=lambda row: (
            _sort_float(row, "change_pct"),
            -_sort_int(row, "volume"),
            _safe_text(row.get("symbol")) or "",
        ),
    )[:safe_limit]

    top_value = sorted(
        rows,
        key=lambda row: (
            -_sort_float(row, "value"),
            -_sort_float(row, "change_pct"),
            _safe_text(row.get("symbol")) or "",
        ),
    )[:safe_limit]

    top_volume = sorted(
        rows,
        key=lambda row: (
            -_sort_int(row, "volume"),
            -_sort_float(row, "change_pct"),
            _safe_text(row.get("symbol")) or "",
        ),
    )[:safe_limit]

    return {
        "index": market_index,
        "limit": safe_limit,
        "gainers": _rows_to_items(gainers),
        "losers": _rows_to_items(losers),
        "top_value": _rows_to_items(top_value),
        "top_volume": _rows_to_items(top_volume),
    }