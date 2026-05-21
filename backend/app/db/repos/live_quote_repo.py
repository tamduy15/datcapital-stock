from __future__ import annotations

from typing import Any

from app.core.redis_client import redis_get_json, redis_set_json


QUOTE_KEY_PREFIX = "dc:quote:"
QUOTE_SNAPSHOT_KEY_PREFIX = "dc:snapshot:quote:"

INDEX_KEY_PREFIX = "dc:index:"
INDEX_SNAPSHOT_KEY_PREFIX = "dc:snapshot:index:"

RANKING_KEY_PREFIX = "dc:rank:top_movers:"


def _clean_symbol(symbol: str) -> str:
    return str(symbol or "").upper().strip()


def _quote_key(symbol: str) -> str:
    return f"{QUOTE_KEY_PREFIX}{_clean_symbol(symbol)}"


def _quote_snapshot_key(symbol: str) -> str:
    return f"{QUOTE_SNAPSHOT_KEY_PREFIX}{_clean_symbol(symbol)}"


def _index_key(symbol: str) -> str:
    return f"{INDEX_KEY_PREFIX}{_clean_symbol(symbol)}"


def _index_snapshot_key(symbol: str) -> str:
    return f"{INDEX_SNAPSHOT_KEY_PREFIX}{_clean_symbol(symbol)}"


def _ranking_key(index: str) -> str:
    return f"{RANKING_KEY_PREFIX}{_clean_symbol(index)}"


def _mark_quote_source(payload: dict[str, Any], *, is_live: bool) -> dict[str, Any]:
    output = dict(payload)
    output["quote_is_live"] = is_live

    if not is_live and not output.get("realtime_source"):
        output["realtime_source"] = None

    return output


def get_live_quote(symbol: str) -> dict[str, Any] | None:
    """
    Nguồn ưu tiên:
    1. dc:quote:{symbol}             realtime DNSE hoặc seed gần nhất
    2. dc:snapshot:quote:{symbol}    snapshot nền ngoài phiên

    Nhờ fallback này, watchlist/screener/stock detail không bị trắng giá ngoài phiên.
    """
    live = redis_get_json(_quote_key(symbol))
    if isinstance(live, dict) and live:
        # Nếu key này đến từ DNSE thì quote_is_live thường là True hoặc source là dnse_*.
        source = str(live.get("source") or live.get("source_orderbook") or "")
        is_live = bool(live.get("quote_is_live")) or source.startswith("dnse_")
        return _mark_quote_source(live, is_live=is_live)

    snapshot = redis_get_json(_quote_snapshot_key(symbol))
    if isinstance(snapshot, dict) and snapshot:
        return _mark_quote_source(snapshot, is_live=False)

    return None


def get_quote_snapshot(symbol: str) -> dict[str, Any] | None:
    snapshot = redis_get_json(_quote_snapshot_key(symbol))
    return snapshot if isinstance(snapshot, dict) and snapshot else None


def get_many_live_quotes(symbols: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    for symbol in symbols:
        clean = _clean_symbol(symbol)
        payload = get_live_quote(clean)

        if payload:
            out[clean] = payload

    return out


def set_live_quote(symbol: str, payload: dict[str, Any], ttl_seconds: int = 300) -> None:
    redis_set_json(_quote_key(symbol), payload, ex=ttl_seconds)


def get_live_index(symbol: str) -> dict[str, Any] | None:
    """
    Nguồn ưu tiên:
    1. dc:index:{symbol}             realtime DNSE + open seed
    2. dc:snapshot:index:{symbol}    snapshot nền ngoài phiên
    """
    live = redis_get_json(_index_key(symbol))
    if isinstance(live, dict) and live:
        return live

    snapshot = redis_get_json(_index_snapshot_key(symbol))
    if isinstance(snapshot, dict) and snapshot:
        return snapshot

    return None


def get_index_snapshot(symbol: str) -> dict[str, Any] | None:
    snapshot = redis_get_json(_index_snapshot_key(symbol))
    return snapshot if isinstance(snapshot, dict) and snapshot else None


def set_live_index(symbol: str, payload: dict[str, Any], ttl_seconds: int = 300) -> None:
    redis_set_json(_index_key(symbol), payload, ex=ttl_seconds)


def get_live_ranking(index: str) -> dict[str, Any] | None:
    return redis_get_json(_ranking_key(index))


def set_live_ranking(index: str, payload: dict[str, Any], ttl_seconds: int = 120) -> None:
    redis_set_json(_ranking_key(index), payload, ex=ttl_seconds)