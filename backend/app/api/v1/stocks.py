from __future__ import annotations

from typing import Any
from fastapi import APIRouter, HTTPException, Query

from app.services.stock_analysis_service import build_signal_narrative
from app.services.stock_chart_cache_service import (
    get_cached_stock_chart,
    set_cached_stock_chart,
)
from app.services.stock_chart_runtime_service import get_stock_chart_payload_runtime
from app.services.stock_chart_service import get_stock_chart_payload
from app.services.stock_detail_cache_service import (
    get_cached_stock_detail,
    set_cached_stock_detail,
)
from app.services.stock_detail_service import get_stock_detail_payload
from app.services.stock_search_service import search_stocks
from app.services.stock_chart_db_service import get_stock_chart_payload_from_db

try:
    from app.core.redis_client import redis_get_json, redis_set_json
except Exception:  # pragma: no cover
    redis_get_json = None
    redis_set_json = None


router = APIRouter(prefix="/stocks", tags=["stocks"])


def _normalize_symbol(symbol: str) -> str:
    return str(symbol or "").strip().upper()


def _normalize_mode(mode: str) -> str:
    value = str(mode or "mid").strip().lower()
    return "short" if value == "short" else "mid"


def _normalize_timeframe(timeframe: str) -> str:
    value = str(timeframe or "D").strip().upper()
    return value if value in {"D", "W", "M"} else "D"

def _apply_bars_limit(payload: dict[str, Any], bars_limit: int) -> dict[str, Any]:
    """
    Chỉ cắt response trả về frontend, không cắt dữ liệu tính toán trong engine.

    bars_limit = 0 nghĩa là trả full lịch sử.
    """
    if bars_limit <= 0:
        return payload

    bars = payload.get("bars")

    if not isinstance(bars, list) or len(bars) <= bars_limit:
        return payload

    next_payload = dict(payload)
    next_payload["bars"] = bars[-bars_limit:]
    next_payload["bars_total"] = len(bars)
    next_payload["bars_returned"] = len(next_payload["bars"])
    next_payload["bars_limit"] = bars_limit

    return next_payload


def _chart_ttl_seconds(timeframe: str) -> int:
    """
    Chart là payload lớn nhất.

    Trong phiên:
    - D: cache ngắn để còn cập nhật live/patched data.
    - W/M: cache dài hơn vì ít thay đổi.

    Sau này có thể tách theo market session.
    """
    tf = _normalize_timeframe(timeframe)

    if tf == "D":
        return 60

    if tf == "W":
        return 300

    return 600


def _stock_detail_ttl_seconds() -> int:
    """
    Detail có company/profile/signal/header.
    Header price vẫn có thể overlay realtime ở frontend/backend WSS.
    Cache 60s giúp mở trang nhanh hơn mà không làm stale quá lâu.
    """
    return 60


def _analysis_cache_key(symbol: str, mode: str, timeframe: str) -> str:
    return (
        f"dc:cache:stock_analysis:"
        f"{_normalize_symbol(symbol)}:"
        f"{_normalize_mode(mode)}:"
        f"{_normalize_timeframe(timeframe)}"
    )


def _get_cached_analysis(symbol: str, mode: str, timeframe: str) -> dict[str, Any] | None:
    if redis_get_json is None:
        return None

    payload = redis_get_json(_analysis_cache_key(symbol, mode, timeframe))
    return payload if isinstance(payload, dict) and payload else None


def _set_cached_analysis(
    symbol: str,
    mode: str,
    timeframe: str,
    payload: dict[str, Any],
    ttl_seconds: int = 300,
) -> None:
    if redis_set_json is None:
        return

    redis_set_json(
        _analysis_cache_key(symbol, mode, timeframe),
        payload,
        ex=ttl_seconds,
    )


@router.get("/search")
async def stock_search(
    q: str = Query(default=""),
    limit: int = Query(default=8, ge=1, le=20),
):
    try:
        return await search_stocks(q, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@router.get("/{symbol}/chart-db")
def stock_chart_db(
    symbol: str,
    mode: str = Query(default="mid"),
    timeframe: str = Query(default="D"),
    limit: int = Query(default=500, ge=1, le=5000),
    include_current_overlay: bool = Query(default=False),
):
    try:
        return get_stock_chart_payload_from_db(
            symbol=symbol,
            mode=mode,
            timeframe=timeframe,
            limit=limit,
            include_current_overlay=include_current_overlay,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
        
@router.get("/{symbol}")
def stock_detail(symbol: str):
    clean_symbol = _normalize_symbol(symbol)

    if not clean_symbol:
        raise HTTPException(status_code=400, detail="Missing stock symbol")

    try:
        cached = get_cached_stock_detail(clean_symbol)
        if cached:
            return cached

        payload = get_stock_detail_payload(clean_symbol)

        if isinstance(payload, dict) and payload:
            set_cached_stock_detail(
                clean_symbol,
                payload,
                ttl_seconds=_stock_detail_ttl_seconds(),
            )

        return payload

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{symbol}/chart")
def stock_chart(
    symbol: str,
    mode: str = Query(default="mid"),
    timeframe: str = Query(default="D"),
    bars_limit: int = Query(default=700, ge=0, le=5000),
    include_current_overlay: bool = Query(default=True),
):
    clean_symbol = _normalize_symbol(symbol)
    clean_mode = _normalize_mode(mode)
    clean_timeframe = _normalize_timeframe(timeframe)

    if not clean_symbol:
        raise HTTPException(status_code=400, detail="Missing stock symbol")

    try:
        cached = None
        if not include_current_overlay:
            cached = get_cached_stock_chart(
                clean_symbol,
                clean_mode,
                clean_timeframe,
            )

        if cached:
            return _apply_bars_limit(cached, bars_limit)

        payload = get_stock_chart_payload_runtime(
            symbol=clean_symbol,
            mode=clean_mode,
            timeframe=clean_timeframe,
            limit=None,
            include_current_overlay=include_current_overlay,
            allow_legacy_fallback=True,
        )

        if isinstance(payload, dict) and payload:
            if not include_current_overlay:
                set_cached_stock_chart(
                    clean_symbol,
                    clean_mode,
                    clean_timeframe,
                    payload,
                    ttl_seconds=_chart_ttl_seconds(clean_timeframe),
                )

            return _apply_bars_limit(payload, bars_limit)

        return payload

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{symbol}/analysis")
def stock_analysis(
    symbol: str,
    mode: str = Query(default="mid"),
    timeframe: str = Query(default="D"),
):
    clean_symbol = _normalize_symbol(symbol)
    clean_mode = _normalize_mode(mode)
    clean_timeframe = _normalize_timeframe(timeframe)

    if not clean_symbol:
        raise HTTPException(status_code=400, detail="Missing stock symbol")

    try:
        cached = _get_cached_analysis(
            clean_symbol,
            clean_mode,
            clean_timeframe,
        )
        if cached:
            return cached

        payload = build_signal_narrative(
            symbol=clean_symbol,
            mode=clean_mode,
            timeframe=clean_timeframe,
        )

        if isinstance(payload, dict) and payload:
            _set_cached_analysis(
                clean_symbol,
                clean_mode,
                clean_timeframe,
                payload,
                ttl_seconds=300,
            )

        return payload

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
