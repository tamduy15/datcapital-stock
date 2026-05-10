from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from app.services.dashboard_watchlist_service import get_dashboard_watchlist
from app.services.auth_guard import get_user_id_from_authorization
from app.services.watchlist_service import (
    add_to_watchlist,
    get_watchlist_payload,
    get_watchlist_status,
    remove_from_watchlist,
)
from app.services.watchlist_lists_service import (
    add_symbol_to_list_payload,
    create_watchlist_list_payload,
    delete_watchlist_list_payload,
    get_watchlist_list_symbols_payload,
    get_watchlist_lists_payload,
    remove_symbol_from_list_payload,
    update_watchlist_list_payload,
)

router = APIRouter(prefix="/watchlists", tags=["watchlists"])


class CreateWatchlistListRequest(BaseModel):
    name: str


class UpdateWatchlistListRequest(BaseModel):
    name: str | None = None
    is_default: bool | None = None


@router.get("")
async def get_watchlists(authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_watchlist_payload(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/lists")
async def get_watchlist_lists(authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_watchlist_lists_payload(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/lists")
async def create_watchlist_list(
    payload: CreateWatchlistListRequest,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await create_watchlist_list_payload(
            user_id=user_id,
            name=payload.name,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.patch("/lists/{list_id}")
async def update_watchlist_list(
    list_id: str,
    payload: UpdateWatchlistListRequest,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await update_watchlist_list_payload(
            user_id=user_id,
            list_id=list_id,
            name=payload.name,
            is_default=payload.is_default,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/lists/{list_id}")
async def delete_watchlist_list(
    list_id: str,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await delete_watchlist_list_payload(user_id=user_id, list_id=list_id)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/lists/{list_id}/symbols")
async def get_watchlist_list_symbols(
    list_id: str,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_watchlist_list_symbols_payload(user_id=user_id, list_id=list_id)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/lists/{list_id}/symbols/{symbol}")
async def add_symbol_to_watchlist_list(
    list_id: str,
    symbol: str,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await add_symbol_to_list_payload(
            user_id=user_id,
            list_id=list_id,
            symbol=symbol,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/lists/{list_id}/symbols/{symbol}")
async def remove_symbol_from_watchlist_list(
    list_id: str,
    symbol: str,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await remove_symbol_from_list_payload(
            user_id=user_id,
            list_id=list_id,
            symbol=symbol,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/live")
async def get_watchlists_live(authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_dashboard_watchlist(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/{symbol}")
async def get_watchlist_symbol_status(
    symbol: str,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_watchlist_status(symbol, user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{symbol}")
async def add_watchlist(symbol: str, authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await add_to_watchlist(symbol, user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.delete("/{symbol}")
async def delete_watchlist(symbol: str, authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await remove_from_watchlist(symbol, user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))