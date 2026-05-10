from __future__ import annotations

from typing import Any

from app.core.redis_client import redis_get_json, redis_set_json


SIGNAL_KEY_PREFIX = "dc:signal:"


def _signal_key(symbol: str, mode: str = "mid", timeframe: str = "D") -> str:
    clean_symbol = str(symbol).upper().strip()
    clean_mode = str(mode).lower().strip()
    clean_timeframe = str(timeframe).upper().strip()

    return f"{SIGNAL_KEY_PREFIX}{clean_symbol}:{clean_mode}:{clean_timeframe}"


def get_live_signal(
    symbol: str,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, Any] | None:
    return redis_get_json(_signal_key(symbol, mode=mode, timeframe=timeframe))


def get_many_live_signals(
    symbols: list[str],
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    for symbol in symbols:
        clean_symbol = str(symbol).upper().strip()
        if not clean_symbol:
            continue

        payload = get_live_signal(clean_symbol, mode=mode, timeframe=timeframe)
        if payload:
            out[clean_symbol] = payload

    return out


def set_live_signal(
    symbol: str,
    payload: dict[str, Any],
    mode: str = "mid",
    timeframe: str = "D",
    ttl_seconds: int = 300,
) -> None:
    clean_symbol = str(symbol).upper().strip()
    if not clean_symbol:
        return

    redis_set_json(
        _signal_key(clean_symbol, mode=mode, timeframe=timeframe),
        payload,
        ex=ttl_seconds,
    )
