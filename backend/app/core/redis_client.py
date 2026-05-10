from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from redis import Redis

from app.core.config import get_settings


@lru_cache
def get_redis_client() -> Redis:
    settings = get_settings()
    return Redis.from_url(settings.redis_url, decode_responses=True)


def redis_set_json(key: str, payload: Any, ex: int | None = None) -> None:
    try:
        client = get_redis_client()
        client.set(key, json.dumps(payload, ensure_ascii=False), ex=ex)
    except Exception:
        return


def redis_get_json(key: str) -> Any | None:
    try:
        client = get_redis_client()
        raw = client.get(key)
        if not raw:
            return None
        return json.loads(raw)
    except Exception:
        return None