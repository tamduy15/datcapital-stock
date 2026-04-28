from fastapi import APIRouter, Header, HTTPException

from app.services.auth_guard import get_user_id_from_authorization
from app.services.watchlist_service import (
    add_to_watchlist,
    get_watchlist_payload,
    get_watchlist_status,
    remove_from_watchlist,
)
from app.services.live_watchlist_service import get_live_watchlist

router = APIRouter(prefix="/watchlists", tags=["watchlists"])


@router.get("")
def get_watchlists(authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return get_watchlist_payload(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@router.get("/live")
def get_watchlists_live(authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return get_live_watchlist(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
        
@router.get("/{symbol}")
def get_watchlist_symbol_status(symbol: str, authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return get_watchlist_status(symbol, user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{symbol}")
def add_watchlist(symbol: str, authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return add_to_watchlist(symbol, user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/{symbol}")
def delete_watchlist(symbol: str, authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return remove_from_watchlist(symbol, user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))