from fastapi import APIRouter, Header, HTTPException, Query
import traceback

from app.core.security import decode_access_token
from app.services.dashboard_market_cache_service import get_dashboard_indices_from_cache
from app.services.dashboard_ranking_cache_service import get_top_movers_from_cache
from app.services.vnstock.news_service import get_market_news_events
from app.services.dashboard_news_cache_service import get_recent_articles_from_cache
from app.services.dashboard_watchlist_service import get_dashboard_watchlist
from app.services.market_insight_service import get_market_insight_payload
from app.services.auth_guard import get_user_id_from_authorization
from app.services.live_dashboard_service import get_live_top_movers

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _extract_user_id(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Invalid Authorization header")

    token = parts[1].strip()
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return str(payload["sub"])


@router.get("/overview")
def dashboard_overview():
    try:
        indices = get_dashboard_indices_from_cache()
        return {
            "indices": indices,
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
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/market-insight")
def dashboard_market_insight():
    try:
        return get_market_insight_payload()
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/top-movers")
def dashboard_top_movers(
    index: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
):
    try:
        return get_top_movers_from_cache(index=index, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/top-movers/live")
def dashboard_top_movers_live(
    index: str | None = Query(default=None),
    limit: int = Query(default=8, ge=1, le=20),
):
    try:
        return get_live_top_movers(index=index, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/news-events")
def dashboard_news_events(
    limit: int = Query(default=6, ge=1, le=20),
):
    try:
        return get_market_news_events(limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/recent-articles")
def dashboard_recent_articles(
    limit: int = Query(default=6, ge=1, le=100),
):
    try:
        return get_recent_articles_from_cache(limit=limit)
    except Exception as exc:
        return {
            "articles": [],
            "error": str(exc),
        }


@router.get("/watchlist")
def dashboard_watchlist(
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return get_dashboard_watchlist(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc))