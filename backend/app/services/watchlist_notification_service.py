from __future__ import annotations

from typing import Any

from app.db.repos.watchlist_notification_state_repo import (
    get_watchlist_notification_state,
    list_all_watchlist_users,
    upsert_watchlist_notification_state,
)
from app.db.repos.watchlist_runtime_repo import (
    list_watchlist_signal_runtime_for_user,
)
from app.services.notification_service import create_notification


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _upper(value: Any) -> str | None:
    text = _safe_text(value)
    return text.upper() if text else None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None

def _format_price(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _format_pct(value: float | None) -> str:
    if value is None:
        return "--"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"


def _safe_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "t"}

    return bool(value)


def _extract_symbol(item: dict[str, Any]) -> str | None:
    return _upper(item.get("symbol"))


def _extract_status(item: dict[str, Any]) -> str | None:
    return _upper(
        item.get("system_signal_status")
        or item.get("signal_status")
        or item.get("system_signal")
        or item.get("signal")
    )


def _extract_event_side(item: dict) -> str | None:
    # Chỉ event_signal_side mới được coi là event phát sinh hôm nay.
    # Không fallback sang signal_side/latest_signal_side để tránh bắn lại snapshot cũ.
    return _upper(item.get("event_signal_side"))


def _extract_event_code(item: dict) -> str | None:
    return _safe_text(item.get("event_signal_code"))


def _extract_event_date(item: dict) -> str | None:
    return _safe_text(item.get("event_signal_date"))


def _extract_recommendation(item: dict[str, Any]) -> str | None:
    return _safe_text(item.get("recommendation") or item.get("action"))


def _extract_last_price(item: dict[str, Any]) -> float | None:
    for key in ["last_price", "price"]:
        value = _safe_float(item.get(key))
        if value is not None:
            return value
    return None


def _extract_holding(item: dict[str, Any]) -> bool:
    return _safe_bool(item.get("holding"))


def _is_live_signal(item: dict[str, Any]) -> bool:
    source = str(item.get("signal_source") or "").strip().lower()

    if source.startswith("seed_"):
        return False

    if "snapshot" in source and not source.startswith("datcap_realtime"):
        return False

    if source.startswith("datcap_realtime"):
        return True

    return _safe_bool(item.get("signal_is_live"))


def _is_buy_event(item: dict) -> bool:
    side = _extract_event_side(item)
    code = _upper(_extract_event_code(item))

    return bool(side == "BUY" and code and code.startswith("BUY"))


def _is_sell_event(item: dict) -> bool:
    side = _extract_event_side(item)
    code = _upper(_extract_event_code(item))

    return bool(side == "SELL" and code and code.startswith("SELL"))


def _signal_fingerprint(item: dict[str, Any], symbol: str) -> str | None:
    side = _extract_event_side(item)
    code = _extract_event_code(item)
    event_date = _extract_event_date(item)

    if not side or not code or not event_date:
        return None

    return f"{symbol}|{event_date}|{side}|{code}"


def _create_buy_notification(
    user_id: str,
    symbol: str,
    signal_label: str | None,
    *,
    price: float | None = None,
    change_pct: float | None = None,
    target1: float | None = None,
    stop_loss: float | None = None,
) -> None:
    lines = [
        f"{symbol} xuất hiện tín hiệu MUA"
        + (f" ({signal_label})" if signal_label else "")
        + "."
    ]

    if price is not None or change_pct is not None:
        lines.append(f"Giá hiện tại: {_format_price(price)} · {_format_pct(change_pct)}")

    if target1 is not None or stop_loss is not None:
        lines.append(
            f"Target gần: {_format_price(target1)} · Stoploss: {_format_price(stop_loss)}"
        )

    create_notification(
        user_id=user_id,
        type="watchlist_signal",
        title=f"{symbol}: Tín hiệu MUA" + (f" {signal_label}" if signal_label else ""),
        message="\n".join(lines),
        href=f"/stock/{symbol}",
        level="success",
        created_by="system",
        meta={
            "symbol": symbol,
            "event": "buy",
            "signal_label": signal_label,
            "price": price,
            "change_pct": change_pct,
            "target1": target1,
            "stop_loss": stop_loss,
        },
    )

