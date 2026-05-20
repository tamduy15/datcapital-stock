from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


try:
    from app.core.redis_client import redis_get_json
except Exception:  # pragma: no cover
    redis_get_json = None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    return number


def _first_float(payload: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = _safe_float(payload.get(key))
        if value is not None:
            return value
    return None


def _parse_date(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc).date().isoformat()
        except Exception:
            return None

    text = _safe_text(value)
    if not text:
        return None

    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except Exception:
        pass

    # Cho phép dạng YYYY-MM-DD
    if len(text) >= 10:
        candidate = text[:10]
        try:
            datetime.fromisoformat(candidate)
            return candidate
        except Exception:
            return None

    return None


def _get_json(key: str) -> dict[str, Any] | None:
    if redis_get_json is None:
        return None

    try:
        payload = redis_get_json(key)
    except Exception:
        return None

    return payload if isinstance(payload, dict) and payload else None


def _is_dnse_payload(payload: dict[str, Any]) -> bool:
    source = str(payload.get("source") or "").lower()
    source_orderbook = str(payload.get("source_orderbook") or "").lower()

    return (
        source.startswith("dnse")
        or source_orderbook.startswith("dnse")
        or bool(payload.get("quote_is_live"))
    )


def _normalize_quote_to_daily_candle(symbol: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """
    Ưu tiên dc:quote:{symbol} vì quote DNSE thường có open/high/low/price/volume của ngày.
    Không dùng OHLC phút để suy ra high/low ngày vì sẽ sai.
    """
    if not _is_dnse_payload(payload):
        return None

    close = _first_float(payload, "price", "last_price", "close")
    if close is None:
        return None

    open_price = _first_float(payload, "open", "open_price") or close
    high = _first_float(payload, "high", "high_price") or max(open_price, close)
    low = _first_float(payload, "low", "low_price") or min(open_price, close)

    volume = _first_float(
        payload,
        "volume",
        "total_volume",
        "matched_volume",
        "accumulated_volume",
    )

    time_value = (
        payload.get("trading_date")
        or payload.get("snapshot_time")
        or payload.get("updated_at")
        or payload.get("time")
    )

    candle_date = _parse_date(time_value)
    if not candle_date:
        return None

    return {
        "symbol": str(symbol or "").strip().upper(),
        "time": candle_date,
        "open": open_price,
        "high": max(high, open_price, close),
        "low": min(low, open_price, close),
        "close": close,
        "volume": volume,
        "source": payload.get("source") or "dnse_quote",
        "snapshot_time": payload.get("snapshot_time") or payload.get("updated_at"),
    }


def _normalize_ohlc_to_daily_candle(symbol: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """
    Fallback cho trường hợp DNSE có key OHLC ngày trong Redis.
    """
    open_price = _first_float(payload, "open", "open_price")
    high = _first_float(payload, "high", "high_price")
    low = _first_float(payload, "low", "low_price")
    close = _first_float(payload, "close", "last_price", "price")

    if open_price is None or high is None or low is None or close is None:
        return None

    time_value = (
        payload.get("trading_date")
        or payload.get("time")
        or payload.get("snapshot_time")
        or payload.get("updated_at")
        or payload.get("last_updated")
    )

    candle_date = _parse_date(time_value)
    if not candle_date:
        return None

    return {
        "symbol": str(symbol or "").strip().upper(),
        "time": candle_date,
        "open": open_price,
        "high": max(high, open_price, close),
        "low": min(low, open_price, close),
        "close": close,
        "volume": _first_float(payload, "volume", "total_volume"),
        "source": payload.get("source") or "dnse_ohlc",
        "snapshot_time": payload.get("snapshot_time") or payload.get("updated_at"),
    }


def get_dnse_current_daily_candle(symbol: str) -> dict[str, Any] | None:
    """
    Trả về cây nến ngày hiện tại từ DNSE hot layer.

    Thứ tự:
    1. dc:quote:{symbol} vì thường có daily open/high/low/last/volume.
    2. dc:ohlc_live:{symbol}:1D hoặc :D nếu worker đã lưu OHLC ngày.
    3. Không dùng OHLC phút để dựng high/low ngày, tránh sai chart.
    """
    clean_symbol = str(symbol or "").strip().upper()
    if not clean_symbol:
        return None

    quote_payload = _get_json(f"dc:quote:{clean_symbol}")
    if quote_payload:
        candle = _normalize_quote_to_daily_candle(clean_symbol, quote_payload)
        if candle:
            return candle

    for key in [
        f"dc:ohlc_live:{clean_symbol}:1D",
        f"dc:ohlc_live:{clean_symbol}:D",
    ]:
        payload = _get_json(key)
        if not payload:
            continue

        candle = _normalize_ohlc_to_daily_candle(clean_symbol, payload)
        if candle:
            return candle

    return None
