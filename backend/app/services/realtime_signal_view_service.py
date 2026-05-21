from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.repos.live_signal_repo import get_live_signal, get_many_live_signals
from app.db.repos.signal_runtime_repo import get_signal_runtime, get_many_signal_runtime


REALTIME_SIGNAL_MODE = "mid"
REALTIME_SIGNAL_TIMEFRAME = "D"


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    if number != number:
        return None

    return number


def _safe_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "t"}

    return bool(value)

def _is_live_signal_payload(payload: dict[str, Any]) -> bool:
    source = str(payload.get("source") or "").strip().lower()

    if not source:
        return False

    if source.startswith("seed_"):
        return False

    if source in {
        "screener_snapshot_latest",
        "signal_snapshot_latest",
        "vnstock_snapshot",
    }:
        return False

    if "snapshot" in source and not source.startswith("datcap_realtime"):
        return False

    if source.startswith("datcap_realtime"):
        return True

    if source.startswith("dnse_"):
        return True

    return bool(payload.get("is_live"))


def _upper(value: Any) -> str | None:
    text = _safe_text(value)
    return text.upper() if text else None


def _normalize_side(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None

    upper = text.upper()

    if upper.startswith("BUY") or upper in {"MUA", "MUA MỚI"}:
        return "BUY"

    if upper.startswith("SELL") or upper in {"BAN", "BÁN"}:
        return "SELL"

    return None


def _is_buy_code(value: Any) -> bool:
    text = _upper(value)
    return bool(text and text.startswith("BUY"))


def _is_sell_code(value: Any) -> bool:
    text = _upper(value)
    return bool(text and text.startswith("SELL"))


def _is_today(value: Any) -> bool:
    text = _safe_text(value)
    if not text:
        return False

    today = datetime.now(timezone.utc).date().isoformat()
    return text[:10] == today


def _is_green_candle(payload: dict[str, Any]) -> bool:
    state = _upper(
        payload.get("candle_state")
        or payload.get("system_state")
        or payload.get("candle_color")
    )

    if state:
        if any(token in state for token in ["RED", "ĐỎ", "DO", "BEAR", "SELL"]):
            return False

        if any(token in state for token in ["GREEN", "XANH", "BUY_HOLD", "HOLD", "BULL", "BUY"]):
            return True

    return _safe_bool(payload.get("holding"))


def _recommendation_for_status(status: str, event_code: str | None) -> str:
    code = _upper(event_code)

    if status == "MUA":
        if code in {"BUY1", "BUY 1"}:
            return "Có thể mua thăm dò"
        if code in {"BUY2", "BUY 2"}:
            return "Có thể mua"
        if code in {"BUY3", "BUY 3"}:
            return "Có thể mua khi xác nhận"
        return "Có thể mua"

    if status == "BÁN":
        return "Có thể bán / thoát vị thế"

    if status == "NẮM GIỮ":
        return "Tiếp tục nắm giữ"

    return "Tiếp tục theo dõi"


def resolve_system_signal(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Chuẩn hệ thống:

    MUA:
      hôm nay có event BUY và có entry_price.

    BÁN:
      hôm nay có event SELL.

    NẮM GIỮ:
      không có BUY/SELL hôm nay, nhưng nến hệ thống xanh.

    THEO DÕI:
      không có BUY/SELL hôm nay, nến hệ thống đỏ.
    """
    event_code = _safe_text(
        payload.get("event_signal_code")
        or payload.get("today_signal_code")
    )

    event_side = _normalize_side(
        payload.get("event_signal_side")
        or payload.get("today_signal_side")
    )

    event_date = _safe_text(payload.get("event_signal_date"))

    latest_code = _safe_text(
        payload.get("latest_signal_code")
        or payload.get("last_signal_code")
        or payload.get("signal_code")
        or payload.get("last_signal_label")
    )

    latest_side = _normalize_side(
        payload.get("latest_signal_side")
        or payload.get("last_signal_side")
        or payload.get("signal_side")
    )

    latest_time = _safe_text(
        payload.get("latest_signal_time")
        or payload.get("last_signal_time")
        or payload.get("signal_date")
    )

    entry_price = _safe_float(payload.get("entry_price"))

    has_today_buy = (
        _is_today(event_date)
        and (event_side == "BUY" or _is_buy_code(event_code))
        and entry_price is not None
    )

    has_today_sell = (
        _is_today(event_date)
        and (event_side == "SELL" or _is_sell_code(event_code))
    )

    green = _is_green_candle(payload)

    if has_today_buy:
        status = "MUA"
        label = "Mua"
        side = "BUY"
    elif has_today_sell:
        status = "BÁN"
        label = "Bán"
        side = "SELL"
    elif green:
        status = "NẮM GIỮ"
        label = "Nắm giữ"
        side = None
    else:
        status = "THEO DÕI"
        label = "Theo dõi"
        side = None

    recommendation = _recommendation_for_status(status, event_code)

    return {
        "system_signal": status,
        "system_signal_label": label,
        "system_signal_status": status,

        # Field cũ cho frontend hiện tại.
        "signal": label,
        "signal_status": status,
        "signal_side": side,

        # Event hôm nay.
        "event_signal_code": event_code,
        "event_signal_side": event_side,
        "event_signal_date": event_date,

        # Tín hiệu gần nhất.
        "latest_signal_code": latest_code,
        "latest_signal_side": latest_side,
        "latest_signal_time": latest_time,

        # Field cũ: signal_code bây giờ là tín hiệu gần nhất.
        "signal_code": latest_code,
        "last_signal_code": latest_code,
        "last_signal_side": latest_side,
        "last_signal_time": latest_time,

        "recommendation": recommendation,
        "action": recommendation,
        "candle_is_green": green,
    }


def build_realtime_signal_view(
    symbol: str,
    payload: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not payload:
        return None

    clean_symbol = str(symbol or payload.get("symbol") or "").strip().upper()
    if not clean_symbol:
        return None

    resolved = resolve_system_signal(payload)

    updated_at = (
        _safe_text(payload.get("updated_at"))
        or _safe_text(payload.get("signal_snapshot_time"))
        or _safe_text(payload.get("snapshot_time"))
    )

    signal_date = (
        _safe_text(payload.get("signal_date"))
        or _safe_text(resolved.get("event_signal_date"))
        or _safe_text(resolved.get("latest_signal_time"))
    )

    return {
        "symbol": clean_symbol,
        "mode": REALTIME_SIGNAL_MODE,
        "timeframe": REALTIME_SIGNAL_TIMEFRAME,

        **resolved,

        "label": resolved.get("system_signal_label"),
        "status": resolved.get("system_signal_status"),
        "side": resolved.get("signal_side"),

        "price": _safe_float(payload.get("price") or payload.get("last_price")),
        "last_price": _safe_float(payload.get("last_price") or payload.get("price")),
        "reference_price": _safe_float(payload.get("reference_price")),
        "change": _safe_float(payload.get("change") or payload.get("change_value")),
        "change_value": _safe_float(payload.get("change_value") or payload.get("change")),
        "change_pct": _safe_float(payload.get("change_pct")),
        "volume": _safe_float(payload.get("volume") or payload.get("total_volume")),

        "entry_price": _safe_float(payload.get("entry_price")),
        "target1": _safe_float(payload.get("target1") or payload.get("target")),
        "target2": _safe_float(payload.get("target2")),
        "target3": _safe_float(payload.get("target3")),
        "target4": _safe_float(payload.get("target4")),
        "stop_loss": _safe_float(payload.get("stop_loss") or payload.get("stoploss")),

        "holding": _safe_bool(payload.get("holding")),
        "candle_state": _safe_text(payload.get("candle_state")),

        "signal_date": signal_date,
        "signal_snapshot_time": _safe_text(payload.get("signal_snapshot_time")) or updated_at,
        "updated_at": updated_at,
        "is_today": _is_today(signal_date),
        "is_realtime": _is_live_signal_payload(payload),
        "signal_is_live": _is_live_signal_payload(payload),
        "signal_is_fallback": not _is_live_signal_payload(payload),
        "is_provisional": _safe_bool(payload.get("is_provisional")),
        "source": _safe_text(payload.get("source")) or "signal_runtime_latest",
    }


def get_realtime_signal_view(symbol: str) -> dict[str, Any] | None:
    clean_symbol = str(symbol or "").strip().upper()
    if not clean_symbol:
        return None

    # 1. Ưu tiên Redis hot state trong phiên.
    payload = get_live_signal(
        clean_symbol,
        mode=REALTIME_SIGNAL_MODE,
        timeframe=REALTIME_SIGNAL_TIMEFRAME,
    )

    if payload:
        return build_realtime_signal_view(clean_symbol, payload)

    # 2. Fallback DB runtime current/latest.
    runtime_payload = get_signal_runtime(
        clean_symbol,
        mode=REALTIME_SIGNAL_MODE,
        timeframe=REALTIME_SIGNAL_TIMEFRAME,
    )

    return build_realtime_signal_view(clean_symbol, runtime_payload)


def get_many_realtime_signal_views(symbols: list[str]) -> dict[str, dict[str, Any]]:
    clean_symbols: list[str] = []
    seen: set[str] = set()

    for raw in symbols:
        symbol = str(raw or "").strip().upper()
        if not symbol or symbol in seen:
            continue

        seen.add(symbol)
        clean_symbols.append(symbol)

    if not clean_symbols:
        return {}

    # 1. Redis hot state.
    redis_payloads = get_many_live_signals(
        clean_symbols,
        mode=REALTIME_SIGNAL_MODE,
        timeframe=REALTIME_SIGNAL_TIMEFRAME,
    )

    out: dict[str, dict[str, Any]] = {}
    missing: list[str] = []

    for symbol in clean_symbols:
        payload = redis_payloads.get(symbol)
        if payload:
            view = build_realtime_signal_view(symbol, payload)
            if view:
                out[symbol] = view
                continue

        missing.append(symbol)

    # 2. DB runtime fallback.
    if missing:
        runtime_payloads = get_many_signal_runtime(
            missing,
            mode=REALTIME_SIGNAL_MODE,
            timeframe=REALTIME_SIGNAL_TIMEFRAME,
        )

        for symbol in missing:
            view = build_realtime_signal_view(symbol, runtime_payloads.get(symbol))
            if view:
                out[symbol] = view

    return out


def apply_realtime_signal_view_to_item(
    item: dict[str, Any],
    signal_view: dict[str, Any] | None,
) -> dict[str, Any]:
    if not signal_view:
        return item

    next_item = dict(item)

    for key in [
        "signal",
        "signal_status",
        "signal_code",
        "signal_side",
        "system_signal",
        "system_signal_label",
        "system_signal_status",
        "event_signal_code",
        "event_signal_side",
        "event_signal_date",
        "latest_signal_code",
        "latest_signal_side",
        "latest_signal_time",
        "recommendation",
        "action",
        "entry_price",
        "target1",
        "target2",
        "target3",
        "target4",
        "stop_loss",
        "price",
        "last_price",
        "reference_price",
        "change",
        "change_value",
        "change_pct",
        "volume",
    ]:
        value = signal_view.get(key)
        if value is not None:
            next_item[key] = value

    if signal_view.get("target1") is not None:
        next_item["target"] = signal_view.get("target1")

    if signal_view.get("stop_loss") is not None:
        next_item["stoploss"] = signal_view.get("stop_loss")

    if "holding" in signal_view:
        next_item["holding"] = bool(signal_view.get("holding"))

    next_item["realtime_signal"] = signal_view.get("signal")
    next_item["realtime_signal_status"] = signal_view.get("signal_status")
    next_item["realtime_signal_side"] = signal_view.get("signal_side")
    next_item["realtime_signal_code"] = signal_view.get("signal_code")
    next_item["realtime_signal_date"] = signal_view.get("signal_date")
    next_item["realtime_signal_updated_at"] = signal_view.get("updated_at")
    next_item["realtime_signal_is_today"] = bool(signal_view.get("is_today"))
    next_item["realtime_signal_is_provisional"] = bool(signal_view.get("is_provisional"))
    next_item["realtime_signal_source"] = signal_view.get("source")
    next_item["signal_is_live"] = bool(signal_view.get("signal_is_live"))
    next_item["signal_is_fallback"] = bool(signal_view.get("signal_is_fallback"))
    next_item["signal_source"] = signal_view.get("source")
    return next_item


def apply_realtime_signal_views_to_items(
    items: list[dict[str, Any]],
    *,
    symbol_key: str = "symbol",
) -> list[dict[str, Any]]:
    symbols = [
        str(item.get(symbol_key) or "").strip().upper()
        for item in items
        if item.get(symbol_key)
    ]

    signal_map = get_many_realtime_signal_views(symbols)

    output: list[dict[str, Any]] = []

    for item in items:
        symbol = str(item.get(symbol_key) or "").strip().upper()
        output.append(
            apply_realtime_signal_view_to_item(
                item,
                signal_map.get(symbol),
            )
        )

    return output