from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any

import redis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from app.services.auth_guard import get_user_id_from_authorization
from app.services.notification_service import get_notifications_payload


router = APIRouter(tags=["websocket"])

DEFAULT_POLL_INTERVAL_SECONDS = 1.2
DEFAULT_HEARTBEAT_SECONDS = 20.0

QUOTE_KEY_PREFIX = "dc:quote:"
INDEX_KEY_PREFIX = "dc:index:"
SIGNAL_KEY_PREFIX = "dc:signal:"

INDEX_ALIASES = {
    "VNINDEX": "VNINDEX",
    "VN30": "VN30",
    "VN30INDEX": "VN30",
    "HNX": "HNX",
    "HNXINDEX": "HNX",
    "UPCOM": "UPCOM",
    "UPCOMINDEX": "UPCOM",
}


@dataclass
class SignalSubscription:
    symbol: str
    mode: str = "mid"
    timeframe: str = "D"

    @property
    def key(self) -> str:
        return f"{self.symbol}:{self.mode}:{self.timeframe}"


@dataclass
class ClientState:
    quote_symbols: set[str] = field(default_factory=set)
    index_symbols: set[str] = field(default_factory=set)
    signal_subscriptions: dict[str, SignalSubscription] = field(default_factory=dict)
    last_payload_by_key: dict[str, str] = field(default_factory=dict)
    last_heartbeat_at: float = 0.0
    poll_interval_seconds: float = DEFAULT_POLL_INTERVAL_SECONDS
    notification_user_id: str | None = None
    notification_limit: int = 20


