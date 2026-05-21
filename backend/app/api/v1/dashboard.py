from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query

from app.db.repos.article_cache_repo import get_recent_articles
from app.db.repos.live_quote_repo import get_live_index
from app.services.auth_guard import get_user_id_from_authorization
from app.services.dashboard_ranking_cache_service import get_top_movers_from_cache
from app.services.dashboard_watchlist_service import get_dashboard_watchlist
from app.services.market_insight_service import get_market_insight_payload
from app.services.dashboard_realtime_signal_service import get_dashboard_realtime_signals

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _empty_overview() -> dict:
    return {
        "indices": [],
        "top_gainers": [],
        "top_losers": [],
        "top_value": [],
        "top_volume": [],
        "foreign_buy": [],
        "foreign_sell": [],
        "block_trades": [],
        "market_news": [],
        "events": [],
    }


def _pick_number(payload: dict, *keys: str):
    for key in keys:
        value = payload.get(key)
        if value is not None:
            return value
    return None


def _normalize_index_payload(symbol: str, payload: dict | None) -> dict | None:
    if not isinstance(payload, dict) or not payload:
        return None

    last_price = _pick_number(payload, "last_price", "price", "close_price")
    change = _pick_number(payload, "change", "change_value")

    return {
        "symbol": payload.get("symbol") or symbol,
        "name": payload.get("name") or payload.get("symbol") or symbol,
        "last_price": last_price,
        "price": last_price,
        "change": change,
        "change_value": change,
        "change_pct": payload.get("change_pct"),
        "open": payload.get("open"),
        "high": payload.get("high"),
        "low": payload.get("low"),
        "reference_price": payload.get("reference_price"),
        "volume": payload.get("volume"),
        "value": payload.get("value"),
        "snapshot_time": payload.get("snapshot_time") or payload.get("updated_at") or "",
        "source": payload.get("source"),
        "source_open": payload.get("source_open"),
        "quote_is_live": payload.get("quote_is_live"),
    }


@router.get("/overview")
def dashboard_overview():
    """
    Dashboard overview chỉ đọc dữ liệu index đã được chuẩn hoá ở repo.

    Nguồn đúng:
    - Trong phiên: dc:index:* do DNSE realtime cập nhật.
    - Ngoài phiên: dc:snapshot:index:* / Vnstock snapshot fallback trong live_quote_repo.
    """
    indices = []

    for symbol in ["VNINDEX", "VN30", "HNX", "UPCOM"]:
        item = _normalize_index_payload(symbol, get_live_index(symbol))
        if item:
            indices.append(item)

    result = _empty_overview()
    result["indices"] = indices
    return result


def _index_tone(change_pct) -> tuple[str, str]:
    try:
        pct = float(change_pct)
    except Exception:
        pct = 0.0

    if pct > 0:
        return "Tích cực", "Chỉ số đang tăng so với tham chiếu."
    if pct < 0:
        return "Thận trọng", "Chỉ số đang giảm so với tham chiếu."

    return "Trung tính", "Chỉ số gần như đi ngang so với tham chiếu."


def _build_market_insight_indices() -> list[dict]:
    indices: list[dict] = []

    for symbol in ["VNINDEX", "VN30", "HNX", "UPCOM"]:
        item = _normalize_index_payload(symbol, get_live_index(symbol))
        if not item:
            continue

        label, summary = _index_tone(item.get("change_pct"))

        indices.append(
            {
                "symbol": item.get("symbol") or symbol,
                "name": item.get("name") or item.get("symbol") or symbol,
                "last_price": item.get("last_price"),
                "change": item.get("change"),
                "change_pct": item.get("change_pct"),
                "label": label,
                "summary": summary,
            }
        )

    return indices

@router.get("/realtime-signals")
def dashboard_realtime_signals(
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        return get_dashboard_realtime_signals(limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
        
@router.get("/market-insight")
def dashboard_market_insight():
    """
    CHUẨN HOÁ:
    - Ngành / độ rộng thị trường: lấy từ market_insight_service, tức dữ liệu nền DB/Vnstock.
    - Chỉ số: bổ sung từ get_live_index(), đã có fallback dc:index:* -> dc:snapshot:index:*.
    - Không scan Redis quote để tự group ngành.
    """
    try:
        payload = get_market_insight_payload()

        if not isinstance(payload, dict):
            return payload

        result = dict(payload)

        # Nếu market_insight_service chưa có indices, bổ sung từ index overlay/snapshot.
        if not result.get("indices"):
            result["indices"] = _build_market_insight_indices()

        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/top-movers")
def dashboard_top_movers(
    index: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
):
    normalized_index = (index or "VNINDEX").upper().strip()

    # Top Movers chuẩn lấy từ vnstock_data.Insights().ranking().
    # DNSE không dùng để tự tính ranking toàn thị trường.
    return get_top_movers_from_cache(index=normalized_index, limit=limit)


@router.get("/top-movers/live")
def dashboard_top_movers_live(
    index: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
):
    # Giữ endpoint live cho frontend cũ, nhưng vẫn dùng Vnstock Insights ranking.
    normalized_index = (index or "VNINDEX").upper().strip()
    return get_top_movers_from_cache(index=normalized_index, limit=limit)


@router.get("/news-events")
def dashboard_news_events(
    limit: int = Query(default=6, ge=1, le=20),
):
    # Giữ endpoint tương thích. Tin tức chính đang dùng /recent-articles.
    return {
        "news": [],
        "events": [],
    }


@router.get("/recent-articles")
async def dashboard_recent_articles(
    limit: int = Query(default=6, ge=1, le=100),
):
    return await get_recent_articles(limit=limit)


@router.get("/watchlist")
async def dashboard_watchlist(
    authorization: str | None = Header(default=None),
    list_id: str | None = Query(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_dashboard_watchlist(user_id=user_id, list_id=list_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))