from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.postgres_sync import get_postgres_connection
from app.db.repos.watchlist_repo import list_watchlist_symbols
from app.db.repos.live_quote_repo import get_many_live_quotes
from app.db.repos.live_signal_repo import get_many_live_signals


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

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "t"}

    try:
        if pd.isna(value):
            return False
    except Exception:
        pass

    return bool(value)


def _pick(payload: dict, *keys: str):
    for key in keys:
        value = payload.get(key)

        if value is not None:
            return value

    return None


def _load_snapshot_rows(
    symbols: list[str],
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, dict]:
    cleaned = [str(x).upper().strip() for x in symbols if str(x).strip()]
    if not cleaned:
        return {}

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    s.symbol,
                    COALESCE(s.company_name, cm.company_name) AS company_name,
                    COALESCE(s.industry, cm.industry) AS industry,
                    COALESCE(s.exchange, cm.exchange) AS exchange,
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
                LEFT JOIN company_master cm
                  ON UPPER(cm.symbol) = UPPER(s.symbol)
                WHERE UPPER(s.symbol) = ANY(%(symbols)s)
                  AND UPPER(s.mode) = UPPER(%(mode)s)
                  AND UPPER(s.timeframe) = UPPER(%(timeframe)s)
                """,
                {
                    "symbols": cleaned,
                    "mode": mode,
                    "timeframe": timeframe,
                },
            )
            rows = cur.fetchall()

    out: dict[str, dict] = {}

    for row in rows:
        symbol = _safe_text(row.get("symbol"))
        if not symbol:
            continue

        symbol = symbol.upper()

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


def _status_signal_from_payload(signal_payload: dict, fallback_signal: str | None) -> str:
    signal = _safe_text(signal_payload.get("signal")) or fallback_signal or "HOLD"
    signal = signal.upper()

    signal_code = _safe_text(
        _pick(signal_payload, "signal_code", "last_signal_code")
    )
    signal_side = _safe_text(
        _pick(signal_payload, "signal_side", "side")
    )
    holding = _safe_bool(signal_payload.get("holding"))

    if holding:
        return "HOLD"

    if signal in {"BUY", "HOLD", "SELL"}:
        return signal

    if signal_side and signal_side.upper() in {"BUY", "SELL"}:
        return signal_side.upper()

    if signal_code:
        upper = signal_code.upper()
        if upper.startswith("BUY"):
            return "BUY"
        if upper.startswith("SELL"):
            return "SELL"

    return "HOLD"


def get_live_watchlist(
    user_id: str,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict:
    symbols = list_watchlist_symbols(user_id)

    if not symbols:
        return {
            "user_id": user_id,
            "source": "postgres+redis",
            "summary": {"total": 0, "buy": 0, "hold": 0, "sell": 0, "failed": 0},
            "items": [],
            "errors": [],
        }

    symbols = [str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()]

    snapshot_map = _load_snapshot_rows(symbols, mode=mode, timeframe=timeframe)
    live_quote_map = get_many_live_quotes(symbols)
    live_signal_map = get_many_live_signals(symbols, mode=mode, timeframe=timeframe)

    items: list[dict] = []
    signal_counts = {"BUY": 0, "HOLD": 0, "SELL": 0}

    for symbol in symbols:
        base = snapshot_map.get(symbol, {"symbol": symbol})
        quote = live_quote_map.get(symbol, {})
        signal_payload = live_signal_map.get(symbol, {})

        price = _safe_float(_pick(quote, "price", "last_price"))
        change_value = _safe_float(_pick(quote, "change_value", "change"))
        change_pct = _safe_float(quote.get("change_pct"))
        volume = _safe_float(_pick(quote, "volume", "last_volume"))

        signal = _status_signal_from_payload(
            signal_payload,
            fallback_signal=_safe_text(base.get("signal")),
        )

        signal_code = (
            _safe_text(_pick(signal_payload, "signal_code", "last_signal_code"))
            or _safe_text(base.get("signal_code"))
        )

        signal_side = (
            _safe_text(_pick(signal_payload, "signal_side", "side"))
            or _safe_text(base.get("signal_side"))
        )

        action = (
            _safe_text(signal_payload.get("action"))
            or _safe_text(base.get("action"))
            or "Tiếp tục theo dõi"
        )

        entry_price = _safe_float(signal_payload.get("entry_price"))
        if entry_price is None:
            entry_price = _safe_float(base.get("entry_price"))

        target = _safe_float(_pick(signal_payload, "target", "target1"))
        if target is None:
            target = _safe_float(base.get("target"))

        stoploss = _safe_float(_pick(signal_payload, "stoploss", "stop_loss"))
        if stoploss is None:
            stoploss = _safe_float(base.get("stoploss"))

        holding = (
            _safe_bool(signal_payload.get("holding"))
            if signal_payload
            else _safe_bool(base.get("holding"))
        )

        snapshot_time = (
            _safe_text(_pick(quote, "snapshot_time", "updated_at"))
            or _safe_text(_pick(signal_payload, "updated_at", "snapshot_time"))
            or _safe_text(base.get("snapshot_time"))
        )

        item = {
            "symbol": symbol,
            "company_name": _safe_text(base.get("company_name")),
            "industry": _safe_text(base.get("industry")),
            "exchange": _safe_text(quote.get("exchange")) or _safe_text(base.get("exchange")),
            "price": price if price is not None else _safe_float(base.get("price")),
            "change_value": change_value if change_value is not None else _safe_float(base.get("change_value")),
            "change_pct": change_pct if change_pct is not None else _safe_float(base.get("change_pct")),
            "volume": volume if volume is not None else _safe_float(base.get("volume")),
            "signal": signal,
            "signal_code": signal_code,
            "signal_side": signal_side,
            "action": action,
            "entry_price": entry_price,
            "target": target,
            "stoploss": stoploss,
            "holding": holding,
            "snapshot_time": snapshot_time,
        }

        items.append(item)

        if signal in signal_counts:
            signal_counts[signal] += 1
        else:
            signal_counts["HOLD"] += 1

    return {
        "user_id": user_id,
        "source": "postgres+redis",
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