def _redis_client() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _normalize_symbol(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None

    return text.upper()


def _normalize_index(value: Any) -> str | None:
    symbol = _normalize_symbol(value)
    if not symbol:
        return None

    return INDEX_ALIASES.get(symbol, symbol)


def _normalize_mode(value: Any) -> str:
    mode = str(value or "mid").strip().lower()
    return "short" if mode == "short" else "mid"


def _normalize_timeframe(value: Any) -> str:
    timeframe = str(value or "D").strip().upper()
    return timeframe if timeframe in {"D", "W", "M"} else "D"


def _json_dumps(payload: Any) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def _json_loads(raw: str | None) -> dict | None:
    if not raw:
        return None

    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _read_json_key(client: redis.Redis, key: str) -> dict | None:
    try:
        return _json_loads(client.get(key))
    except Exception:
        return None


def _pick_fingerprint_payload(payload: dict, keys: list[str]) -> dict:
    return {key: payload.get(key) for key in keys if key in payload}


def _quote_fingerprint(payload: dict) -> str:
    return _json_dumps(
        _pick_fingerprint_payload(
            payload,
            [
                "symbol",
                "price",
                "last_price",
                "reference_price",
                "open",
                "high",
                "low",
                "change",
                "change_value",
                "change_pct",
                "volume",
                "total_volume",
                "last_volume",
                "value",
                "trading_value",
            ],
        )
    )


def _index_fingerprint(payload: dict) -> str:
    return _json_dumps(
        _pick_fingerprint_payload(
            payload,
            [
                "symbol",
                "name",
                "price",
                "last_price",
                "reference_price",
                "open",
                "high",
                "low",
                "close",
                "close_price",
                "change",
                "change_value",
                "change_pct",
                "volume",
                "total_volume",
            ],
        )
    )


def _signal_fingerprint(payload: dict) -> str:
    return _json_dumps(
        _pick_fingerprint_payload(
            payload,
            [
                "symbol",
                "mode",
                "timeframe",
                "signal",
                "signal_code",
                "signal_side",
                "action",
                "entry_price",
                "target",
                "target1",
                "target2",
                "target3",
                "target4",
                "stoploss",
                "stop_loss",
                "holding",
                "candle_state",
                "is_provisional",
                "source",
            ],
        )
    )


def _notification_fingerprint(payload: dict) -> str:
    items = payload.get("items") or []
    compact_items = []

    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue

            compact_items.append(
                {
                    "id": item.get("id"),
                    "is_read": item.get("is_read"),
                    "read_at": item.get("read_at"),
                    "created_at": item.get("created_at"),
                }
            )

    return _json_dumps(
        {
            "unread_count": payload.get("unread_count"),
            "items": compact_items,
        }
    )


def _parse_string_list(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, str):
        symbol = _normalize_symbol(value)
        return [symbol] if symbol else []

    if isinstance(value, list):
        out = []

        for item in value:
            symbol = _normalize_symbol(item)
            if symbol:
                out.append(symbol)

        return out

    return []


def _normalize_notification_token(value: Any) -> str | None:
    token = _safe_text(value)
    if not token:
        return None

    if token.lower().startswith("bearer "):
        return token

    return f"Bearer {token}"


def _apply_notification_subscription(
    state: ClientState,
    message: dict,
) -> str | None:
    notifications = message.get("notifications")

    if notifications is None:
        return None

    if notifications is False:
        state.notification_user_id = None
        state.notification_limit = 20
        return None

    if not isinstance(notifications, dict):
        return "Invalid notifications subscription payload"

    enabled = bool(notifications.get("enabled", True))

    if not enabled:
        state.notification_user_id = None
        state.notification_limit = 20
        return None

    authorization = _normalize_notification_token(
        notifications.get("token") or notifications.get("authorization")
    )

    if not authorization:
        state.notification_user_id = None
        return "Missing notification authorization token"

    try:
        state.notification_user_id = get_user_id_from_authorization(authorization)
    except Exception as exc:
        state.notification_user_id = None
        return f"Invalid notification authorization token: {exc}"

    try:
        limit = int(notifications.get("limit") or 20)
        state.notification_limit = min(max(limit, 1), 100)
    except Exception:
        state.notification_limit = 20

    return None


def _apply_subscribe_message(state: ClientState, message: dict) -> None:
    quote_symbols = _parse_string_list(message.get("symbols")) + _parse_string_list(
        message.get("quotes")
    )

    for symbol in quote_symbols:
        state.quote_symbols.add(symbol)

    for raw_index in _parse_string_list(message.get("indices")):
        index_symbol = _normalize_index(raw_index)
        if index_symbol:
            state.index_symbols.add(index_symbol)

    mode = _normalize_mode(message.get("mode"))
    timeframe = _normalize_timeframe(message.get("timeframe"))

    for symbol in _parse_string_list(message.get("signal_symbols")):
        sub = SignalSubscription(symbol=symbol, mode=mode, timeframe=timeframe)
        state.signal_subscriptions[sub.key] = sub

    signals = message.get("signals")
    if isinstance(signals, list):
        for item in signals:
            if not isinstance(item, dict):
                continue

            symbol = _normalize_symbol(item.get("symbol"))
            if not symbol:
                continue

            sub = SignalSubscription(
                symbol=symbol,
                mode=_normalize_mode(item.get("mode", mode)),
                timeframe=_normalize_timeframe(item.get("timeframe", timeframe)),
            )
            state.signal_subscriptions[sub.key] = sub


def _apply_unsubscribe_message(state: ClientState, message: dict) -> None:
    quote_symbols = _parse_string_list(message.get("symbols")) + _parse_string_list(
        message.get("quotes")
    )

    for symbol in quote_symbols:
        state.quote_symbols.discard(symbol)

    for raw_index in _parse_string_list(message.get("indices")):
        index_symbol = _normalize_index(raw_index)
        if index_symbol:
            state.index_symbols.discard(index_symbol)

    for symbol in _parse_string_list(message.get("signal_symbols")):
        prefix = f"{symbol}:"

        for key in list(state.signal_subscriptions):
            if key.startswith(prefix):
                state.signal_subscriptions.pop(key, None)

    signals = message.get("signals")
    if isinstance(signals, list):
        for item in signals:
            if not isinstance(item, dict):
                continue

            symbol = _normalize_symbol(item.get("symbol"))
            if not symbol:
                continue

            sub = SignalSubscription(
                symbol=symbol,
                mode=_normalize_mode(item.get("mode")),
                timeframe=_normalize_timeframe(item.get("timeframe")),
            )
            state.signal_subscriptions.pop(sub.key, None)


def _subscriptions_payload(state: ClientState) -> dict:
    return {
        "quotes": sorted(state.quote_symbols),
        "indices": sorted(state.index_symbols),
        "signals": sorted(state.signal_subscriptions.keys()),
        "notifications": bool(state.notification_user_id),
    }


def _collect_quote_updates(
    client: redis.Redis,
    state: ClientState,
    *,
    force: bool = False,
) -> list[dict]:
    updates = []

    for symbol in sorted(state.quote_symbols):
        redis_key = f"{QUOTE_KEY_PREFIX}{symbol}"
        payload = _read_json_key(client, redis_key)

        if not payload:
            continue

        fingerprint = _quote_fingerprint(payload)
        state_key = f"quote:{symbol}"

        if force or state.last_payload_by_key.get(state_key) != fingerprint:
            state.last_payload_by_key[state_key] = fingerprint
            updates.append(payload)

    return updates


def _collect_index_updates(
    client: redis.Redis,
    state: ClientState,
    *,
    force: bool = False,
) -> list[dict]:
    updates = []

    for symbol in sorted(state.index_symbols):
        redis_key = f"{INDEX_KEY_PREFIX}{symbol}"
        payload = _read_json_key(client, redis_key)

        if not payload:
            continue

        fingerprint = _index_fingerprint(payload)
        state_key = f"index:{symbol}"

        if force or state.last_payload_by_key.get(state_key) != fingerprint:
            state.last_payload_by_key[state_key] = fingerprint
            updates.append(payload)

    return updates


def _collect_signal_updates(
    client: redis.Redis,
    state: ClientState,
    *,
    force: bool = False,
) -> list[dict]:
    updates = []

    for sub in sorted(state.signal_subscriptions.values(), key=lambda item: item.key):
        redis_key = f"{SIGNAL_KEY_PREFIX}{sub.symbol}:{sub.mode}:{sub.timeframe}"
        payload = _read_json_key(client, redis_key)

        if not payload:
            continue

        fingerprint = _signal_fingerprint(payload)
        state_key = f"signal:{sub.key}"

        if force or state.last_payload_by_key.get(state_key) != fingerprint:
            state.last_payload_by_key[state_key] = fingerprint
            updates.append(payload)

    return updates


def _collect_notification_update(
    state: ClientState,
    *,
    force: bool = False,
) -> dict | None:
    if not state.notification_user_id:
        return None

    try:
        payload = get_notifications_payload(
            user_id=state.notification_user_id,
            limit=state.notification_limit,
        )
    except Exception:
        return None

    fingerprint = _notification_fingerprint(payload)
    state_key = f"notifications:{state.notification_user_id}:{state.notification_limit}"

    if force or state.last_payload_by_key.get(state_key) != fingerprint:
        state.last_payload_by_key[state_key] = fingerprint
        return payload

    return None


async def _safe_send_json(websocket: WebSocket, payload: dict) -> bool:
    if websocket.client_state != WebSocketState.CONNECTED:
        return False

    try:
        await websocket.send_json(payload)
        return True
    except Exception:
        return False


async def _send_snapshot(
    client: redis.Redis,
    websocket: WebSocket,
    state: ClientState,
) -> bool:
    quote_updates = _collect_quote_updates(client, state, force=True)
    index_updates = _collect_index_updates(client, state, force=True)
    signal_updates = _collect_signal_updates(client, state, force=True)
    notification_payload = _collect_notification_update(state, force=True)

    if quote_updates:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "quote_snapshot",
                "items": quote_updates,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    if index_updates:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "index_snapshot",
                "items": index_updates,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    if signal_updates:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "signal_snapshot",
                "items": signal_updates,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    if notification_payload:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "notification_snapshot",
                "payload": notification_payload,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    return True


async def _send_diff_updates(
    client: redis.Redis,
    websocket: WebSocket,
    state: ClientState,
) -> bool:
    quote_updates = _collect_quote_updates(client, state)
    index_updates = _collect_index_updates(client, state)
    signal_updates = _collect_signal_updates(client, state)
    notification_payload = _collect_notification_update(state)

    if quote_updates:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "quote_update",
                "items": quote_updates,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    if index_updates:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "index_update",
                "items": index_updates,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    if signal_updates:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "signal_update",
                "items": signal_updates,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    if notification_payload:
        ok = await _safe_send_json(
            websocket,
            {
                "type": "notification_update",
                "payload": notification_payload,
                "ts": time.time(),
            },
        )
        if not ok:
            return False

    now = time.time()
    if now - state.last_heartbeat_at >= DEFAULT_HEARTBEAT_SECONDS:
        state.last_heartbeat_at = now

        return await _safe_send_json(
            websocket,
            {
                "type": "heartbeat",
                "ts": now,
                "subscriptions": _subscriptions_payload(state),
            },
        )

    return True


async def _handle_message(
    client: redis.Redis,
    websocket: WebSocket,
    state: ClientState,
    raw_message: str,
) -> bool:
    try:
        message = json.loads(raw_message)
    except Exception:
        return await _safe_send_json(
            websocket,
            {
                "type": "error",
                "message": "Invalid JSON message",
                "ts": time.time(),
            },
        )

    if not isinstance(message, dict):
        return await _safe_send_json(
            websocket,
            {
                "type": "error",
                "message": "Message must be an object",
                "ts": time.time(),
            },
        )

    message_type = str(message.get("type") or "").strip().lower()

    if message_type == "ping":
        return await _safe_send_json(
            websocket,
            {
                "type": "pong",
                "ts": time.time(),
            },
        )

    if message_type == "subscribe":
        _apply_subscribe_message(state, message)
        notification_error = _apply_notification_subscription(state, message)

        ok = await _safe_send_json(
            websocket,
            {
                "type": "subscribed",
                "subscriptions": _subscriptions_payload(state),
                "ts": time.time(),
            },
        )
        if not ok:
            return False

        if notification_error:
            await _safe_send_json(
                websocket,
                {
                    "type": "error",
                    "message": notification_error,
                    "ts": time.time(),
                },
            )

        return await _send_snapshot(client, websocket, state)

    if message_type == "unsubscribe":
        _apply_unsubscribe_message(state, message)

        if message.get("notifications") is not None:
            state.notification_user_id = None
            state.notification_limit = 20

        return await _safe_send_json(
            websocket,
            {
                "type": "unsubscribed",
                "subscriptions": _subscriptions_payload(state),
                "ts": time.time(),
            },
        )

    if message_type == "snapshot":
        return await _send_snapshot(client, websocket, state)

    if message_type == "set_poll_interval":
        try:
            next_interval = float(message.get("seconds"))
            state.poll_interval_seconds = min(max(next_interval, 0.5), 10.0)
        except Exception:
            pass

        return await _safe_send_json(
            websocket,
            {
                "type": "poll_interval",
                "seconds": state.poll_interval_seconds,
                "ts": time.time(),
            },
        )

    return await _safe_send_json(
        websocket,
        {
            "type": "error",
            "message": f"Unsupported message type: {message_type or '<empty>'}",
            "ts": time.time(),
        },
    )


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    client = _redis_client()
    state = ClientState(last_heartbeat_at=time.time())

    await _safe_send_json(
        websocket,
        {
            "type": "connected",
            "protocol": "datcap-ws-v1",
            "ts": time.time(),
        },
    )

    try:
        while True:
            try:
                raw_message = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=state.poll_interval_seconds,
                )

                ok = await _handle_message(client, websocket, state, raw_message)
                if not ok:
                    break

            except asyncio.TimeoutError:
                ok = await _send_diff_updates(client, websocket, state)
                if not ok:
                    break

    except WebSocketDisconnect:
        return

    except Exception as exc:
        await _safe_send_json(
            websocket,
            {
                "type": "error",
                "message": str(exc),
                "ts": time.time(),
            },
        )