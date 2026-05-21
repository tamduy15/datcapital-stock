from __future__ import annotations

import asyncio
import json
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

from app.db.postgres_sync import get_postgres_connection


QUOTE_TTL_SECONDS = 300
INDEX_TTL_SECONDS = 300

PROCESSOR_LOG_LEVEL = os.getenv("REALTIME_PROCESSOR_LOG", "important").strip().lower()
PROCESSOR_STATS_INTERVAL_SECONDS = int(
    os.getenv("REALTIME_PROCESSOR_STATS_INTERVAL_SECONDS", "15")
)

# Chưa tự ghi index stream vào dashboard key cho tới khi test chốt.
WRITE_STREAM_INDEX_TO_MAIN_KEYS = os.getenv("STREAM_INDEX_TO_MAIN", "0") == "1"

MAIN_INDEX_MARKET_CODES = {"10", "11", "02", "03"}

INDEX_SYMBOL_ALIASES = {
    "VNINDEX": "VNINDEX",
    "VN30": "VN30",
    "VN30INDEX": "VN30",
    "HNX": "HNX",
    "HNXINDEX": "HNX",
    "UPCOM": "UPCOM",
    "UPCOMINDEX": "UPCOM",
}

# Mapping đã đối chiếu bằng dc:index hiện hữu và dc:index_stream.
INDEX_MARKET_CODE_MAP = {
    "10": "VNINDEX",
    "11": "VN30",
    "02": "HNX",
    "03": "UPCOM",

    "VNINDEX": "VNINDEX",
    "VN": "VNINDEX",
    "VN30": "VN30",
    "HNX": "HNX",
    "HNXINDEX": "HNX",
    "UPCOM": "UPCOM",
    "UPCOMINDEX": "UPCOM",
}


def _should_log_processor(event_type: str, *, market_code: str | None = None) -> bool:
    if PROCESSOR_LOG_LEVEL == "off":
        return False

    if PROCESSOR_LOG_LEVEL == "debug":
        return True

    if event_type == "stats":
        return True

    if event_type == "stock":
        return True

    if event_type == "index" and market_code in MAIN_INDEX_MARKET_CODES:
        return True

    return False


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
    raw = _safe_float(value)

    if raw is None:
        return None

    try:
        return int(raw)
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _pick(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]

    return None


def _normalize_symbol(value: Any) -> str | None:
    symbol = str(value or "").strip().upper()
    return symbol or None


def _normalize_stock_price(value: Any) -> float | None:
    raw = _safe_float(value)

    if raw is None:
        return None

    # Giá cổ phiếu VN trong stream hiện trả đúng đơn vị.
    # Giữ fallback cho nguồn *1000 nếu sau này gặp payload khác.
    if raw > 1000:
        return raw / 1000.0

    return raw


def _normalize_index_value(value: Any) -> float | None:
    # Index stream trả đúng đơn vị, không chia /1000.
    return _safe_float(value)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_datetime(value: Any) -> datetime:
    if value is None:
        return _now()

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

    return _now()


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _redis_get_json(key: str) -> dict[str, Any] | None:
    client = _redis_client()

    try:
        raw = client.get(key)
    except Exception:
        return None

    if not raw:
        return None

    try:
        payload = json.loads(raw)
        return payload if isinstance(payload, dict) else None
    except Exception:
        return None


