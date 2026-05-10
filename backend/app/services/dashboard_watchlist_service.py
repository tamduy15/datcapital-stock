from __future__ import annotations

from typing import Any

from app.db.repos.live_quote_repo import get_many_live_quotes
from app.db.repos.watchlist_postgres_repo import list_watchlist_symbols
from app.db.repos.company_master_repo import get_many_company_master
from app.db.repos.live_signal_repo import get_many_live_signals

def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}

    return bool(value)


def _first_present(payload: dict[str, Any] | None, *keys: str) -> Any:
    if not isinstance(payload, dict):
        return None

    for key in keys:
        if key in payload and payload.get(key) is not None:
            return payload.get(key)

    return None


def _normalize_price(value: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None

    # Vnstock/stream có thể trả 73000, UI dùng 73.0
    if abs(number) >= 1000:
        return number / 1000.0

    return number


def _round_price(value: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None
    return round(number, 2)


def _round_pct(value: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None
    return round(number, 2)

def _apply_signal_overlay(item: dict, signal_payload: dict | None) -> dict:
    if not isinstance(signal_payload, dict) or not signal_payload:
        return item

    signal = _safe_text(_first_present(signal_payload, "signal"))
    signal_code = _safe_text(
        _first_present(signal_payload, "signal_code", "last_signal_code")
    )
    signal_side = _safe_text(_first_present(signal_payload, "signal_side", "side"))
    action = _safe_text(_first_present(signal_payload, "action"))
    candle_state = _safe_text(_first_present(signal_payload, "candle_state"))

    if signal in {"BUY", "HOLD", "SELL"}:
        item["signal"] = signal

    if signal_code:
        item["signal_code"] = signal_code

    if signal_side:
        item["signal_side"] = signal_side

    if action:
        item["action"] = action

    if candle_state:
        item["candle_state"] = candle_state

    if "holding" in signal_payload:
        item["holding"] = _safe_bool(signal_payload.get("holding"))

    entry_price = _safe_float(_first_present(signal_payload, "entry_price"))
    target = _safe_float(_first_present(signal_payload, "target", "target1"))
    stoploss = _safe_float(_first_present(signal_payload, "stoploss", "stop_loss"))

    if entry_price is not None:
        item["entry_price"] = _round_price(entry_price)

    if target is not None:
        item["target"] = _round_price(target)

    if stoploss is not None:
        item["stoploss"] = _round_price(stoploss)

    return item

def _build_empty_item(symbol: str) -> dict:
    return {
        "symbol": symbol,
        "company_name": None,
        "industry": None,
        "exchange": None,

        "price": None,
        "change_value": None,
        "change_pct": None,
        "volume": None,

        "signal": "HOLD",
        "action": None,
        "target": None,
        "stoploss": None,
        "entry_price": None,
        "holding": False,
        "candle_state": None,
        "signal_code": None,
        "signal_side": None,

        "snapshot_time": None,
    }


def _apply_live_overlay(item: dict, live: dict | None) -> dict:
    if not isinstance(live, dict) or not live:
        return item

    price_raw = _first_present(
        live,
        "price",
        "last_price",
        "lastPrice",
        "close_price",
        "close",
        "match_price",
        "matchedPrice",
    )

    ref_raw = _first_present(
        live,
        "reference_price",
        "ref_price",
        "refPrice",
        "basicPrice",
    )

    price = _normalize_price(price_raw)
    ref_price = _normalize_price(ref_raw)

    if price is not None:
        item["price"] = _round_price(price)

    change_value_raw = _first_present(
        live,
        "change_value",
        "change",
        "price_change",
        "priceChange",
    )

    change_pct_raw = _first_present(
        live,
        "change_pct",
        "changePercent",
        "change_percent",
        "price_change_pct",
        "pct_change",
    )

    change_value = _safe_float(change_value_raw)
    change_pct = _safe_float(change_pct_raw)

    if change_value is None and price is not None and ref_price not in (None, 0):
        change_value = price - ref_price

    if change_pct is None and change_value is not None and ref_price not in (None, 0):
        change_pct = change_value / ref_price * 100.0

    if change_value is not None:
        item["change_value"] = _round_price(change_value)

    if change_pct is not None:
        item["change_pct"] = _round_pct(change_pct)

    volume = _safe_float(
        _first_present(
            live,
            "volume",
            "total_volume",
            "totalVolume",
            "match_volume",
            "matchedVolume",
            "trading_volume",
        )
    )
    if volume is not None:
        item["volume"] = volume

    exchange = _safe_text(_first_present(live, "exchange", "floor", "market"))
    if exchange:
        item["exchange"] = exchange

    signal = _safe_text(_first_present(live, "signal"))
    signal_code = _safe_text(_first_present(live, "signal_code", "last_signal_code"))
    signal_side = _safe_text(_first_present(live, "signal_side", "side"))
    action = _safe_text(_first_present(live, "action"))
    candle_state = _safe_text(_first_present(live, "candle_state"))

    if signal in {"BUY", "HOLD", "SELL"}:
        item["signal"] = signal

    if signal_code:
        item["signal_code"] = signal_code

    if signal_side:
        item["signal_side"] = signal_side

    if action:
        item["action"] = action

    if candle_state:
        item["candle_state"] = candle_state

    if "holding" in live:
        item["holding"] = _safe_bool(live.get("holding"))

    entry_price = _normalize_price(_first_present(live, "entry_price"))
    target = _normalize_price(_first_present(live, "target", "target1"))
    stoploss = _normalize_price(_first_present(live, "stoploss", "stop_loss"))

    if entry_price is not None:
        item["entry_price"] = _round_price(entry_price)

    if target is not None:
        item["target"] = _round_price(target)

    if stoploss is not None:
        item["stoploss"] = _round_price(stoploss)

    snapshot_time = _safe_text(
        _first_present(
            live,
            "snapshot_time",
            "last_updated",
            "updated_at",
            "time",
            "tradingDate",
        )
    )
    if snapshot_time:
        item["snapshot_time"] = snapshot_time

    return item


def _normalize_status_signal(item: dict) -> dict:
    # Badge 1 là trạng thái hiện tại. Nếu đang nắm giữ thì hiển thị HOLD.
    if _safe_bool(item.get("holding")):
        item["signal"] = "HOLD"
        return item

    signal = _safe_text(item.get("signal"))
    signal_side = _safe_text(item.get("signal_side"))
    signal_code = _safe_text(item.get("signal_code"))

    if signal in {"BUY", "HOLD", "SELL"}:
        return item

    if signal_side in {"BUY", "SELL"}:
        item["signal"] = signal_side
        return item

    if signal_code:
        upper = signal_code.upper()
        if upper.startswith("BUY"):
            item["signal"] = "BUY"
            return item
        if upper.startswith("SELL"):
            item["signal"] = "SELL"
            return item

    item["signal"] = "HOLD"
    return item


async def get_dashboard_watchlist(
    user_id: str,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict:
    symbols = await list_watchlist_symbols(user_id)

    cleaned_symbols: list[str] = []
    for symbol in symbols:
        clean = str(symbol or "").upper().strip()
        if clean and clean not in cleaned_symbols:
            cleaned_symbols.append(clean)

    if not cleaned_symbols:
        return {
            "user_id": user_id,
            "summary": {
                "total": 0,
                "buy": 0,
                "hold": 0,
                "sell": 0,
                "failed": 0,
            },
            "items": [],
            "errors": [],
        }

    try:
        live_map = get_many_live_quotes(cleaned_symbols)
    except Exception as exc:
        print(f"[dashboard watchlist] live quote read failed: {exc}")
        live_map = {}

    try:
        signal_map = get_many_live_signals(
            cleaned_symbols,
            mode=mode,
            timeframe=timeframe,
        )
    except Exception as exc:
        print(f"[dashboard watchlist] live signal read failed: {exc}")
        signal_map = {}

    try:
        company_map = await get_many_company_master(cleaned_symbols)
    except Exception as exc:
        print(f"[dashboard watchlist] company master read failed: {exc}")
        company_map = {}
        
    items: list[dict] = []
    signal_counts = {"BUY": 0, "HOLD": 0, "SELL": 0}
    errors: list[dict] = []

    for symbol in cleaned_symbols:
        try:
            item = _build_empty_item(symbol)

            company = company_map.get(symbol) or {}
            item["company_name"] = company.get("company_name")
            item["industry"] = company.get("industry")
            item["exchange"] = company.get("exchange")

            item = _apply_live_overlay(item, live_map.get(symbol))
            item = _apply_signal_overlay(item, signal_map.get(symbol))
            item = _normalize_status_signal(item)

            items.append(item)

            signal = item.get("signal")
            if signal in signal_counts:
                signal_counts[signal] += 1

        except Exception as exc:
            print(f"[dashboard watchlist] failed symbol={symbol}: {exc}")
            errors.append({"symbol": symbol, "error": str(exc)})

    return {
        "user_id": user_id,
        "summary": {
            "total": len(items),
            "buy": signal_counts["BUY"],
            "hold": signal_counts["HOLD"],
            "sell": signal_counts["SELL"],
            "failed": len(errors),
        },
        "items": items,
        "errors": errors,
    }