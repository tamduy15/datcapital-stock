from __future__ import annotations

from typing import Any

from app.db.repos.watchlist_notification_state_repo import (
    get_watchlist_notification_state,
    list_all_watchlist_users,
    upsert_watchlist_notification_state,
)
from app.services.dashboard_watchlist_service import get_dashboard_watchlist
from app.services.notification_service import create_notification
import asyncio


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _extract_action(item: dict) -> str | None:
    action = item.get("action")
    if action is None:
        return None
    return str(action).strip().upper() or None


def _extract_symbol(item: dict) -> str | None:
    symbol = item.get("symbol")
    if symbol is None:
        return None
    return str(symbol).strip().upper() or None


def _extract_last_signal_label(item: dict) -> str | None:
    for key in ["last_signal_label", "latest_signal_label", "signal_label"]:
        if item.get(key):
            return str(item[key]).strip()
    latest_signal = item.get("latest_signal")
    if isinstance(latest_signal, dict):
        label = latest_signal.get("label")
        if label:
            return str(label).strip()
    return None


def _extract_last_signal_time(item: dict) -> str | None:
    for key in ["last_signal_time", "signal_time", "snapshot_time"]:
        if item.get(key):
            return str(item[key]).strip()
    latest_signal = item.get("latest_signal")
    if isinstance(latest_signal, dict):
        signal_time = latest_signal.get("time")
        if signal_time:
            return str(signal_time).strip()
    return None


def _extract_last_price(item: dict) -> float | None:
    for key in ["last_close", "close", "last_price", "price"]:
        value = _safe_float(item.get(key))
        if value is not None:
            return value

    quote_snapshot = item.get("quote_snapshot")
    if isinstance(quote_snapshot, dict):
        for key in ["close", "last_price", "price"]:
            value = _safe_float(quote_snapshot.get(key))
            if value is not None:
                return value

    return None


def _extract_holding(item: dict) -> bool:
    for key in ["is_holding", "holding"]:
        if key in item:
            return bool(item.get(key))
    return False

def _safe_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _upper(value: Any) -> str | None:
    text = _safe_text(value)
    return text.upper() if text else None


def _extract_system_status(item: dict) -> str | None:
    return _upper(
        item.get("system_signal_status")
        or item.get("signal_status")
        or item.get("realtime_signal_status")
        or item.get("signal")
    )


def _extract_event_side(item: dict) -> str | None:
    return _upper(
        item.get("event_signal_side")
        or item.get("signal_side")
        or item.get("realtime_signal_side")
    )


def _extract_event_code(item: dict) -> str | None:
    return _safe_text(
        item.get("event_signal_code")
        or item.get("latest_signal_code")
        or item.get("signal_code")
        or item.get("last_signal_label")
    )


def _extract_event_date(item: dict) -> str | None:
    return _safe_text(
        item.get("event_signal_date")
        or item.get("last_signal_time")
        or item.get("signal_snapshot_time")
        or item.get("snapshot_time")
    )


def _extract_recommendation(item: dict) -> str | None:
    return _safe_text(item.get("recommendation") or item.get("action"))


def _is_buy_event(item: dict) -> bool:
    status = _extract_system_status(item)
    side = _extract_event_side(item)
    code = _upper(_extract_event_code(item))

    return bool(
        status in {"MUA", "BUY"}
        or side == "BUY"
        or (code and code.startswith("BUY") and side == "BUY")
    )


def _is_sell_event(item: dict) -> bool:
    status = _extract_system_status(item)
    side = _extract_event_side(item)
    code = _upper(_extract_event_code(item))

    return bool(
        status in {"BÁN", "BAN", "SELL"}
        or side == "SELL"
        or (code and code.startswith("SELL") and side == "SELL")
    )


def _signal_fingerprint(item: dict, symbol: str) -> str | None:
    side = _extract_event_side(item)
    code = _extract_event_code(item)
    date = _extract_event_date(item)

    if not side or not code or not date:
        return None

    return f"{symbol}|{date}|{side}|{code}"
    
def _target_key(target_no: int) -> str:
    return f"target{target_no}"


