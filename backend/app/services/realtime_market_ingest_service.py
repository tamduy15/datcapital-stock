from __future__ import annotations
from app.utils.exchange import normalize_exchange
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


DNSE_SOURCE_PREFIX = "dnse_"


def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parents[2]
    env_path = backend_dir / ".env"

    if env_path.exists():
        load_dotenv(env_path)

    load_dotenv()


def _redis_client() -> redis.Redis:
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


def _is_index_symbol(symbol: str) -> bool:
    return symbol.upper() in INDEX_SYMBOLS


def _payload_source(payload: dict[str, Any]) -> str:
    return str(
        payload.get("source")
        or payload.get("source_orderbook")
        or payload.get("source_trade")
        or ""
    ).strip()


def _is_dnse_live_payload(payload: dict[str, Any]) -> bool:
    """
    Chỉ ingest payload thật sự đến từ DNSE realtime.

    Không ingest:
    - vnstock_market_quote_snapshot
    - vnstock_market_quote_seed
    - dc:snapshot:quote:* đã merge vào dc:quote:*
    """
    source = _payload_source(payload)

    if source.startswith(DNSE_SOURCE_PREFIX):
        return True

    if bool(payload.get("quote_is_live")) and source.startswith(DNSE_SOURCE_PREFIX):
        return True

    return False


def _load_quote_payloads_from_redis(limit: int | None = None) -> list[dict[str, Any]]:
    client = _redis_client()
    payloads: list[dict[str, Any]] = []

    for key in client.scan_iter("dc:quote:*", count=500):
        raw = client.get(key)

        if not raw:
            continue

        try:
            payload = json.loads(raw)
        except Exception:
            continue

        if not isinstance(payload, dict):
            continue

        symbol = str(payload.get("symbol") or "").strip().upper()

        if not symbol:
            continue

        payload["symbol"] = symbol

        # CHUẨN HOÁ: Redis có thể chứa snapshot Vnstock để ngoài phiên không trắng giá.
        # Ingest realtime chỉ nhận DNSE, không nhận snapshot.
        if not _is_dnse_live_payload(payload):
            continue

        payloads.append(payload)

        if limit and len(payloads) >= limit:
            break

    return payloads


def _build_stock_overlay_payload(payload: dict[str, Any]) -> dict | None:
    symbol = str(payload.get("symbol") or "").strip().upper()

    if not symbol or _is_index_symbol(symbol):
        return None

    price = _safe_float(
        payload.get("price")
        if payload.get("price") is not None
        else payload.get("last_price")
        if payload.get("last_price") is not None
        else payload.get("close_price")
    )

    reference_price = _safe_float(payload.get("reference_price"))

    change_value = _safe_float(
        payload.get("change_value")
        if payload.get("change_value") is not None
        else payload.get("change")
    )

    change_pct = _safe_float(payload.get("change_pct"))

    if change_value is None and price is not None and reference_price not in (None, 0):
        change_value = price - reference_price

    if change_pct is None and change_value is not None and reference_price not in (None, 0):
        change_pct = (change_value / reference_price) * 100.0

    volume = _safe_int(
        payload.get("volume")
        if payload.get("volume") is not None
        else payload.get("total_volume")
        if payload.get("total_volume") is not None
        else payload.get("last_volume")
    )

    snapshot_time = _parse_datetime(
        payload.get("snapshot_time")
        or payload.get("updated_at")
    )

    return {
        "symbol": symbol,

        # DNSE không phải source-of-truth cho ngành/tên công ty.
        # Exchange nếu có thì được phép bổ sung, không được bắt buộc.
        "exchange": normalize_exchange(payload.get("exchange")),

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
    CHUẨN HOÁ LUỒNG:

    DNSE realtime:
      Redis dc:quote:{symbol}
        -> chỉ overlay các field giao dịch vào PostgreSQL screener_snapshot_latest.

    Không làm:
      - Không thay company_name.
      - Không thay industry.
      - Không thay signal/action/entry/target/stoploss.
      - Không ingest Vnstock snapshot giả làm realtime.

    Vnstock/database vẫn là nền.
    DNSE chỉ là lớp nóng trong phiên.
    """
    payloads = _load_quote_payloads_from_redis(limit=stock_limit)

    stock_payloads: list[dict] = []
    index_count = 0
    skipped_index = 0

    for payload in payloads:
        symbol = str(payload.get("symbol") or "").strip().upper()

        if not symbol:
            continue

        if _is_index_symbol(symbol):
            index_count += 1
            skipped_index += 1
            continue

        overlay = _build_stock_overlay_payload(payload)

        if overlay:
            stock_payloads.append(overlay)

    updated = _apply_stock_overlay_to_postgres(stock_payloads)

    return {
        "ok": True,
        "source": "dnse_redis_to_postgres_overlay",
        "redis_dnse_quote_rows": len(payloads),
        "stock_overlay_rows": len(stock_payloads),
        "screener_overlay_updated": updated,
        "index_seen": index_count,
        "index_skipped": skipped_index,
        "note": "DNSE chỉ overlay giá/volume/change vào screener_snapshot_latest; nền Vnstock/Datcap không bị replace.",
    }
