from __future__ import annotations

import json
import os
from typing import Any

import redis


SIGNAL_KEY_PREFIX = "dc:signal"


def _redis_client() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _normalize_symbol(symbol: Any) -> str:
    return str(symbol or "").strip().upper()


def _normalize_mode(mode: Any = None) -> str:
    value = str(mode or "mid").strip().lower()
    return "short" if value == "short" else "mid"


def _normalize_timeframe(timeframe: Any = None) -> str:
    value = str(timeframe or "D").strip().upper()
    return value if value in {"D", "W", "M"} else "D"


def _key(symbol: str, mode: str = "mid", timeframe: str = "D") -> str:
    return (
        f"{SIGNAL_KEY_PREFIX}:"
        f"{_normalize_symbol(symbol)}:"
        f"{_normalize_mode(mode)}:"
        f"{_normalize_timeframe(timeframe)}"
    )


def get_live_signal(
    symbol: str,
    *,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, Any] | None:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return None

    raw = _redis_client().get(_key(clean_symbol, mode, timeframe))
    if not raw:
        return None

    try:
        payload = json.loads(raw)
    except Exception:
        return None

    return payload if isinstance(payload, dict) else None


def get_many_live_signals(
    symbols: list[str],
    *,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, dict[str, Any]]:
    clean_symbols: list[str] = []
    seen: set[str] = set()

    for raw_symbol in symbols:
        symbol = _normalize_symbol(raw_symbol)
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        clean_symbols.append(symbol)

    if not clean_symbols:
        return {}

    client = _redis_client()
    keys = [_key(symbol, mode, timeframe) for symbol in clean_symbols]
    values = client.mget(keys)

    out: dict[str, dict[str, Any]] = {}

    for symbol, raw in zip(clean_symbols, values):
        if not raw:
            continue

        try:
            payload = json.loads(raw)
        except Exception:
            continue

        if isinstance(payload, dict):
            out[symbol] = payload

    return out


def set_live_signal(
    symbol: str,
    payload: dict[str, Any],
    *,
    mode: str = "mid",
    timeframe: str = "D",
    ttl_seconds: int = 300,
) -> None:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return

    clean_mode = _normalize_mode(mode)
    clean_timeframe = _normalize_timeframe(timeframe)

    next_payload = dict(payload)
    next_payload["symbol"] = clean_symbol
    next_payload["mode"] = clean_mode
    next_payload["timeframe"] = clean_timeframe

    _redis_client().set(
        _key(clean_symbol, clean_mode, clean_timeframe),
        json.dumps(next_payload, ensure_ascii=False, default=str),
        ex=ttl_seconds,
    )