def _create_sell_notification(
    user_id: str,
    symbol: str,
    signal_label: str | None,
    is_holding: bool,
    *,
    price: float | None = None,
    change_pct: float | None = None,
    stop_loss: float | None = None,
) -> None:
    lines = [
        f"{symbol} xuất hiện tín hiệu BÁN"
        + (f" ({signal_label})" if signal_label else "")
        + "."
    ]

    if is_holding:
        lines.append("Mã đang ở trạng thái nắm giữ, cần ưu tiên quản trị vị thế.")

    if price is not None or change_pct is not None:
        lines.append(f"Giá hiện tại: {_format_price(price)} · {_format_pct(change_pct)}")

    if stop_loss is not None:
        lines.append(f"Stoploss tham chiếu: {_format_price(stop_loss)}")

    create_notification(
        user_id=user_id,
        type="watchlist_signal",
        title=f"{symbol}: Tín hiệu BÁN" + (f" {signal_label}" if signal_label else ""),
        message="\n".join(lines),
        href=f"/stock/{symbol}",
        level="danger" if is_holding else "warning",
        created_by="system",
        meta={
            "symbol": symbol,
            "event": "sell",
            "signal_label": signal_label,
            "is_holding": is_holding,
            "price": price,
            "change_pct": change_pct,
            "stop_loss": stop_loss,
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
        title=f"{symbol}: Chạm Target {target_no}",
        message=(
            f"{symbol} đã chạm Target {target_no}. "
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
        title=f"{symbol}: Thủng Stoploss",
        message=(
            f"{symbol} đã thủng stoploss. "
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


def process_watchlist_notifications_for_user(user_id: str) -> dict:
    items = list_watchlist_signal_runtime_for_user(user_id)

    created = 0
    processed = 0

    for item in items:
        symbol = _extract_symbol(item)
        if not symbol:
            continue

        processed += 1

        # Chỉ bắn tín hiệu BUY/SELL khi đây là live/runtime thật.
        # Snapshot seed chỉ dùng để target/stoploss, không dùng để bắn event mới.
        is_live_signal = _is_live_signal(item)

        event_code = _extract_event_code(item)
        event_fingerprint = _signal_fingerprint(item, symbol)
        recommendation = _extract_recommendation(item)

        is_buy_event = is_live_signal and _is_buy_event(item)
        is_sell_event = is_live_signal and _is_sell_event(item)

        is_holding = _extract_holding(item)
        last_price = _extract_last_price(item)
        change_pct = _safe_float(item.get("change_pct"))

        target1 = _safe_float(item.get("target1"))
        target2 = _safe_float(item.get("target2"))
        target3 = _safe_float(item.get("target3"))
        target4 = _safe_float(item.get("target4"))

        stop_loss = _safe_float(item.get("stop_loss"))
        if stop_loss is None:
            stop_loss = _safe_float(item.get("stoploss"))

        state = get_watchlist_notification_state(user_id, symbol)

        previous_action = state.get("last_action") if state else None
        previous_signal_time = state.get("last_signal_time") if state else None
        previous_target1 = state.get("last_target1") if state else None
        previous_target2 = state.get("last_target2") if state else None
        previous_target3 = state.get("last_target3") if state else None
        previous_target4 = state.get("last_target4") if state else None
        previous_stop_loss = state.get("last_stop_loss") if state else None

        target1_notified = state.get("target1_notified", False) if state else False
        target2_notified = state.get("target2_notified", False) if state else False
        target3_notified = state.get("target3_notified", False) if state else False
        target4_notified = state.get("target4_notified", False) if state else False
        stop_loss_notified = state.get("stop_loss_notified", False) if state else False
        
        signal_changed = bool(
            event_fingerprint
            and event_fingerprint != previous_signal_time
        )

        if signal_changed or target1 != previous_target1:
            target1_notified = False

        if signal_changed or target2 != previous_target2:
            target2_notified = False

        if signal_changed or target3 != previous_target3:
            target3_notified = False

        if signal_changed or stop_loss != previous_stop_loss:
            stop_loss_notified = False

        if signal_changed and is_buy_event:
            _create_buy_notification(
                user_id,
                symbol,
                event_code,
                price=last_price,
                change_pct=change_pct,
                target1=target1,
                stop_loss=stop_loss,
            )
            created += 1

        if signal_changed and is_sell_event:
            _create_sell_notification(
                user_id,
                symbol,
                event_code,
                is_holding,
                price=last_price,
                change_pct=change_pct,
                stop_loss=stop_loss,
            )
            created += 1

        # Không spam đổi khuyến nghị trong cùng tick tín hiệu.
        # Không bắn notification "khuyến nghị thay đổi" ở giai đoạn này.
        # Lý do: state cũ có thể đang lưu fingerprint trong last_action,
        # gây spam mỗi vòng worker. Chỉ bắn BUY/SELL event, target và stoploss.

        if last_price is not None:
            reached_targets: list[tuple[int, float]] = []

            if target1 is not None and not target1_notified and last_price >= target1:
                reached_targets.append((1, target1))

            if target2 is not None and not target2_notified and last_price >= target2:
                reached_targets.append((2, target2))

            if target3 is not None and not target3_notified and last_price >= target3:
                reached_targets.append((3, target3))

            if target4 is not None and not target4_notified and last_price >= target4:
                reached_targets.append((4, target4))

            if reached_targets:
                target_no, target_price = reached_targets[-1]
                _create_target_notification(user_id, symbol, target_no, target_price, last_price)
                created += 1

                if target_no >= 1:
                    target1_notified = True
                if target_no >= 2:
                    target2_notified = True
                if target_no >= 3:
                    target3_notified = True
                if target_no >= 4:
                    target4_notified = True

            if stop_loss is not None and not stop_loss_notified and last_price <= stop_loss:
                _create_stoploss_notification(user_id, symbol, stop_loss, last_price)
                stop_loss_notified = True
                created += 1

            if stop_loss is not None and not stop_loss_notified and last_price <= stop_loss:
                _create_stoploss_notification(user_id, symbol, stop_loss, last_price)
                stop_loss_notified = True
                created += 1

        # last_action dùng recommendation nếu có, để chống spam action changed.
        # last_signal_time dùng fingerprint để chống spam BUY/SELL event.
        upsert_watchlist_notification_state(
            user_id=user_id,
            symbol=symbol,
            last_action=recommendation or previous_action,
            last_signal_label=event_code,
            last_signal_time=event_fingerprint or previous_signal_time,
            last_target1=target1,
            last_target2=target2,
            last_target3=target3,
            last_stop_loss=stop_loss,
            target1_notified=target1_notified,
            target2_notified=target2_notified,
            target3_notified=target3_notified,
            last_target4=target4,
            target4_notified=target4_notified,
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