def _create_buy_notification(user_id: str, symbol: str, signal_label: str | None) -> None:
    create_notification(
        user_id=user_id,
        type="watchlist_signal",
        title=f"{symbol}: Tín hiệu Mua",
        message=(
            f"{symbol} vừa xuất hiện tín hiệu Mua."
            if not signal_label
            else f"{symbol} vừa xuất hiện tín hiệu Mua ({signal_label})."
        ),
        href=f"/stock/{symbol}",
        level="success",
        created_by="system",
        meta={"symbol": symbol, "event": "buy", "signal_label": signal_label},
    )


def _create_sell_notification(
    user_id: str,
    symbol: str,
    signal_label: str | None,
    is_holding: bool,
) -> None:
    create_notification(
        user_id=user_id,
        type="watchlist_signal",
        title=f"{symbol}: Tín hiệu Bán",
        message=(
            f"{symbol} vừa xuất hiện tín hiệu Bán."
            if not is_holding
            else f"{symbol} đang nắm giữ và vừa xuất hiện tín hiệu Bán."
        )
        + (f" ({signal_label})" if signal_label else ""),
        href=f"/stock/{symbol}",
        level="warning" if not is_holding else "danger",
        created_by="system",
        meta={
            "symbol": symbol,
            "event": "sell",
            "signal_label": signal_label,
            "is_holding": is_holding,
        },
    )


def _create_action_changed_notification(
    user_id: str,
    symbol: str,
    previous_action: str,
    current_action: str,
) -> None:
    create_notification(
        user_id=user_id,
        type="watchlist_signal",
        title=f"{symbol} đổi trạng thái {previous_action} → {current_action}",
        message=f"Mã {symbol} vừa đổi trạng thái từ {previous_action} sang {current_action}.",
        href=f"/stock/{symbol}",
        level="info",
        created_by="system",
        meta={
            "symbol": symbol,
            "event": "action_changed",
            "previous_action": previous_action,
            "current_action": current_action,
        },
    )


def _create_target_notification(
    user_id: str,
    symbol: str,
    target_no: int,
    target_price: float,
    last_price: float,
) -> None:
    create_notification(
        user_id=user_id,
        type="watchlist_target",
        title=f"{symbol} chạm Target {target_no}",
        message=(
            f"Mã {symbol} đã chạm Target {target_no}. "
            f"Giá hiện tại: {last_price:.2f}, Target {target_no}: {target_price:.2f}."
        ),
        href=f"/stock/{symbol}",
        level="success",
        created_by="system",
        meta={
            "symbol": symbol,
            "event": f"target{target_no}",
            "target_price": target_price,
            "last_price": last_price,
        },
    )


def _create_stoploss_notification(
    user_id: str,
    symbol: str,
    stop_loss: float,
    last_price: float,
) -> None:
    create_notification(
        user_id=user_id,
        type="watchlist_risk",
        title=f"{symbol} thủng Stoploss",
        message=(
            f"Mã {symbol} đã thủng stoploss. "
            f"Giá hiện tại: {last_price:.2f}, Stoploss: {stop_loss:.2f}."
        ),
        href=f"/stock/{symbol}",
        level="danger",
        created_by="system",
        meta={
            "symbol": symbol,
            "event": "stoploss",
            "stop_loss": stop_loss,
            "last_price": last_price,
        },
    )

def _run_watchlist_payload(user_id: str) -> dict:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(get_dashboard_watchlist(user_id=user_id))

    raise RuntimeError(
        "process_watchlist_notifications_for_user() is sync but was called inside a running event loop"
    )

