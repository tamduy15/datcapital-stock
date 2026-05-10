from fastapi import APIRouter, HTTPException, Query

from app.services.stock_analysis_service import build_signal_narrative
from app.services.stock_chart_service import get_stock_chart_payload
from app.services.stock_detail_service import get_stock_detail_payload
from app.services.stock_search_service import search_stocks

router = APIRouter(prefix="/stocks", tags=["stocks"])


@router.get("/search")
async def stock_search(
    q: str = Query(default=""),
    limit: int = Query(default=8, ge=1, le=20),
):
    try:
        return await search_stocks(q, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{symbol}")
def stock_detail(symbol: str):
    try:
        return get_stock_detail_payload(symbol)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{symbol}/chart")
def stock_chart(
    symbol: str,
    mode: str = Query(default="mid"),
    timeframe: str = Query(default="D"),
):
    try:
        return get_stock_chart_payload(
            symbol=symbol,
            mode=mode,
            timeframe=timeframe,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{symbol}/analysis")
def stock_analysis(
    symbol: str,
    mode: str = Query(default="mid"),
    timeframe: str = Query(default="D"),
):
    try:
        return build_signal_narrative(
            symbol=symbol,
            mode=mode,
            timeframe=timeframe,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))