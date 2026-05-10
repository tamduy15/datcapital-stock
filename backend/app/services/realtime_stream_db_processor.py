from __future__ import annotations

import asyncio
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


def _set_quote(payload: dict) -> None:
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


class AppDBProcessor:
    async def process(self, message: dict[str, Any]) -> None:
        if not isinstance(message, dict):
            return

        event_type = str(message.get("event_type") or "").strip().lower()
        raw_data = message.get("raw_data")

        if not isinstance(raw_data, dict):
            return

        if event_type in {"board", "boardps", "connection_status", ""}:
            return

        if event_type == "stock":
            await self._process_stock(raw_data)
            return

        if event_type == "index":
            await self._process_index(raw_data)
            return

    async def _execute_with_retry(self, fn, retries: int = 3, delay: float = 0.15) -> bool:
        for attempt in range(retries):
            try:
                fn()
                return True
            except Exception as exc:
                message = str(exc)
                if attempt < retries - 1:
                    await asyncio.sleep(delay * (attempt + 1))
                    continue

                print({"processor": "db", "status": "error", "error": message})
                return False

        return False

    async def _process_stock(self, payload: dict[str, Any]) -> None:
        symbol = str(_pick(payload, "symbol", "sym", "code") or "").strip().upper()

        if not symbol:
            return

        exchange = _pick(payload, "exchange")

        last_price = _normalize_price(_pick(payload, "last_price", "lastPrice", "price", "mat"))
        reference_price = _normalize_price(_pick(payload, "reference_price", "ref_price", "reference", "r"))
        open_price = _normalize_price(_pick(payload, "open_price", "openPrice", "o"))
        high_price = _normalize_price(_pick(payload, "high_price", "highPrice", "h"))
        low_price = _normalize_price(_pick(payload, "low_price", "lowPrice", "l"))

        total_volume = _safe_int(_pick(payload, "total_volume", "totalVolume", "volume", "tv"))
        last_volume = _safe_int(_pick(payload, "last_volume", "lastVolume", "mv"))
        volume = total_volume if total_volume is not None else last_volume

        change_value = _safe_float(_pick(payload, "change", "change_value", "c"))
        change_pct = _safe_float(_pick(payload, "change_percent", "percent_change", "change_pct", "pc"))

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
            "source": "realtime_stream",
        }

        def _write():
            _set_quote(quote_payload)
            _apply_stock_overlay_to_postgres(
                symbol=symbol,
                last_price=last_price,
                reference_price=reference_price,
                change_value=change_value,
                change_pct=change_pct,
                volume=volume,
                snapshot_time=snapshot_time,
            )

        ok = await self._execute_with_retry(_write)
        if not ok:
            return

        print(
            {
                "processor": "stock",
                "symbol": symbol,
                "last_price": last_price,
                "volume": volume,
                "change_pct": change_pct,
                "snapshot_time": snapshot_time.isoformat(),
            }
        )

    async def _process_index(self, payload: dict[str, Any]) -> None:
        market_code = str(_pick(payload, "market_code", "mc") or "").strip()

        symbol_map = {
            "25": "VNINDEX",
            "19": "HNXINDEX",
            "24": "UPCOMINDEX",
            "VN30": "VN30",
        }

        symbol = str(_pick(payload, "symbol", "sym", "code") or "").strip().upper()
        if not symbol:
            symbol = symbol_map.get(market_code)

        if not symbol:
            return

        last_price = _normalize_price(_pick(payload, "current_index", "last_price", "lastPrice", "price"))
        open_price = _normalize_price(_pick(payload, "open_index", "open_price", "openPrice"))
        high_price = _normalize_price(_pick(payload, "high_index", "high_price", "highPrice"))
        low_price = _normalize_price(_pick(payload, "low_index", "low_price", "lowPrice"))
        volume = _safe_int(_pick(payload, "volume", "vol"))

        change_value = _safe_float(_pick(payload, "change", "abs_change", "change_value"))
        change_pct = _safe_float(_pick(payload, "percent_change", "change_percent", "change_pct"))

        reference_price = None
        if last_price is not None and change_value is not None:
            reference_price = last_price - change_value

        snapshot_time = _now()

        quote_payload = {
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
            "source": "realtime_stream",
        }

        def _write():
            _set_quote(quote_payload)

        ok = await self._execute_with_retry(_write)
        if not ok:
            return

        print(
            {
                "processor": "index",
                "symbol": symbol,
                "last_price": last_price,
                "volume": volume,
                "change_pct": change_pct,
                "snapshot_time": snapshot_time.isoformat(),
            }
        )