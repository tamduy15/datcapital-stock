from __future__ import annotations

import json
import os
from typing import Any

import redis

from app.services.realtime_signal_view_service import build_realtime_signal_view


def _redis_client() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _load_json(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None

    try:
        data = json.loads(raw)
    except Exception:
        return None

    return data if isinstance(data, dict) else None


def get_dashboard_realtime_signals(limit: int = 20) -> dict[str, Any]:
    r = _redis_client()
    items: list[dict[str, Any]] = []

    for key in r.scan_iter("dc:signal:*:mid:D", count=500):
        payload = _load_json(r.get(key))
        if not payload:
            continue

        symbol = str(payload.get("symbol") or "").strip().upper()
        if not symbol:
            continue

        view = build_realtime_signal_view(symbol, payload)
        if view:
            items.append(view)

    items.sort(
        key=lambda item: str(
            item.get("updated_at")
            or item.get("signal_snapshot_time")
            or item.get("signal_date")
            or ""
        ),
        reverse=True,
    )

    today_items = [item for item in items if item.get("is_today")]
    buy_items = [item for item in today_items if item.get("side") == "BUY"]
    sell_items = [item for item in today_items if item.get("side") == "SELL"]
    holding_items = [item for item in today_items if item.get("holding")]

    return {
        "source": "redis_realtime_signal_view",
        "mode": "mid",
        "timeframe": "D",
        "summary": {
            "total": len(today_items),
            "buy": len(buy_items),
            "sell": len(sell_items),
            "holding": len(holding_items),
        },
        "items": today_items[:limit],
        "buy": buy_items[:limit],
        "sell": sell_items[:limit],
        "holding": holding_items[:limit],
    }