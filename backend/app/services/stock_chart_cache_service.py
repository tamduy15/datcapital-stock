from __future__ import annotations

from typing import Any

from app.core.redis_client import redis_get_json, redis_set_json


def chart_cache_key(symbol: str, mode: str, timeframe: str) -> str:
    return (
        f"dc:cache:stock_chart:"
        f"{symbol.upper().strip()}:"
        f"{mode.lower().strip()}:"
        f"{timeframe.upper().strip()}"
    )


def get_cached_stock_chart(
    symbol: str,
    mode: str,
    timeframe: str,
) -> dict[str, Any] | None:
    payload = redis_get_json(chart_cache_key(symbol, mode, timeframe))
    return payload if isinstance(payload, dict) and payload else None


def set_cached_stock_chart(
    symbol: str,
    mode: str,
    timeframe: str,
    payload: dict[str, Any],
    ttl_seconds: int = 60,
) -> None:
    redis_set_json(chart_cache_key(symbol, mode, timeframe), payload, ex=ttl_seconds)
