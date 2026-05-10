from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.services.realtime_webhook_ingest_service import ingest_realtime_event

router = APIRouter(prefix="/realtime-ingest", tags=["realtime-ingest"])

DEBUG_LOG_PATH = Path("data/debug/realtime_webhook.jsonl")


class RealtimeEventBody(BaseModel):
    timestamp: str | None = None
    event_type: str | None = None
    raw_data: dict[str, Any] | None = None
    data: dict[str, Any] | None = None
    payload: dict[str, Any] | None = None
    type: str | None = None


def _write_debug_log(record: dict[str, Any]) -> None:
    DEBUG_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DEBUG_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


@router.post("/webhook")
def realtime_webhook(body: RealtimeEventBody):
    try:
        raw = body.raw_data or body.data or body.payload or {}
        event_type = (
            body.event_type
            or body.type
            or raw.get("event_type")
            or raw.get("type")
            or ""
        ).strip()

        # chỉ log các event hữu ích để debug
        if event_type.lower() in {"stock", "index", "board"}:
            _write_debug_log(
                {
                    "logged_at": datetime.now().isoformat(),
                    "body_event_type": body.event_type,
                    "resolved_event_type": event_type,
                    "raw_keys": list(raw.keys())[:50],
                    "raw_sample": {k: raw.get(k) for k in list(raw.keys())[:25]},
                    "full_body": body.model_dump(),
                }
            )

        return ingest_realtime_event(event_type=event_type, payload=raw)
    except Exception as exc:
        _write_debug_log(
            {
                "logged_at": datetime.now().isoformat(),
                "error": str(exc),
                "body": body.model_dump(),
            }
        )
        raise HTTPException(status_code=500, detail=str(exc))