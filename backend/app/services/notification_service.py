from __future__ import annotations

from datetime import datetime, timezone

from app.db.repos.notification_repo import (
    count_unread_notifications,
    create_notification,
    has_unread_notification_by_key,
    list_admin_sent_notifications,
    list_notifications_for_user,
    mark_all_notifications_as_read,
    mark_notification_as_read,
)
from app.db.repos.user_repo import get_user_by_id, list_users


ALLOWED_TYPES = {"admin_message", "account_expiry", "account_extended", "session"}
ALLOWED_LEVELS = {"info", "success", "warning", "danger"}


def _serialize_item(item: dict) -> dict:
    return {
        "id": item.get("id"),
        "type": item.get("type"),
        "title": item.get("title"),
        "message": item.get("message"),
        "href": item.get("href"),
        "level": item.get("level"),
        "is_read": bool(item.get("is_read")),
        "created_at": item.get("created_at"),
        "created_by": item.get("created_by"),
    }


def get_notifications_payload(user_id: str, limit: int = 20) -> dict:
    items = list_notifications_for_user(user_id=user_id, limit=limit)
    unread = count_unread_notifications(user_id)
    return {
        "items": [_serialize_item(item) for item in items],
        "unread_count": unread,
    }


def get_unread_count_payload(user_id: str) -> dict:
    return {
        "unread_count": count_unread_notifications(user_id)
    }


def read_notification(user_id: str, notification_id: str) -> dict:
    mark_notification_as_read(notification_id, user_id)
    return {"ok": True}


def read_all_notifications(user_id: str) -> dict:
    mark_all_notifications_as_read(user_id)
    return {"ok": True}


def send_admin_notification(
    *,
    actor_user_id: str,
    title: str,
    message: str,
    href: str | None,
    level: str,
    recipient_mode: str,
    user_id: str | None = None,
) -> dict:
    clean_title = str(title or "").strip()
    clean_message = str(message or "").strip()
    clean_href = str(href or "").strip() or None
    clean_level = str(level or "info").strip().lower()
    clean_mode = str(recipient_mode or "").strip().lower()

    if not clean_title:
        raise ValueError("Tiêu đề không được để trống")

    if not clean_message:
        raise ValueError("Nội dung không được để trống")

    if clean_level not in ALLOWED_LEVELS:
        raise ValueError("Mức độ thông báo không hợp lệ")

    target_user_ids: list[str] = []

    if clean_mode == "single":
        if not user_id:
            raise ValueError("Thiếu user_id người nhận")
        target = get_user_by_id(user_id)
        if not target:
            raise ValueError("Không tìm thấy người nhận")
        target_user_ids = [str(target["id"])]

    elif clean_mode == "all":
        users = list_users()
        target_user_ids = [str(u["id"]) for u in users if u and bool(u.get("is_active"))]

    else:
        raise ValueError("recipient_mode không hợp lệ")

    for target_user_id in target_user_ids:
        create_notification(
            user_id=target_user_id,
            type="admin_message",
            title=clean_title,
            message=clean_message,
            href=clean_href,
            level=clean_level,
            created_by=actor_user_id,
            meta={"sender_type": "admin"},
        )

    return {
        "ok": True,
        "sent": len(target_user_ids),
    }


def create_account_extended_notification(
    *,
    user_id: str,
    expires_at: str | None,
    created_by: str = "system",
) -> None:
    message = (
        f"Tài khoản của bạn đã được gia hạn. Hạn dùng mới: {expires_at}."
        if expires_at
        else "Tài khoản của bạn đã được gia hạn."
    )

    create_notification(
        user_id=user_id,
        type="account_extended",
        title="Tài khoản đã được gia hạn",
        message=message,
        href="/account",
        level="success",
        created_by=created_by,
    )

def get_admin_sent_notifications_payload(actor_user_id: str, limit: int = 50) -> dict:
    items = list_admin_sent_notifications(created_by=actor_user_id, limit=limit)
    return {
        "items": [_serialize_item(item) for item in items]
    }

def create_account_expiry_notification_if_needed(
    *,
    user_id: str,
    expires_at: str | None,
    days_left: int,
) -> bool:
    if not expires_at:
        return False

    if days_left not in {7, 3, 1, 0}:
        return False

    title = (
        "Tài khoản đã hết hạn"
        if days_left == 0
        else f"Tài khoản còn {days_left} ngày sử dụng"
    )

    message = (
        "Tài khoản của bạn đã hết hạn. Vui lòng liên hệ admin để gia hạn."
        if days_left == 0
        else f"Tài khoản của bạn còn {days_left} ngày sử dụng. Hạn dùng: {expires_at}."
    )

    already_exists = has_unread_notification_by_key(
        user_id=user_id,
        type="account_expiry",
        title=title,
        message=message,
    )
    if already_exists:
        return False

    create_notification(
        user_id=user_id,
        type="account_expiry",
        title=title,
        message=message,
        href="/account",
        level="danger" if days_left == 0 else "warning",
        created_by="system",
        meta={"days_left": days_left, "expires_at": expires_at},
    )
    return True

