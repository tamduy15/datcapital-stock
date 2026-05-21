from __future__ import annotations

import json
import os
from typing import Any

import redis
from fastapi import APIRouter, HTTPException, Query
from app.db.repos.live_quote_repo import get_live_quote

router = APIRouter(prefix="/live-ohlc", tags=["live-ohlc"])


def _redis_client() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _normalize_symbol(symbol: str) -> str:
    return str(symbol or "").strip().upper()


def _normalize_resolution(resolution: str) -> str:
    return str(resolution or "1").strip()


def _key(symbol: str, resolution: str) -> str:
    return f"dc:ohlc_live:{symbol}:{resolution}"


@router.get("/{symbol}")
def get_live_ohlc(
    symbol: str,
    resolution: str = Query(default="1"),
) -> dict[str, Any]:
    clean_symbol = _normalize_symbol(symbol)
    clean_resolution = _normalize_resolution(resolution)

    if not clean_symbol:
        raise HTTPException(status_code=400, detail="Missing symbol")

    redis_key = _key(clean_symbol, clean_resolution)

    try:
        raw = _redis_client().get(redis_key)
        quote = get_live_quote(clean_symbol)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Redis error: {exc}") from exc

    item = None

    if raw:
        try:
            item = json.loads(raw)
        except Exception as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Invalid OHLC payload: {exc}",
            ) from exc

    return {
        "symbol": clean_symbol,
        "resolution": clean_resolution,
        "found": bool(item),
        "item": item,
        "quote": quote,
    }