def _redis_set_json(key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
    client = _redis_client()
    client.setex(key, ttl_seconds, json.dumps(payload, ensure_ascii=False))


def _quote_key(symbol: str) -> str:
    return f"dc:quote:{str(symbol).upper().strip()}"


def _index_key(symbol: str) -> str:
    clean = str(symbol).upper().strip()
    clean = INDEX_SYMBOL_ALIASES.get(clean, clean)
    return f"dc:index:{clean}"


def _index_stream_key(market_code: str) -> str:
    clean = str(market_code or "").upper().strip()
    return f"dc:index_stream:{clean}"

def _audit_key(event_type: str) -> str:
    return f"dc:audit:derivative:last:{event_type}"


def _set_audit_payload(event_type: str, payload: dict[str, Any], ttl_seconds: int = 1800) -> None:
    audit_payload = {
        "event_type": event_type,
        "payload": payload,
        "written_at": _iso(_now()),
    }
    _redis_set_json(_audit_key(event_type), audit_payload, ttl_seconds=ttl_seconds)


def _get_existing_quote(symbol: str) -> dict[str, Any]:
    return _redis_get_json(_quote_key(symbol)) or {}


def _set_quote(symbol: str, payload: dict[str, Any], ttl_seconds: int = QUOTE_TTL_SECONDS) -> None:
    _redis_set_json(_quote_key(symbol), payload, ttl_seconds=ttl_seconds)


def _set_index(symbol: str, payload: dict[str, Any], ttl_seconds: int = INDEX_TTL_SECONDS) -> None:
    _redis_set_json(_index_key(symbol), payload, ttl_seconds=ttl_seconds)


def _set_index_stream(
    market_code: str,
    payload: dict[str, Any],
    ttl_seconds: int = INDEX_TTL_SECONDS,
) -> None:
    _redis_set_json(_index_stream_key(market_code), payload, ttl_seconds=ttl_seconds)


def _merge_payload(existing: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = dict(existing)

    for key, value in patch.items():
        if value is not None:
            merged[key] = value
        elif key not in merged:
            merged[key] = value

    return merged


def _signed_number_from_flag(value: Any, flag: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None

    clean_flag = str(flag or "").strip().lower()

    # Probe thực tế:
    # i = tăng, d = giảm, e = tham chiếu.
    if clean_flag == "d":
        return -abs(number)

    if clean_flag == "i":
        return abs(number)

    if clean_flag == "e":
        return 0.0

    return number


def _derive_reference_from_stock_event(
    *,
    last_price: float | None,
    signed_change_value: float | None,
) -> float | None:
    if last_price is None or signed_change_value is None:
        return None

    return last_price - signed_change_value


def _calculate_change(
    *,
    last_price: float | None,
    reference_price: float | None,
    change_value: float | None,
    change_pct: float | None,
) -> tuple[float | None, float | None]:
    if last_price is not None and reference_price not in (None, 0):
        next_change_value = last_price - reference_price
        next_change_pct = (next_change_value / reference_price) * 100.0
        return next_change_value, next_change_pct

    return change_value, change_pct


def _force_recalculate_change_fields(payload: dict[str, Any]) -> dict[str, Any]:
    last_price = _safe_float(payload.get("last_price") or payload.get("price"))
    reference_price = _safe_float(payload.get("reference_price"))

    if last_price is None:
        payload["change"] = None
        payload["change_value"] = None
        payload["change_pct"] = None
        return payload

    payload["price"] = last_price
    payload["last_price"] = last_price

    if reference_price in (None, 0):
        payload["change"] = None
        payload["change_value"] = None
        payload["change_pct"] = None
        return payload

    change_value = last_price - reference_price
    change_pct = (change_value / reference_price) * 100.0

    payload["reference_price"] = reference_price
    payload["change"] = change_value
    payload["change_value"] = change_value
    payload["change_pct"] = change_pct

    return payload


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
    if (
        last_price is None
        and reference_price is None
        and change_value is None
        and change_pct is None
        and volume is None
    ):
        return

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


def _extract_payload(message: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    event_type = str(message.get("event_type") or "").strip().lower()

    raw_data = message.get("raw_data")
    if isinstance(raw_data, dict):
        payload = dict(raw_data)
        payload.setdefault("event_type", event_type)
        return event_type, payload

    return event_type, message


def _build_orderbook_patch(payload: dict[str, Any]) -> dict[str, Any]:
    side = str(payload.get("side") or "").strip().upper()
    snapshot_time = _parse_datetime(payload.get("timestamp"))

    patch: dict[str, Any] = {
        "symbol": _normalize_symbol(payload.get("symbol")),
        "snapshot_time": _iso(snapshot_time),
        "updated_at": _iso(snapshot_time),
        "sequence": _safe_int(payload.get("sequence")),
        "trans_id": _safe_text(payload.get("trans_id")),
        "time_server": _safe_text(payload.get("time_server")),
        "source_orderbook": "realtime_stream_board",
    }

    if side == "B":
        patch.update(
            {
                "bid_price_1": _normalize_stock_price(payload.get("price_1")),
                "bid_volume_1": _safe_int(payload.get("volume_1")),
                "bid_vol_1": _safe_int(payload.get("volume_1")),
                "bid_price_2": _normalize_stock_price(payload.get("price_2")),
                "bid_volume_2": _safe_int(payload.get("volume_2")),
                "bid_vol_2": _safe_int(payload.get("volume_2")),
                "bid_price_3": _normalize_stock_price(payload.get("price_3")),
                "bid_volume_3": _safe_int(payload.get("volume_3")),
                "bid_vol_3": _safe_int(payload.get("volume_3")),
            }
        )
    elif side == "S":
        patch.update(
            {
                "ask_price_1": _normalize_stock_price(payload.get("price_1")),
                "ask_volume_1": _safe_int(payload.get("volume_1")),
                "ask_vol_1": _safe_int(payload.get("volume_1")),
                "ask_price_2": _normalize_stock_price(payload.get("price_2")),
                "ask_volume_2": _safe_int(payload.get("volume_2")),
                "ask_vol_2": _safe_int(payload.get("volume_2")),
                "ask_price_3": _normalize_stock_price(payload.get("price_3")),
                "ask_volume_3": _safe_int(payload.get("volume_3")),
                "ask_vol_3": _safe_int(payload.get("volume_3")),
            }
        )

    return patch


def _build_oddlot_patch(payload: dict[str, Any]) -> dict[str, Any]:
    symbol = _normalize_symbol(_pick(payload, "symbol", "sym", "code"))
    snapshot_time = _parse_datetime(payload.get("timestamp"))

    return {
        "symbol": symbol,
        "oddlot_last_price": _normalize_stock_price(
            _pick(payload, "last_price", "lastPrice", "match_price", "price")
        ),
        "oddlot_last_volume": _safe_int(
            _pick(payload, "last_volume", "lastVolume", "match_volume", "volume")
        ),
        "oddlot_reference_price": _normalize_stock_price(
            _pick(payload, "reference_price", "ref_price", "reference")
        ),
        "oddlot_bid_price_1": _normalize_stock_price(payload.get("bid_price_1")),
        "oddlot_bid_volume_1": _safe_int(payload.get("bid_volume_1")),
        "oddlot_ask_price_1": _normalize_stock_price(payload.get("ask_price_1")),
        "oddlot_ask_volume_1": _safe_int(payload.get("ask_volume_1")),
        "oddlot_sequence": _safe_int(payload.get("sequence")),
        "oddlot_trans_id": _safe_text(payload.get("trans_id")),
        "oddlot_snapshot_time": _iso(snapshot_time),
        "oddlot_source": "realtime_stream_soddlot",
    }


def _build_trade_quote_patch(
    payload: dict[str, Any],
    *,
    source_event_type: str,
) -> dict[str, Any]:
    symbol = _normalize_symbol(_pick(payload, "symbol", "sym", "code"))
    snapshot_time = _parse_datetime(payload.get("timestamp"))

    last_price = _normalize_stock_price(
        _pick(
            payload,
            "last_price",
            "lastPrice",
            "match_price",
            "close_price",
            "price",
            "close",
            "mat",
        )
    )

    raw_change_value = _pick(payload, "change", "change_value", "c")
    raw_change_pct = _pick(
        payload,
        "change_percent",
        "percent_change",
        "change_pct",
        "pc",
    )
    change_flag = _pick(payload, "change_flag", "flag")

    signed_change_value = _signed_number_from_flag(raw_change_value, change_flag)
    signed_change_pct = _signed_number_from_flag(raw_change_pct, change_flag)

    reference_price = _normalize_stock_price(
        _pick(payload, "reference_price", "ref_price", "reference", "r")
    )

    if reference_price is None:
        reference_price = _derive_reference_from_stock_event(
            last_price=last_price,
            signed_change_value=signed_change_value,
        )

    open_price = _normalize_stock_price(_pick(payload, "open_price", "openPrice", "open", "o"))
    high_price = _normalize_stock_price(_pick(payload, "high_price", "highPrice", "high", "h"))
    low_price = _normalize_stock_price(_pick(payload, "low_price", "lowPrice", "low", "l"))

    total_volume = _safe_int(_pick(payload, "total_volume", "totalVolume", "volume", "tv"))
    last_volume = _safe_int(_pick(payload, "last_volume", "lastVolume", "match_volume", "mv"))

    volume = total_volume if total_volume is not None else last_volume

    change_value, change_pct = _calculate_change(
        last_price=last_price,
        reference_price=reference_price,
        change_value=signed_change_value,
        change_pct=signed_change_pct,
    )

    value = None
    if last_price is not None and volume is not None:
        value = last_price * volume

    return {
        "symbol": symbol,
        "exchange": _safe_text(payload.get("exchange")),
        "price": last_price,
        "last_price": last_price,
        "change": change_value,
        "change_value": change_value,
        "change_pct": change_pct,
        "change_flag": _safe_text(payload.get("change_flag")),
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "reference_price": reference_price,
        "volume": volume,
        "last_volume": last_volume,
        "average_price": _normalize_stock_price(payload.get("average_price")),
        "value": value,
        "ceiling_price": _normalize_stock_price(payload.get("ceiling_price")),
        "floor_price": _normalize_stock_price(payload.get("floor_price")),
        "sequence": _safe_int(payload.get("sequence")),
        "session_id": _safe_text(payload.get("session_id")),
        "side": _safe_text(payload.get("side")),
        "trans_id": _safe_text(payload.get("trans_id")),
        "time_server": _safe_text(payload.get("time_server")),
        "snapshot_time": _iso(snapshot_time),
        "updated_at": _iso(snapshot_time),
        "source": "realtime_stream",
        "source_event_type": source_event_type,
    }


def _build_index_payload(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    market_code = str(_pick(payload, "market_code", "mc", "hash_value") or "").strip().upper()
    if not market_code:
        market_code = "UNKNOWN"

    symbol = INDEX_MARKET_CODE_MAP.get(market_code, f"INDEX_{market_code}")

    current_index = _normalize_index_value(
        _pick(
            payload,
            "current_index",
            "last_price",
            "lastPrice",
            "close_price",
            "price",
            "index",
        )
    )
    change_value = _safe_float(_pick(payload, "change", "change_value"))
    change_pct = _safe_float(_pick(payload, "percent_change", "change_percent", "change_pct"))

    reference_price = None
    if current_index is not None and change_value is not None:
        reference_price = current_index - change_value

    snapshot_time = _parse_datetime(payload.get("timestamp"))

    index_payload = {
        "symbol": symbol,
        "market_code": market_code,
        "name": symbol,
        "price": current_index,
        "last_price": current_index,
        "change": change_value,
        "change_value": change_value,
        "change_pct": change_pct,
        "reference_price": reference_price,
        "open": _normalize_index_value(payload.get("open_index")),
        "high": _normalize_index_value(payload.get("high_index")),
        "low": _normalize_index_value(payload.get("low_index")),
        "volume": _safe_int(payload.get("volume")),
        "value": _safe_float(payload.get("value")),
        "status": _safe_text(payload.get("status")),
        "advances": _safe_int(payload.get("advances")),
        "declines": _safe_int(payload.get("declines")),
        "unchanged": _safe_int(payload.get("unchanged")),
        "sequence": _safe_int(payload.get("sequence")),
        "trans_id": _safe_text(payload.get("trans_id")),
        "time_server": _safe_text(payload.get("time")),
        "snapshot_time": _iso(snapshot_time),
        "updated_at": _iso(snapshot_time),
        "source": "realtime_stream_index",
    }

    return market_code, index_payload


class AppDBProcessor:
    def __init__(self) -> None:
        self._event_counts: Counter[str] = Counter()
        self._stock_counts: Counter[str] = Counter()
        self._index_counts: Counter[str] = Counter()
        self._last_stats_at = time.monotonic()

    def _record_event(self, event_type: str, payload: dict[str, Any]) -> None:
        self._event_counts[event_type] += 1

        symbol = _normalize_symbol(payload.get("symbol"))
        if event_type == "stock" and symbol:
            self._stock_counts[symbol] += 1

        market_code = _safe_text(payload.get("market_code"))
        if event_type == "index" and market_code:
            self._index_counts[market_code] += 1

    def _maybe_log_stats(self) -> None:
        if PROCESSOR_STATS_INTERVAL_SECONDS <= 0:
            return

        now = time.monotonic()
        if now - self._last_stats_at < PROCESSOR_STATS_INTERVAL_SECONDS:
            return

        self._last_stats_at = now

        if not _should_log_processor("stats"):
            self._event_counts.clear()
            self._stock_counts.clear()
            self._index_counts.clear()
            return

        print(
            {
                "processor": "stats",
                "events": dict(self._event_counts),
                "top_stock_symbols": self._stock_counts.most_common(10),
                "index_codes": dict(self._index_counts),
                "log_level": PROCESSOR_LOG_LEVEL,
            },
            flush=True,
        )

        self._event_counts.clear()
        self._stock_counts.clear()
        self._index_counts.clear()

    async def process(self, message: dict[str, Any]) -> None:
        if not isinstance(message, dict):
            return

        event_type, payload = _extract_payload(message)

        self._record_event(event_type, payload)
        self._maybe_log_stats()

        if event_type in {"connection_status", ""}:
            return

        if event_type == "board":
            await self._process_board(payload)
            return

        if event_type == "soddlot":
            await self._process_oddlot(payload)
            return

        if event_type in {"stock", "trade", "match"}:
            await self._process_stock_like(payload, source_event_type=event_type)
            return

        if event_type == "index":
            await self._process_index(payload)
            return

        if event_type in {"stockps", "boardps", "aggregateps", "aggregatemarket"}:
            await self._process_derivative_audit(payload, event_type=event_type)
            return

        symbol = _normalize_symbol(payload.get("symbol"))
        if symbol and _should_log_processor("skip"):
            print(
                {
                    "processor": "skip",
                    "event_type": event_type,
                    "symbol": symbol,
                    "reason": "unsupported_event_type",
                },
                flush=True,
            )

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

                print({"processor": "db", "status": "error", "error": message}, flush=True)
                return False

        return False

    async def _process_board(self, payload: dict[str, Any]) -> None:
        symbol = _normalize_symbol(payload.get("symbol"))
        if not symbol:
            return

        patch = _build_orderbook_patch(payload)
        existing = _get_existing_quote(symbol)
        quote_payload = _merge_payload(existing, patch)
        quote_payload["symbol"] = symbol
        quote_payload = _force_recalculate_change_fields(quote_payload)

        def _write() -> None:
            _set_quote(symbol, quote_payload)

        ok = await self._execute_with_retry(_write)
        if not ok:
            return

        if _should_log_processor("board"):
            print(
                {
                    "processor": "board",
                    "symbol": symbol,
                    "side": payload.get("side"),
                    "bid_price_1": quote_payload.get("bid_price_1"),
                    "ask_price_1": quote_payload.get("ask_price_1"),
                    "price": quote_payload.get("price"),
                },
                flush=True,
            )

    async def _process_oddlot(self, payload: dict[str, Any]) -> None:
        symbol = _normalize_symbol(_pick(payload, "symbol", "sym", "code"))
        if not symbol:
            return

        patch = _build_oddlot_patch(payload)
        existing = _get_existing_quote(symbol)
        quote_payload = _merge_payload(existing, patch)
        quote_payload["symbol"] = symbol
        quote_payload = _force_recalculate_change_fields(quote_payload)

        def _write_oddlot() -> None:
            _set_quote(symbol, quote_payload)

        ok = await self._execute_with_retry(_write_oddlot)
        if not ok:
            return

        if _should_log_processor("oddlot"):
            print(
                {
                    "processor": "oddlot",
                    "symbol": symbol,
                    "oddlot_last_price": quote_payload.get("oddlot_last_price"),
                    "oddlot_last_volume": quote_payload.get("oddlot_last_volume"),
                    "price": quote_payload.get("price"),
                    "reference_price": quote_payload.get("reference_price"),
                },
                flush=True,
            )

    async def _process_stock_like(
        self,
        payload: dict[str, Any],
        *,
        source_event_type: str,
    ) -> None:
        symbol = _normalize_symbol(_pick(payload, "symbol", "sym", "code"))
        if not symbol:
            return

        patch = _build_trade_quote_patch(payload, source_event_type=source_event_type)

        existing = _get_existing_quote(symbol)
        quote_payload = _merge_payload(existing, patch)
        quote_payload["symbol"] = symbol
        quote_payload = _force_recalculate_change_fields(quote_payload)

        last_price = _safe_float(quote_payload.get("last_price") or quote_payload.get("price"))
        reference_price = _safe_float(quote_payload.get("reference_price"))
        change_value = _safe_float(quote_payload.get("change_value") or quote_payload.get("change"))
        change_pct = _safe_float(quote_payload.get("change_pct"))
        volume = _safe_int(quote_payload.get("volume"))
        snapshot_time = _parse_datetime(quote_payload.get("snapshot_time"))

        def _write() -> None:
            _set_quote(symbol, quote_payload)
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

        if _should_log_processor("stock"):
            print(
                {
                    "processor": "stock",
                    "event_type": source_event_type,
                    "symbol": symbol,
                    "last_price": last_price,
                    "reference_price": reference_price,
                    "change_value": change_value,
                    "change_pct": change_pct,
                    "change_flag": quote_payload.get("change_flag"),
                    "volume": volume,
                },
                flush=True,
            )

    async def _process_index(self, payload: dict[str, Any]) -> None:
        market_code, index_payload = _build_index_payload(payload)

        def _write() -> None:
            _set_index_stream(market_code, index_payload)

            if WRITE_STREAM_INDEX_TO_MAIN_KEYS:
                symbol = str(index_payload.get("symbol") or "").strip().upper()
                if symbol and not symbol.startswith("INDEX_"):
                    _set_index(symbol, index_payload)

        ok = await self._execute_with_retry(_write)
        if not ok:
            return

        if _should_log_processor("index", market_code=market_code):
            print(
                {
                    "processor": "index",
                    "market_code": market_code,
                    "symbol": index_payload.get("symbol"),
                    "last_price": index_payload.get("last_price"),
                    "change_pct": index_payload.get("change_pct"),
                    "main_write": WRITE_STREAM_INDEX_TO_MAIN_KEYS,
                },
                flush=True,
            )

    async def _process_derivative_audit(
        self,
        payload: dict[str, Any],
        *,
        event_type: str,
    ) -> None:
        """
        Giai đoạn audit phái sinh.

        Chưa map vào quote chính vì cần Vnstock xác nhận:
        - stockps / boardps / aggregateps ý nghĩa chính xác
        - mã thực 41I... tương ứng VN30F1M/VN30F2M thế nào
        - field nào là last_price, volume, OI, bid/ask chuẩn
        """
        normalized_payload = dict(payload)
        normalized_payload.setdefault("event_type", event_type)
        normalized_payload.setdefault("audit_snapshot_time", _iso(_now()))

        def _write() -> None:
            _set_audit_payload(event_type, normalized_payload)

        ok = await self._execute_with_retry(_write)
        if not ok:
            return

        if _should_log_processor("debug"):
            print(
                {
                    "processor": "derivative_audit",
                    "event_type": event_type,
                    "keys": list(normalized_payload.keys()),
                },
                flush=True,
            )