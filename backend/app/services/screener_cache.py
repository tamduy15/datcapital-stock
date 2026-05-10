from __future__ import annotations

import time
from typing import Any

_CACHE: dict[str, tuple[float, Any]] = {}
TTL_SECONDS = 180


def _make_key(*parts: str) -> str:
    return "|".join(parts)


def get_cache(*parts: str):
    key = _make_key(*parts)
    item = _CACHE.get(key)
    if not item:
        return None

    created_at, value = item
    if time.time() - created_at > TTL_SECONDS:
        _CACHE.pop(key, None)
        return None

    return value


def set_cache(value, *parts: str):
    key = _make_key(*parts)
    _CACHE[key] = (time.time(), value)
    return value