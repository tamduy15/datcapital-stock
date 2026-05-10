from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query

from app.services.auth_guard import get_user_id_from_authorization
from app.services.notification_service import (
    get_notifications_payload,
    get_unread_count_payload,
    read_all_notifications,
    read_notification,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    authorization: str | None = Header(default=None),
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return get_notifications_payload(user_id=user_id, limit=limit)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/unread-count")
def unread_count(
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return get_unread_count_payload(user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/{notification_id}/read")
def mark_read(
    notification_id: str,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return read_notification(user_id=user_id, notification_id=notification_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/read-all")
def mark_all_read(
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return read_all_notifications(user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))