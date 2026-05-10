from fastapi import APIRouter, HTTPException, Query

from app.services.screener_service import get_screener_meta, get_screener_payload

router = APIRouter(prefix="/screener", tags=["screener"])


@router.get("/meta")
def screener_meta():
    try:
        return get_screener_meta()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("")
def screener(
    mode: str = Query(default="mid"),
    timeframe: str = Query(default="D"),
    signal: str | None = Query(default=None),
    signal_code: str | None = Query(default=None),
    exchange: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    holding: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    lookback: int = Query(default=20, ge=1, le=252),
    system_side: str | None = Query(default=None),
    price_rule: str | None = Query(default=None),
    volume_rule: str | None = Query(default=None),
    ma_rule: str | None = Query(default=None),
    macd_rule: str | None = Query(default=None),
    bb_rule: str | None = Query(default=None),
    rsi_rule: str | None = Query(default=None),
    psar_rule: str | None = Query(default=None),
    ichimoku_rule: str | None = Query(default=None),
    sort_by: str | None = Query(default=None),
):
    try:
        return get_screener_payload(
            mode=mode,
            timeframe=timeframe,
            signal=signal,
            signal_code=signal_code,
            exchange=exchange,
            industry=industry,
            holding=holding,
            keyword=keyword,
            lookback=lookback,
            system_side=system_side,
            price_rule=price_rule,
            volume_rule=volume_rule,
            ma_rule=ma_rule,
            macd_rule=macd_rule,
            bb_rule=bb_rule,
            rsi_rule=rsi_rule,
            psar_rule=psar_rule,
            ichimoku_rule=ichimoku_rule,
            sort_by=sort_by,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))