from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
from fastapi import HTTPException

from app.core.security import decode_access_token
from app.db.repos.user_repo import get_user_by_id
from app.db.repos.user_session_repo import (
    deactivate_session,
    get_session_by_id,
)


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(status_code=401, detail="Invalid Authorization header")

    return parts[1].strip()


def _is_expired(expires_at) -> bool:
    if expires_at is None:
        return False
    try:
        ts = pd.to_datetime(expires_at, utc=True)
        return ts.to_pydatetime() < datetime.now(timezone.utc)
    except Exception:
        return False


def get_auth_payload(authorization: str | None) -> dict:
    token = _extract_bearer_token(authorization)

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user_id = payload.get("sub")
    session_id = payload.get("sid")

    if not user_id:
        raise HTTPException(status_code=401, detail="Missing user in token")

    if not session_id:
        raise HTTPException(status_code=401, detail="Missing session in token")

    session = get_session_by_id(str(session_id))
    if not session or not session.get("is_active"):
        raise HTTPException(status_code=401, detail="Session has been logged out")

    if str(session.get("user_id")) != str(user_id):
        raise HTTPException(status_code=401, detail="Session user mismatch")

    user = get_user_by_id(str(user_id))
    if not user:
        deactivate_session(str(session_id))
        raise HTTPException(status_code=401, detail="Account does not exist")

    if not bool(user.get("is_active")):
        deactivate_session(str(session_id))
        raise HTTPException(status_code=401, detail="Account is inactive")

    if _is_expired(user.get("expires_at")):
        deactivate_session(str(session_id))
        raise HTTPException(status_code=401, detail="Account has expired")

    return {
        "user_id": str(user_id),
        "session_id": str(session_id),
        "token_payload": payload,
    }


def get_user_id_from_authorization(authorization: str | None) -> str:
    return get_auth_payload(authorization)["user_id"]


def logout_current_session(authorization: str | None) -> dict:
    auth = get_auth_payload(authorization)
    deactivate_session(auth["session_id"])
    return {"ok": True}