def process_watchlist_notifications_for_user(user_id: str) -> dict:
    payload = _run_watchlist_payload(user_id)
    items = payload.get("items") or []

    created = 0
    processed = 0

    for item in items:
        symbol = _extract_symbol(item)
        if not symbol:
            continue

        processed += 1

        recommendation = _extract_recommendation(item)
        event_code = _extract_event_code(item)
        event_time = _extract_event_date(item)
        event_fingerprint = _signal_fingerprint(item, symbol)

        is_buy_event = _is_buy_event(item)
        is_sell_event = _is_sell_event(item)

        is_holding = _extract_holding(item)
        last_price = _extract_last_price(item)

        target1 = _safe_float(item.get("target1"))
        target2 = _safe_float(item.get("target2"))
        target3 = _safe_float(item.get("target3"))
        stop_loss = _safe_float(item.get("stop_loss"))

        state = get_watchlist_notification_state(user_id, symbol)

        previous_action = state.get("last_action") if state else None
        previous_signal_time = state.get("last_signal_time") if state else None
        previous_target1 = state.get("last_target1") if state else None
        previous_target2 = state.get("last_target2") if state else None
        previous_target3 = state.get("last_target3") if state else None
        previous_stop_loss = state.get("last_stop_loss") if state else None

        target1_notified = state.get("target1_notified", False) if state else False
        target2_notified = state.get("target2_notified", False) if state else False
        target3_notified = state.get("target3_notified", False) if state else False
        stop_loss_notified = state.get("stop_loss_notified", False) if state else False

        current_action = event_fingerprint or recommendation or _extract_action(item)
        signal_changed = bool(event_fingerprint and event_fingerprint != previous_signal_time)

        if signal_changed or target1 != previous_target1:
            target1_notified = False
        if signal_changed or target2 != previous_target2:
            target2_notified = False
        if signal_changed or target3 != previous_target3:
            target3_notified = False
        if signal_changed or stop_loss != previous_stop_loss:
            stop_loss_notified = False

        if signal_changed and is_buy_event:
            _create_buy_notification(user_id, symbol, event_code)
            created += 1

        if signal_changed and is_sell_event:
            _create_sell_notification(user_id, symbol, event_code, is_holding)
            created += 1

        # Chỉ notify đổi khuyến nghị nếu không phải event BUY/SELL mới,
        # tránh bắn 2 notification cùng lúc cho một tín hiệu.
        if (
            not signal_changed
            and previous_action
            and recommendation
            and previous_action != recommendation
        ):
            _create_action_changed_notification(
                user_id=user_id,
                symbol=symbol,
                previous_action=previous_action,
                current_action=recommendation,
            )
            created += 1

        if last_price is not None:
            if target1 is not None and not target1_notified and last_price >= target1:
                _create_target_notification(user_id, symbol, 1, target1, last_price)
                target1_notified = True
                created += 1

            if target2 is not None and not target2_notified and last_price >= target2:
                _create_target_notification(user_id, symbol, 2, target2, last_price)
                target2_notified = True
                created += 1

            if target3 is not None and not target3_notified and last_price >= target3:
                _create_target_notification(user_id, symbol, 3, target3, last_price)
                target3_notified = True
                created += 1

            if stop_loss is not None and not stop_loss_notified and last_price <= stop_loss:
                _create_stoploss_notification(user_id, symbol, stop_loss, last_price)
                stop_loss_notified = True
                created += 1

        upsert_watchlist_notification_state(
            user_id=user_id,
            symbol=symbol,
            last_action=current_action,
            last_signal_label=event_code,
            last_signal_time=event_fingerprint or event_time,
            last_target1=target1,
            last_target2=target2,
            last_target3=target3,
            last_stop_loss=stop_loss,
            target1_notified=target1_notified,
            target2_notified=target2_notified,
            target3_notified=target3_notified,
            stop_loss_notified=stop_loss_notified,
        )

    return {
        "ok": True,
        "user_id": user_id,
        "processed": processed,
        "created": created,
    }


def process_watchlist_notifications_for_all_users() -> dict:
    user_ids = list_all_watchlist_users()

    total_processed = 0
    total_created = 0
    details: list[dict] = []

    for user_id in user_ids:
        result = process_watchlist_notifications_for_user(user_id)
        details.append(result)
        total_processed += int(result.get("processed", 0))
        total_created += int(result.get("created", 0))

    return {
        "ok": True,
        "users": len(user_ids),
        "processed": total_processed,
        "created": total_created,
        "details": details,
    }