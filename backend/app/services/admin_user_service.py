from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pandas as pd

from app.core.security import hash_password
from app.db.repos.user_repo import (
    create_user,
    delete_user,
    get_user_by_id,
    get_user_by_username,
    list_users,
    update_user_active,
    update_user_expires_at,
    update_user_password,
    update_user_profile,
)
from datetime import datetime, timezone
from dateutil.relativedelta import relativedelta
from app.services.notification_service import (
    create_account_extended_notification,
    create_notification,
)

def _coerce_duration_unit(unit: str) -> str:
    clean = str(unit or "").strip().lower()
    if clean not in {"day", "week", "month", "year"}:
        raise ValueError("Đơn vị thời hạn không hợp lệ")
    return clean


def _build_expires_at_from_duration(
    *,
    duration_value: int,
    duration_unit: str,
    base_time: datetime | None = None,
) -> str:
    if duration_value <= 0:
        raise ValueError("Thời lượng phải lớn hơn 0")

    unit = _coerce_duration_unit(duration_unit)
    base = base_time or datetime.now(timezone.utc)

    if unit == "day":
        target = base + relativedelta(days=duration_value)
    elif unit == "week":
        target = base + relativedelta(weeks=duration_value)
    elif unit == "month":
        target = base + relativedelta(months=duration_value)
    else:
        target = base + relativedelta(years=duration_value)

    return target.strftime("%Y-%m-%d %H:%M:%S")


def _normalize_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_username(value: str) -> str:
    return str(value).strip().lower()


def _status_label(user: dict) -> str:
    if not bool(user.get("is_active")):
        return "Bị khóa"

    expires_at = user.get("expires_at")
    if expires_at:
        try:
            ts = pd.to_datetime(expires_at)

            if ts.tzinfo is None:
                now = pd.Timestamp.now()
            else:
                now = pd.Timestamp.now(tz=ts.tzinfo)

            if ts < now:
                return "Hết hạn"
        except Exception:
            pass

    return "Hoạt động"


def _serialize_user(user: dict) -> dict:
    return {
        "id": user.get("id"),
        "full_name": user.get("full_name"),
        "phone": user.get("phone"),
        "username": user.get("username"),
        "role": user.get("role"),
        "created_at": str(user.get("created_at")) if user.get("created_at") is not None else None,
        "expires_at": str(user.get("expires_at")) if user.get("expires_at") is not None else None,
        "is_active": bool(user.get("is_active")),
        "status_label": _status_label(user),
    }


def admin_list_users() -> dict:
    users = list_users()
    return {
        "items": [_serialize_user(user) for user in users]
    }


def admin_create_user(
    *,
    full_name: str | None,
    phone: str | None,
    username: str,
    password: str,
    role: str,
    duration_value: int,
    duration_unit: str,
) -> dict:
    clean_username = _normalize_username(username)
    if not clean_username:
        raise ValueError("Username không được để trống")

    if get_user_by_username(clean_username):
        raise ValueError("Username đã tồn tại")

    if len(str(password).strip()) < 6:
        raise ValueError("Mật khẩu phải từ 6 ký tự trở lên")

    clean_role = _normalize_text(role) or "customer"
    if clean_role not in {"admin", "customer"}:
        raise ValueError("Role không hợp lệ")

    expires_at = _build_expires_at_from_duration(
        duration_value=duration_value,
        duration_unit=duration_unit,
    )

    create_user(
        user_id=str(uuid4()),
        full_name=_normalize_text(full_name),
        phone=_normalize_text(phone),
        username=clean_username,
        password_hash=hash_password(password.strip()),
        role=clean_role,
        expires_at=expires_at,
        is_active=True,
    )

    created = get_user_by_username(clean_username)
    return {
        "ok": True,
        "user": _serialize_user(created),
    }


