from __future__ import annotations

import traceback
from typing import Any

import pandas as pd

from app.db.duckdb import get_duckdb_connection
from app.db.repos.watchlist_repo import list_watchlist_symbols
from app.services.stock_detail_service import get_stock_detail_payload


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

            COALESCE(q.last_price, s.price) AS price,
            COALESCE(q.change, s.change_value) AS change_value,
            COALESCE(q.change_pct, s.change_pct) AS change_pct,
            COALESCE(q.volume, s.volume) AS volume,
            COALESCE(q.snapshot_time, s.snapshot_time) AS snapshot_time,

            s.signal,
            s.signal_code,
            s.signal_side,
            s.action,
            s.entry_price,
            s.target1 AS target,
            s.stop_loss AS stoploss,
            s.holding
        FROM screener_snapshot_latest s
        LEFT JOIN quote_snapshot_latest q
          ON UPPER(q.symbol) = UPPER(s.symbol)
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
            "action": _safe_text(row.get("action")),
            "entry_price": _safe_float(row.get("entry_price")),
            "target": _safe_float(row.get("target")),
            "stoploss": _safe_float(row.get("stoploss")),
            "holding": _safe_bool(row.get("holding")),
            "snapshot_time": _safe_text(row.get("snapshot_time")),
        }

    return out


def _build_item_from_snapshot(snapshot: dict) -> dict:
    return {
        "symbol": _safe_text(snapshot.get("symbol")),
        "company_name": _safe_text(snapshot.get("company_name")),
        "industry": _safe_text(snapshot.get("industry")),
        "exchange": _safe_text(snapshot.get("exchange")),
        "price": _safe_float(snapshot.get("price")),
        "change_value": _safe_float(snapshot.get("change_value")),
        "change_pct": _safe_float(snapshot.get("change_pct")),
        "volume": _safe_float(snapshot.get("volume")),
        "signal": _safe_text(snapshot.get("signal")) or "HOLD",
        "action": _safe_text(snapshot.get("action")) or "Tiếp tục theo dõi",
        "target": _safe_float(snapshot.get("target")),
        "stoploss": _safe_float(snapshot.get("stoploss")),
        "entry_price": _safe_float(snapshot.get("entry_price")),
        "holding": _safe_bool(snapshot.get("holding")),
        "signal_code": _safe_text(snapshot.get("signal_code")),
        "signal_side": _safe_text(snapshot.get("signal_side")),
        "snapshot_time": _safe_text(snapshot.get("snapshot_time")),
    }


def _build_item_from_stock_detail(payload: dict) -> dict:
    header = payload.get("header") or {}
    company = payload.get("company") or {}

    return {
        "symbol": _safe_text(header.get("symbol")),
        "company_name": _safe_text(company.get("company_name")) or _safe_text(header.get("company_name")),
        "industry": _safe_text(company.get("industry")) or _safe_text(header.get("industry")),
        "exchange": _safe_text(header.get("exchange")),
        "price": _safe_float(header.get("price")),
        "change_value": _safe_float(header.get("change_value")),
        "change_pct": _safe_float(header.get("change_pct")),
        "volume": _safe_float(header.get("volume")),
        "signal": _safe_text(header.get("signal")) or "HOLD",
        "action": _safe_text(header.get("action")) or "Tiếp tục theo dõi",
        "target": _safe_float(header.get("target")),
        "stoploss": _safe_float(header.get("stoploss")),
        "entry_price": _safe_float(header.get("entry_price")),
        "holding": _safe_bool(header.get("holding")),
        "signal_code": _safe_text(header.get("signal_code")),
        "signal_side": _safe_text(header.get("signal_side")),
        "snapshot_time": _safe_text(header.get("snapshot_time")),
    }


def get_dashboard_watchlist(
    user_id: str,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict:
    watchlist_symbols = list_watchlist_symbols(user_id)

    if not watchlist_symbols:
        return {
            "user_id": user_id,
            "summary": {
                "total": 0,
                "buy": 0,
                "hold": 0,
                "sell": 0,
                "failed": 0,
            },
            "items": [],
            "errors": [],
        }

    items: list[dict] = []
    signal_counts = {"BUY": 0, "HOLD": 0, "SELL": 0}
    errors: list[dict] = []

    snapshot_map = _load_snapshot_rows(watchlist_symbols, mode=mode, timeframe=timeframe)

    for symbol in watchlist_symbols:
        try:
            snapshot = snapshot_map.get(symbol)

            if snapshot:
                item = _build_item_from_snapshot(snapshot)
            else:
                payload = get_stock_detail_payload(symbol)
                item = _build_item_from_stock_detail(payload)

            if not item.get("symbol"):
                errors.append({"symbol": symbol, "error": "missing symbol in data"})
                continue

            items.append(item)

            signal = item.get("signal")
            if signal in signal_counts:
                signal_counts[signal] += 1

        except Exception as exc:
            print(f"[dashboard watchlist] failed symbol={symbol}: {exc}")
            traceback.print_exc()
            errors.append({"symbol": symbol, "error": str(exc)})
            continue

    return {
        "user_id": user_id,
        "summary": {
            "total": len(items),
            "buy": signal_counts["BUY"],
            "hold": signal_counts["HOLD"],
            "sell": signal_counts["SELL"],
            "failed": len(errors),
        },
        "items": items,
        "errors": errors,
    }