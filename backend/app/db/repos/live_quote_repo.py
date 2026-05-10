from __future__ import annotations

from typing import Any

from app.core.redis_client import redis_get_json, redis_set_json


QUOTE_KEY_PREFIX = "dc:quote:"
INDEX_KEY_PREFIX = "dc:index:"
RANKING_KEY_PREFIX = "dc:rank:top_movers:"


def _quote_key(symbol: str) -> str:
    return f"{QUOTE_KEY_PREFIX}{str(symbol).upper().strip()}"


def _index_key(symbol: str) -> str:
    return f"{INDEX_KEY_PREFIX}{str(symbol).upper().strip()}"


def _ranking_key(index: str) -> str:
    return f"{RANKING_KEY_PREFIX}{str(index).upper().strip()}"


def get_live_quote(symbol: str) -> dict[str, Any] | None:
    return redis_get_json(_quote_key(symbol))


def get_many_live_quotes(symbols: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for symbol in symbols:
        payload = get_live_quote(symbol)
        if payload:
            out[str(symbol).upper().strip()] = payload
    return out


def set_live_quote(symbol: str, payload: dict[str, Any], ttl_seconds: int = 300) -> None:
    redis_set_json(_quote_key(symbol), payload, ex=ttl_seconds)


def get_live_index(symbol: str) -> dict[str, Any] | None:
    return redis_get_json(_index_key(symbol))


def set_live_index(symbol: str, payload: dict[str, Any], ttl_seconds: int = 300) -> None:
    redis_set_json(_index_key(symbol), payload, ex=ttl_seconds)


def get_live_ranking(index: str) -> dict[str, Any] | None:
    return redis_get_json(_ranking_key(index))


def set_live_ranking(index: str, payload: dict[str, Any], ttl_seconds: int = 120) -> None:
    redis_set_json(_ranking_key(index), payload, ex=ttl_seconds)