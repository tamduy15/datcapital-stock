from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

from app.db.postgres_sync import get_postgres_connection


def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parents[2]
    env_path = backend_dir / ".env"

    if env_path.exists():
        load_dotenv(env_path)

    load_dotenv()


def _redis_client():
    _load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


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


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _write_quote_to_redis(payload: dict) -> None:
    symbol = payload.get("symbol")
    if not symbol:
        return

    client = _redis_client()
    client.setex(
        f"dc:quote:{symbol}",
        300,
        json.dumps(payload, ensure_ascii=False),
    )


def _write_index_to_redis(payload: dict) -> None:
    symbol = payload.get("symbol")
    if not symbol:
        return

    client = _redis_client()
    client.setex(
        f"dc:quote:{symbol}",
        300,
        json.dumps(payload, ensure_ascii=False),
    )


def _apply_stock_overlay_to_postgres(
    *,
    symbol: str,
    last_price: float | None,
    reference_price: float | None,
    change_value: float | None,
    change_pct: float | None,
    volume: int | None,
    snapshot_time: datetime,
) -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE screener_snapshot_latest
                SET
                    price = COALESCE(%(price)s, price),
                    reference_price = COALESCE(%(reference_price)s, reference_price),
                    change_value = COALESCE(%(change_value)s, change_value),
                    change_pct = COALESCE(%(change_pct)s, change_pct),
                    volume = COALESCE(%(volume)s, volume),
                    snapshot_time = %(snapshot_time)s,
                    updated_at = now()
                WHERE UPPER(symbol) = UPPER(%(symbol)s)
                """,
                {
                    "symbol": symbol,
                    "price": last_price,
                    "reference_price": reference_price,
                    "change_value": change_value,
                    "change_pct": change_pct,
                    "volume": volume,
                    "snapshot_time": snapshot_time,
                },
            )

        con.commit()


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

    total_volume = _safe_int(_pick(payload, "total_volume", "totalVolume", "volume"))
    last_volume = _safe_int(_pick(payload, "last_volume", "lastVolume", "match_volume"))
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

    snapshot_time = _now()

    quote_payload = {
        "symbol": symbol,
        "exchange": str(exchange).strip().upper() if exchange else None,
        "price": last_price,
        "last_price": last_price,
        "change": change_value,
        "change_value": change_value,
        "change_pct": change_pct,
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "reference_price": reference_price,
        "volume": volume,
        "last_volume": volume,
        "value": value,
        "snapshot_time": _iso(snapshot_time),
        "updated_at": _iso(snapshot_time),
        "source": "realtime_webhook",
    }

    _write_quote_to_redis(quote_payload)

    _apply_stock_overlay_to_postgres(
        symbol=symbol,
        last_price=last_price,
        reference_price=reference_price,
        change_value=change_value,
        change_pct=change_pct,
        volume=volume,
        snapshot_time=snapshot_time,
    )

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
    reference_price = _normalize_price(_pick(payload, "reference_price", "ref_price", "reference"))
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

    snapshot_time = _now()

    index_payload = {
        "symbol": symbol,
        "price": last_price,
        "last_price": last_price,
        "change": change_value,
        "change_value": change_value,
        "change_pct": change_pct,
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "reference_price": reference_price,
        "volume": volume,
        "last_volume": volume,
        "snapshot_time": _iso(snapshot_time),
        "updated_at": _iso(snapshot_time),
        "source": "realtime_webhook",
    }

    _write_index_to_redis(index_payload)

    return {
        "ok": True,
        "event_type": "index",
        "symbol": symbol,
    }


def ingest_realtime_event(event_type: str, payload: dict[str, Any]) -> dict:
    normalized = (
        event_type
        or payload.get("event_type")
        or payload.get("type")
        or ""
    ).strip().lower()

    if normalized in {"stock", "stockps"}:
        return _ingest_stock(payload)

    if normalized == "index":
        return _ingest_index(payload)

    if normalized in {"board", "boardps", "connection_status"}:
        symbol = str(_pick(payload, "symbol", "sym", "code") or "").strip().upper()
        return {
            "ok": True,
            "event_type": normalized,
            "symbol": symbol,
            "ignored": True,
        }

    return {
        "ok": True,
        "ignored": True,
        "event_type": normalized or "unknown",
    }