from fastapi import APIRouter, Header, HTTPException, Query

from app.db.repos.live_quote_repo import get_live_index, get_live_ranking
from app.services.auth_guard import get_user_id_from_authorization
from app.services.dashboard_watchlist_service import get_dashboard_watchlist
from app.db.repos.article_cache_repo import get_recent_articles
from app.services.live_market_insight_service import get_live_market_insight_payload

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


def _normalize_index_payload(symbol: str, payload: dict | None) -> dict | None:
    if not isinstance(payload, dict) or not payload:
        return None

    return {
        "symbol": payload.get("symbol") or symbol,
        "name": payload.get("name"),
        "last_price": payload.get("last_price") or payload.get("price"),
        "change": payload.get("change") or payload.get("change_value"),
        "change_pct": payload.get("change_pct"),
        "open": payload.get("open"),
        "high": payload.get("high"),
        "low": payload.get("low"),
        "reference_price": payload.get("reference_price"),
        "volume": payload.get("volume"),
        "snapshot_time": payload.get("snapshot_time")
        or payload.get("updated_at")
        or "",
    }


@router.get("/overview")
def dashboard_overview():
    # Không đọc DuckDB trong request.
    # Nguồn chuẩn sau này: Redis dc:index:* do collector ghi.
    indices = []

    for symbol in ["VNINDEX", "VN30", "HNX", "UPCOM"]:
        item = _normalize_index_payload(symbol, get_live_index(symbol))
        if item:
            indices.append(item)

    result = _empty_overview()
    result["indices"] = indices
    return result


@router.get("/market-insight")
async def dashboard_market_insight():
    return await get_live_market_insight_payload()


@router.get("/top-movers")
def dashboard_top_movers(
    index: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
):
    normalized_index = (index or "VNINDEX").upper().strip()

    payload = get_live_ranking(normalized_index)

    if isinstance(payload, dict) and payload:
        result = dict(payload)
        result["index"] = normalized_index
        result["limit"] = limit

        for key in ["gainers", "losers", "top_value", "top_volume"]:
            value = result.get(key)
            if isinstance(value, list):
                result[key] = value[:limit]
            else:
                result[key] = []

        return result

    return {
        "index": normalized_index,
        "limit": limit,
        "gainers": [],
        "losers": [],
        "top_value": [],
        "top_volume": [],
    }


@router.get("/top-movers/live")
def dashboard_top_movers_live(
    index: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
):
    return dashboard_top_movers(index=index, limit=limit)


@router.get("/news-events")
def dashboard_news_events(
    limit: int = Query(default=6, ge=1, le=20),
):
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
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_dashboard_watchlist(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))