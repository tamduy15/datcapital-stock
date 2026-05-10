from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

from app.db.postgres_sync import get_postgres_connection


INDEX_SYMBOLS = {
    "VNINDEX",
    "VN30",
    "VN30INDEX",
    "HNX",
    "HNXINDEX",
    "UPCOM",
    "UPCOMINDEX",
}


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
    number = _safe_float(value)

    if number is None:
        return None

    try:
        return int(number)
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _parse_datetime(value: Any) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text = str(value).strip()

    for candidate in [
        text,
        text.replace("Z", "+00:00"),
        text.replace(" ", "T"),
        text.replace(" ", "T").replace("Z", "+00:00"),
    ]:
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            pass

    return datetime.now(timezone.utc)


def _load_quote_payloads_from_redis(limit: int | None = None) -> list[dict]:
    client = _redis_client()

    payloads: list[dict] = []

    for key in client.scan_iter("dc:quote:*"):
        raw = client.get(key)

        if not raw:
            continue

        try:
            payload = json.loads(raw)
        except Exception:
            continue

        symbol = str(payload.get("symbol") or "").strip().upper()

        if not symbol:
            continue

        payload["symbol"] = symbol
        payloads.append(payload)

        if limit and len(payloads) >= limit:
            break

    return payloads


def _is_index_symbol(symbol: str) -> bool:
    return symbol.upper() in INDEX_SYMBOLS


def _build_stock_overlay_payload(payload: dict) -> dict | None:
    symbol = str(payload.get("symbol") or "").strip().upper()

    if not symbol or _is_index_symbol(symbol):
        return None

    price = _safe_float(
        payload.get("price")
        or payload.get("last_price")
        or payload.get("close_price")
    )

    reference_price = _safe_float(payload.get("reference_price"))

    change_value = _safe_float(
        payload.get("change_value")
        or payload.get("change")
    )

    change_pct = _safe_float(payload.get("change_pct"))

    if change_value is None and price is not None and reference_price not in (None, 0):
        change_value = price - reference_price

    if change_pct is None and change_value is not None and reference_price not in (None, 0):
        change_pct = (change_value / reference_price) * 100.0

    volume = _safe_int(
        payload.get("volume")
        or payload.get("last_volume")
        or payload.get("total_volume")
    )

    snapshot_time = _parse_datetime(
        payload.get("snapshot_time")
        or payload.get("updated_at")
    )

    return {
        "symbol": symbol,
        "exchange": _safe_text(payload.get("exchange")),
        "price": price,
        "reference_price": reference_price,
        "change_value": change_value,
        "change_pct": change_pct,
        "volume": volume,
        "snapshot_time": snapshot_time,
    }


def _apply_stock_overlay_to_postgres(rows: list[dict]) -> int:
    if not rows:
        return 0

    sql = """
    UPDATE screener_snapshot_latest
    SET
        exchange = COALESCE(%(exchange)s, exchange),
        price = COALESCE(%(price)s, price),
        reference_price = COALESCE(%(reference_price)s, reference_price),
        change_value = COALESCE(%(change_value)s, change_value),
        change_pct = COALESCE(%(change_pct)s, change_pct),
        volume = COALESCE(%(volume)s, volume),
        snapshot_time = %(snapshot_time)s,
        updated_at = now()
    WHERE UPPER(symbol) = UPPER(%(symbol)s)
    """

    updated = 0

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for row in rows:
                cur.execute(sql, row)
                updated += cur.rowcount or 0

        con.commit()

    return updated


def ingest_realtime_market_data(stock_limit: int | None = None) -> dict:
    """
    Compatibility entrypoint.

    Legacy behavior:
      - read data/realtime/market_data.db through DuckDB
      - write quote_snapshot_latest and screener_snapshot_latest in DuckDB

    Current behavior:
      - read realtime quote payloads from Redis dc:quote:*
      - overlay stock quote fields into PostgreSQL screener_snapshot_latest
      - index quotes remain in Redis dc:quote:{INDEX}
    """
    payloads = _load_quote_payloads_from_redis(limit=stock_limit)

    stock_payloads = []
    index_count = 0

    for payload in payloads:
        symbol = str(payload.get("symbol") or "").strip().upper()

        if not symbol:
            continue

        if _is_index_symbol(symbol):
            index_count += 1
            continue

        overlay = _build_stock_overlay_payload(payload)

        if overlay:
            stock_payloads.append(overlay)

    updated = _apply_stock_overlay_to_postgres(stock_payloads)

    return {
        "ok": True,
        "source": "redis_to_postgres_overlay",
        "redis_quote_rows": len(payloads),
        "stockps_rows": len(stock_payloads),
        "quote_upserted": len(payloads),
        "screener_overlay_updated": updated,
        "index_upserted": index_count,
    }