from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.duckdb import get_duckdb_connection
from app.db.repos.watchlist_repo import list_watchlist_symbols
from app.db.repos.live_quote_repo import get_many_live_quotes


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


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False
    try:
        if pd.isna(value):
            return False
    except Exception:
        pass
    return bool(value)


def _load_snapshot_rows(
    symbols: list[str],
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, dict]:
    cleaned = [str(x).upper().strip() for x in symbols if str(x).strip()]
    if not cleaned:
        return {}

    placeholders = ", ".join(["?"] * len(cleaned))

    sql = f"""
        SELECT
            s.symbol,
            s.company_name,
            s.industry,
            s.exchange,
            s.price,
            s.change_value,
            s.change_pct,
            s.volume,
            s.snapshot_time,
            s.signal,
            s.signal_code,
            s.signal_side,
            s.action,
            s.entry_price,
            s.target1 AS target,
            s.stop_loss AS stoploss,
            s.holding
        FROM screener_snapshot_latest s
        WHERE UPPER(s.symbol) IN ({placeholders})
          AND UPPER(s.mode) = ?
          AND UPPER(s.timeframe) = ?
    """

    params = cleaned + [mode.upper(), timeframe.upper()]

    with get_duckdb_connection() as con:
        df = con.execute(sql, params).df()

    out: dict[str, dict] = {}
    if df.empty:
        return out

    for _, row in df.iterrows():
        symbol = _safe_text(row.get("symbol"))
        if not symbol:
            continue

        out[symbol] = {
            "symbol": symbol,
            "company_name": _safe_text(row.get("company_name")),
            "industry": _safe_text(row.get("industry")),
            "exchange": _safe_text(row.get("exchange")),
            "price": _safe_float(row.get("price")),
            "change_value": _safe_float(row.get("change_value")),
            "change_pct": _safe_float(row.get("change_pct")),
            "volume": _safe_float(row.get("volume")),
            "signal": _safe_text(row.get("signal")) or "HOLD",
            "signal_code": _safe_text(row.get("signal_code")),
            "signal_side": _safe_text(row.get("signal_side")),
            "action": _safe_text(row.get("action")) or "Tiếp tục theo dõi",
            "entry_price": _safe_float(row.get("entry_price")),
            "target": _safe_float(row.get("target")),
            "stoploss": _safe_float(row.get("stoploss")),
            "holding": _safe_bool(row.get("holding")),
            "snapshot_time": _safe_text(row.get("snapshot_time")),
        }

    return out


def get_live_watchlist(
    user_id: str,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict:
    symbols = list_watchlist_symbols(user_id)

    if not symbols:
        return {
            "user_id": user_id,
            "source": "redis+duckdb",
            "summary": {"total": 0, "buy": 0, "hold": 0, "sell": 0, "failed": 0},
            "items": [],
            "errors": [],
        }

    snapshot_map = _load_snapshot_rows(symbols, mode=mode, timeframe=timeframe)
    live_quote_map = get_many_live_quotes(symbols)

    items: list[dict] = []
    signal_counts = {"BUY": 0, "HOLD": 0, "SELL": 0}

    for symbol in symbols:
        base = snapshot_map.get(symbol, {"symbol": symbol})
        live = live_quote_map.get(symbol, {})

        price = _safe_float(live.get("last_price"))
        change_value = _safe_float(live.get("change"))
        change_pct = _safe_float(live.get("change_pct"))
        volume = _safe_float(live.get("volume"))
        snapshot_time = _safe_text(live.get("snapshot_time")) or _safe_text(base.get("snapshot_time"))

        item = {
            "symbol": symbol,
            "company_name": _safe_text(base.get("company_name")),
            "industry": _safe_text(base.get("industry")),
            "exchange": _safe_text(live.get("exchange")) or _safe_text(base.get("exchange")),
            "price": price if price is not None else _safe_float(base.get("price")),
            "change_value": change_value if change_value is not None else _safe_float(base.get("change_value")),
            "change_pct": change_pct if change_pct is not None else _safe_float(base.get("change_pct")),
            "volume": volume if volume is not None else _safe_float(base.get("volume")),
            "signal": _safe_text(base.get("signal")) or "HOLD",
            "signal_code": _safe_text(base.get("signal_code")),
            "signal_side": _safe_text(base.get("signal_side")),
            "action": _safe_text(base.get("action")) or "Tiếp tục theo dõi",
            "entry_price": _safe_float(base.get("entry_price")),
            "target": _safe_float(base.get("target")),
            "stoploss": _safe_float(base.get("stoploss")),
            "holding": _safe_bool(base.get("holding")),
            "snapshot_time": snapshot_time,
        }

        items.append(item)

        signal = item["signal"]
        if signal in signal_counts:
            signal_counts[signal] += 1

    return {
        "user_id": user_id,
        "source": "redis+duckdb",
        "summary": {
            "total": len(items),
            "buy": signal_counts["BUY"],
            "hold": signal_counts["HOLD"],
            "sell": signal_counts["SELL"],
            "failed": 0,
        },
        "items": items,
        "errors": [],
    }