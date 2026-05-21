from __future__ import annotations

from typing import Any

from app.core.redis_client import redis_get_json, redis_set_json


def stock_detail_cache_key(symbol: str) -> str:
    return f"dc:cache:stock_detail:{symbol.upper().strip()}"


def get_cached_stock_detail(symbol: str) -> dict[str, Any] | None:
    payload = redis_get_json(stock_detail_cache_key(symbol))
    return payload if isinstance(payload, dict) and payload else None


def set_cached_stock_detail(
    symbol: str,
    payload: dict[str, Any],
    ttl_seconds: int = 60,
) -> None:
    redis_set_json(stock_detail_cache_key(symbol), payload, ex=ttl_seconds)
