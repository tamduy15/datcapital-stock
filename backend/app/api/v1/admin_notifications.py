from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel

from app.services.auth_guard import get_auth_payload
from app.services.notification_service import (
    get_admin_sent_notifications_payload,
    send_admin_notification,
)

router = APIRouter(prefix="/admin/notifications", tags=["admin-notifications"])


class SendNotificationBody(BaseModel):
    recipient_mode: str  # single | all
    user_id: str | None = None
    title: str
    message: str
    href: str | None = None
    level: str = "info"


def _require_admin(authorization: str | None):
    auth = get_auth_payload(authorization)
    if auth["token_payload"].get("role") != "admin":
        raise HTTPException(status_code=403, detail="Bạn không có quyền quản trị")
    return auth


@router.post("/send")
def send_notification(
    body: SendNotificationBody,
    authorization: str | None = Header(default=None),
):
    auth = _require_admin(authorization)

    try:
        return send_admin_notification(
            actor_user_id=auth["user_id"],
            title=body.title,
            message=body.message,
            href=body.href,
            level=body.level,
            recipient_mode=body.recipient_mode,
            user_id=body.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@router.get("/history")
def admin_notification_history(
    authorization: str | None = Header(default=None),
    limit: int = Query(default=50, ge=1, le=200),
):
    auth = _require_admin(authorization)
    try:
        return get_admin_sent_notifications_payload(
            actor_user_id=auth["user_id"],
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))