from __future__ import annotations

from typing import Any

from app.db.repos.live_quote_repo import get_live_ranking
from app.services.dashboard_ranking_cache_service import get_top_movers_from_cache


def _normalize_index(index: str | None) -> str:
    if not index:
        return "VNINDEX"
    upper = str(index).upper().strip()
    if upper == "HNX":
        return "HNXINDEX"
    if upper == "UPCOM":
        return "UPCOMINDEX"
    return upper


def _trim_limit(payload: dict[str, Any], limit: int) -> dict[str, Any]:
    result = dict(payload)
    result["limit"] = limit

    for key in ["gainers", "losers", "top_value", "top_volume", "foreign_buy", "foreign_sell", "deals"]:
        value = result.get(key)
        if isinstance(value, list):
            result[key] = value[:limit]

    return result


def get_live_top_movers(index: str | None = None, limit: int = 8) -> dict:
    normalized_index = _normalize_index(index)

    # Nguon dung theo Vnstock docs: ranking cache da dong goi san vao Redis
    live_payload = get_live_ranking(normalized_index)
    if isinstance(live_payload, dict) and live_payload:
        result = _trim_limit(live_payload, limit)
        result["index"] = normalized_index
        result["source"] = "insights+redis"
        return result

    # Fallback cuoi cung ve DuckDB snapshot neu Redis chua co
    fallback = get_top_movers_from_cache(index=normalized_index, limit=limit)
    fallback["index"] = normalized_index
    fallback["source"] = "duckdb"
    return fallback