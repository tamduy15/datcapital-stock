from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from app.services.auth_guard import get_auth_payload
from app.services.admin_user_service import (
    admin_create_user,
    admin_delete_user,
    admin_extend_user,
    admin_list_users,
    admin_reset_password,
    admin_toggle_user_active,
    admin_update_user,
)

router = APIRouter(prefix="/admin/users", tags=["admin-users"])


class CreateUserBody(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    username: str
    password: str
    role: str = "customer"
    duration_value: int
    duration_unit: str


class UpdateUserBody(BaseModel):
    full_name: str | None = None
    phone: str | None = None
    role: str = "customer"
    expires_at: str | None = None
    is_active: bool = True


class ResetPasswordBody(BaseModel):
    new_password: str


class ExtendUserBody(BaseModel):
    duration_value: int
    duration_unit: str


def _require_admin(authorization: str | None):
    auth = get_auth_payload(authorization)
    if auth["token_payload"].get("role") != "admin":
        raise HTTPException(status_code=403, detail="Bạn không có quyền quản trị")
    return auth


@router.get("")
def list_admin_users(authorization: str | None = Header(default=None)):
    _require_admin(authorization)
    return admin_list_users()


@router.post("")
def create_admin_user(
    body: CreateUserBody,
    authorization: str | None = Header(default=None),
):
    _require_admin(authorization)
    try:
        return admin_create_user(
            full_name=body.full_name,
            phone=body.phone,
            username=body.username,
            password=body.password,
            role=body.role,
            duration_value=body.duration_value,
            duration_unit=body.duration_unit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/{user_id}")
def update_admin_user(
    user_id: str,
    body: UpdateUserBody,
    authorization: str | None = Header(default=None),
):
    auth = _require_admin(authorization)
    try:
        return admin_update_user(
            target_user_id=user_id,
            full_name=body.full_name,
            phone=body.phone,
            role=body.role,
            expires_at=body.expires_at,
            is_active=body.is_active,
            actor_user_id=auth["user_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{user_id}/reset-password")
def reset_admin_user_password(
    user_id: str,
    body: ResetPasswordBody,
    authorization: str | None = Header(default=None),
):
    auth = _require_admin(authorization)
    try:
        return admin_reset_password(
            target_user_id=user_id,
            new_password=body.new_password,
            actor_user_id=auth["user_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{user_id}/extend")
def extend_admin_user(
    user_id: str,
    body: ExtendUserBody,
    authorization: str | None = Header(default=None),
):
    auth = _require_admin(authorization)
    try:
        return admin_extend_user(
            target_user_id=user_id,
            duration_value=body.duration_value,
            duration_unit=body.duration_unit,
            actor_user_id=auth["user_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{user_id}/toggle-active")
def toggle_admin_user_active(
    user_id: str,
    authorization: str | None = Header(default=None),
):
    auth = _require_admin(authorization)
    try:
        return admin_toggle_user_active(
            target_user_id=user_id,
            actor_user_id=auth["user_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{user_id}")
def delete_admin_user(
    user_id: str,
    authorization: str | None = Header(default=None),
):
    auth = _require_admin(authorization)
    try:
        return admin_delete_user(
            target_user_id=user_id,
            actor_user_id=auth["user_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))