def admin_update_user(
    *,
    target_user_id: str,
    full_name: str | None,
    phone: str | None,
    role: str,
    expires_at: str | None,
    is_active: bool,
    actor_user_id: str,
) -> dict:
    user = get_user_by_id(target_user_id)
    if not user:
        raise ValueError("Không tìm thấy tài khoản")

    clean_role = _normalize_text(role) or "customer"
    if clean_role not in {"admin", "customer"}:
        raise ValueError("Role không hợp lệ")

    if actor_user_id == target_user_id and not is_active:
        raise ValueError("Admin không thể tự khóa chính mình")

    update_user_profile(
        user_id=target_user_id,
        full_name=_normalize_text(full_name),
        phone=_normalize_text(phone),
        role=clean_role,
        expires_at=_normalize_text(expires_at),
        is_active=bool(is_active),
    )

    updated = get_user_by_id(target_user_id)
    return {
        "ok": True,
        "user": _serialize_user(updated),
    }


def admin_reset_password(
    *,
    target_user_id: str,
    new_password: str,
    actor_user_id: str,
) -> dict:
    user = get_user_by_id(target_user_id)
    if not user:
        raise ValueError("Không tìm thấy tài khoản")

    if len(str(new_password).strip()) < 6:
        raise ValueError("Mật khẩu mới phải từ 6 ký tự trở lên")

    update_user_password(target_user_id, hash_password(new_password.strip()))

    create_notification(
        user_id=target_user_id,
        type="account_security",
        title="Mật khẩu tài khoản đã được đặt lại",
        message="Admin vừa đặt lại mật khẩu cho tài khoản của bạn. Vui lòng đăng nhập lại và đổi mật khẩu nếu cần.",
        href="/account",
        level="warning",
        created_by=actor_user_id,
        meta={"action": "reset_password"},
    )

    return {"ok": True}


def admin_extend_user(
    *,
    target_user_id: str,
    duration_value: int,
    duration_unit: str,
    actor_user_id: str,
) -> dict:
    user = get_user_by_id(target_user_id)
    if not user:
        raise ValueError("Không tìm thấy tài khoản")

    current_expires_at = user.get("expires_at")
    now = datetime.now(timezone.utc)

    base_time = now
    if current_expires_at:
        try:
            parsed = pd.to_datetime(current_expires_at, utc=True).to_pydatetime()
            if parsed > now:
                base_time = parsed
        except Exception:
            base_time = now

    next_expires_at = _build_expires_at_from_duration(
        duration_value=duration_value,
        duration_unit=duration_unit,
        base_time=base_time,
    )

    update_user_expires_at(target_user_id, next_expires_at)
    updated = get_user_by_id(target_user_id)
    create_account_extended_notification(
        user_id=target_user_id,
        expires_at=str(updated.get("expires_at")) if updated and updated.get("expires_at") is not None else None,
        created_by=actor_user_id if "actor_user_id" in locals() else "admin",
    )
    return {
        "ok": True,
        "user": _serialize_user(updated),
    }


def admin_toggle_user_active(
    *,
    target_user_id: str,
    actor_user_id: str,
) -> dict:
    user = get_user_by_id(target_user_id)
    if not user:
        raise ValueError("Không tìm thấy tài khoản")

    if actor_user_id == target_user_id:
        raise ValueError("Admin không thể tự khóa chính mình")

    next_state = not bool(user.get("is_active"))
    update_user_active(target_user_id, next_state)
    updated = get_user_by_id(target_user_id)

    create_notification(
        user_id=target_user_id,
        type="account_status",
        title="Tài khoản đã được mở khóa" if next_state else "Tài khoản đã bị khóa",
        message=(
            "Tài khoản của bạn đã được admin mở khóa và có thể đăng nhập lại."
            if next_state
            else "Tài khoản của bạn đã bị admin khóa. Vui lòng liên hệ để được hỗ trợ."
        ),
        href="/account",
        level="success" if next_state else "warning",
        created_by=actor_user_id,
        meta={"is_active": next_state},
    )

    return {
        "ok": True,
        "user": _serialize_user(updated),
    }


def admin_delete_user(
    *,
    target_user_id: str,
    actor_user_id: str,
) -> dict:
    user = get_user_by_id(target_user_id)
    if not user:
        raise ValueError("Không tìm thấy tài khoản")

    if actor_user_id == target_user_id:
        raise ValueError("Admin không thể tự xóa chính mình")

    delete_user(target_user_id)
    return {"ok": True}