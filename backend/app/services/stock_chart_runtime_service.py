from __future__ import annotations

from typing import Any

from app.services.market_data.dnse_current_candle_service import (
    get_dnse_current_daily_candle,
)
from app.services.stock_chart_db_service import get_stock_chart_payload_from_db
from app.services.stock_chart_service import (
    get_stock_chart_payload as get_vnstock_stock_chart_payload,
)


def get_stock_chart_payload_runtime(
    *,
    symbol: str,
    mode: str = "mid",
    timeframe: str = "D",
    limit: int | None = None,
    include_current_overlay: bool = True,
    allow_legacy_fallback: bool = True,
) -> dict[str, Any]:
    """
    Production chart runtime.

    Ưu tiên:
    1. Vnstock historical OHLC, vì đã xử lý dữ liệu lịch sử/điều chỉnh tốt hơn DB cache.
    2. DNSE current daily candle overlay để D/W/M realtime.
    3. DB chart fallback nếu Vnstock lỗi.
    """
    clean_symbol = str(symbol or "").strip().upper()
    clean_mode = str(mode or "mid").strip().lower()
    clean_timeframe = str(timeframe or "D").strip().upper()

    current_overlay = None
    if include_current_overlay and clean_timeframe in {"D", "W", "M"}:
        current_overlay = get_dnse_current_daily_candle(clean_symbol)

    vnstock_error = None

    try:
        payload = get_vnstock_stock_chart_payload(
            symbol=clean_symbol,
            mode=clean_mode,
            timeframe=clean_timeframe,
            current_overlay=current_overlay,
        )

        if isinstance(payload, dict) and payload.get("bars"):
            payload["runtime_source"] = (
                "vnstock_first_dnse_overlay"
                if current_overlay
                else "vnstock_first"
            )
            payload["source"] = "vnstock_data_market"
            payload["fallback_used"] = False
            payload["current_overlay"] = {
                "enabled": bool(current_overlay),
                "source": current_overlay.get("source") if current_overlay else None,
                "time": current_overlay.get("time") if current_overlay else None,
            }
            return payload

    except Exception as exc:
        vnstock_error = repr(exc)

        if not allow_legacy_fallback:
            raise

    db_payload = get_stock_chart_payload_from_db(
        symbol=clean_symbol,
        mode=clean_mode,
        timeframe=clean_timeframe,
        limit=limit,
        include_current_overlay=False,
    )

    if isinstance(db_payload, dict):
        db_payload["runtime_source"] = "db_fallback_after_vnstock_failed"
        db_payload["fallback_used"] = True
        db_payload["vnstock_error"] = vnstock_error
        db_payload["current_overlay"] = {
            "enabled": False,
            "source": None,
            "time": None,
        }

    return db_payload
