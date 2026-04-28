from __future__ import annotations

import asyncio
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
                if "Could not set lock on file" in message and attempt < retries - 1:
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

        snapshot_time = datetime.now()

        def _write():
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
                      price = COALESCE(?, price),
                      reference_price = COALESCE(?, reference_price),
                      change_value = COALESCE(?, change_value),
                      change_pct = COALESCE(?, change_pct),
                      volume = COALESCE(?, volume),
                      snapshot_time = ?
                    WHERE UPPER(symbol) = ?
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

        snapshot_time = datetime.now()

        def _write():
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