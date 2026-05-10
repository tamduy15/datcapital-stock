from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from app.services.auth_guard import (
    get_user_id_from_authorization,
)
from app.services.auth_service import (
    change_password,
    get_current_user_payload,
    login_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str
    password: str


class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: str


@router.post("/login")
async def auth_login(
    body: LoginBody,
    user_agent: str | None = Header(default=None),
):
    try:
        return await login_user(
            username=body.username.strip(),
            password=body.password,
            device_fingerprint=user_agent,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/me")
async def auth_me(authorization: str | None = Header(default=None)):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await get_current_user_payload(user_id)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))


@router.post("/change-password")
async def auth_change_password(
    body: ChangePasswordBody,
    authorization: str | None = Header(default=None),
):
    try:
        user_id = get_user_id_from_authorization(authorization)
        return await change_password(
            user_id=user_id,
            current_password=body.current_password,
            new_password=body.new_password,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/logout")
def auth_logout(authorization: str | None = Header(default=None)):
    # Local-safe logout: frontend chỉ cần xóa token.
    # Không gọi user_session_repo DuckDB nữa.
    return {"ok": True}