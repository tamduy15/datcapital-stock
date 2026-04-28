from __future__ import annotations

from datetime import datetime
from typing import Any

from app.db.duckdb import get_duckdb_connection


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    try:
        return int(raw)
    except Exception:
        return None


def _pick(payload: dict[str, Any], *keys: str):
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]
    return None


def _normalize_price(value: Any) -> float | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    if raw > 1000:
        return raw / 1000.0
    return raw


def _ingest_stock(payload: dict[str, Any]) -> dict:
    symbol = str(_pick(payload, "symbol", "sym", "code") or "").strip().upper()
    if not symbol:
        return {"ok": False, "skipped": True, "reason": "missing symbol"}

    exchange = _pick(payload, "exchange")

    last_price = _normalize_price(
        _pick(payload, "last_price", "lastPrice", "match_price", "close_price", "price", "close")
    )
    reference_price = _normalize_price(
        _pick(payload, "reference_price", "ref_price", "reference")
    )
    open_price = _normalize_price(_pick(payload, "open_price", "openPrice", "open"))
    high_price = _normalize_price(_pick(payload, "high_price", "highPrice", "high"))
    low_price = _normalize_price(_pick(payload, "low_price", "lowPrice", "low"))

    total_volume = _safe_int(
        _pick(payload, "total_volume", "totalVolume", "volume")
    )
    last_volume = _safe_int(
        _pick(payload, "last_volume", "lastVolume", "match_volume")
    )
    volume = total_volume if total_volume is not None else last_volume

    change_value = _safe_float(_pick(payload, "change", "change_value"))
    change_pct = _safe_float(_pick(payload, "change_percent", "change_pct"))

    if change_value is None and last_price is not None and reference_price not in (None, 0):
        change_value = last_price - reference_price

    if change_pct is None and change_value is not None and reference_price not in (None, 0):
        change_pct = (change_value / reference_price) * 100.0

    value = None
    if last_price is not None and volume is not None:
        value = last_price * volume

    snapshot_time = datetime.now()

    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT OR REPLACE INTO quote_snapshot_latest (
              symbol,
              exchange,
              last_price,
              change,
              change_pct,
              open,
              high,
              low,
              reference_price,
              volume,
              value,
              snapshot_time
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                symbol,
                exchange,
                last_price,
                change_value,
                change_pct,
                open_price,
                high_price,
                low_price,
                reference_price,
                volume,
                value,
                snapshot_time,
            ],
        )

        con.execute(
            """
            UPDATE screener_snapshot_latest
            SET
              price = ?,
              reference_price = ?,
              change_value = ?,
              change_pct = ?,
              volume = ?,
              snapshot_time = ?
            WHERE symbol = ?
            """,
            [
                last_price,
                reference_price,
                change_value,
                change_pct,
                volume,
                snapshot_time,
                symbol,
            ],
        )
        con.commit()

    return {
        "ok": True,
        "event_type": "stock",
        "symbol": symbol,
        "last_price": last_price,
        "volume": volume,
    }


def _ingest_index(payload: dict[str, Any]) -> dict:
    symbol = str(_pick(payload, "symbol", "sym", "code") or "").strip().upper()
    if not symbol:
        return {"ok": False, "skipped": True, "reason": "missing symbol"}

    last_price = _normalize_price(
        _pick(payload, "last_price", "lastPrice", "match_price", "close_price", "price", "close")
    )
    reference_price = _normalize_price(
        _pick(payload, "reference_price", "ref_price", "reference")
    )
    open_price = _normalize_price(_pick(payload, "open_price", "openPrice", "open"))
    high_price = _normalize_price(_pick(payload, "high_price", "highPrice", "high"))
    low_price = _normalize_price(_pick(payload, "low_price", "lowPrice", "low"))
    volume = _safe_int(_pick(payload, "total_volume", "totalVolume", "volume"))

    change_value = _safe_float(_pick(payload, "change", "change_value"))
    change_pct = _safe_float(_pick(payload, "change_percent", "change_pct"))

    if change_value is None and last_price is not None and reference_price not in (None, 0):
        change_value = last_price - reference_price

    if change_pct is None and change_value is not None and reference_price not in (None, 0):
        change_pct = (change_value / reference_price) * 100.0

    snapshot_time = datetime.now()

    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT OR REPLACE INTO market_index_snapshot_latest (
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
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                symbol,
                None,
                last_price,
                change_value,
                change_pct,
                open_price,
                high_price,
                low_price,
                reference_price,
                volume,
                snapshot_time,
            ],
        )
        con.commit()

    return {"ok": True, "event_type": "index", "symbol": symbol}


def ingest_realtime_event(event_type: str, payload: dict[str, Any]) -> dict:
    normalized = (event_type or payload.get("event_type") or payload.get("type") or "").strip().lower()

    if normalized in {"stock", "stockps"}:
        return _ingest_stock(payload)

    if normalized == "index":
        return _ingest_index(payload)

    if normalized in {"board", "boardps", "connection_status"}:
        symbol = str(_pick(payload, "symbol", "sym", "code") or "").strip().upper()
        return {"ok": True, "event_type": normalized, "symbol": symbol, "ignored": True}

    return {"ok": True, "ignored": True, "event_type": normalized or "unknown"}