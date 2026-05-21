from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.services.market_insight_service import (
    get_market_breadth_payload,
    get_market_industries_payload,
)

router = APIRouter(prefix="/market", tags=["market-insight"])


@router.get("/breadth")
def market_breadth():
    try:
        return get_market_breadth_payload()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/industries")
def market_industries(
    min_symbols: int = Query(default=3, ge=1, le=50),
    limit: int = Query(default=30, ge=5, le=100),
):
    try:
        return get_market_industries_payload(
            min_symbols=min_symbols,
            limit=limit,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
