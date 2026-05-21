from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def to_plain_dict(data: Any) -> dict[str, Any]:
    if data is None:
        return {}

    if isinstance(data, dict):
        return dict(data)

    if is_dataclass(data):
        return asdict(data)

    out: dict[str, Any] = {}

    for key in dir(data):
        if key.startswith("_"):
            continue

        try:
            value = getattr(data, key)
        except Exception:
            continue

        if callable(value):
            continue

        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        elif isinstance(value, list):
            out[key] = [
                to_plain_dict(item) if not isinstance(item, (str, int, float, bool)) else item
                for item in value
            ]

    return out


def safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def safe_int(value: Any) -> int | None:
    if value is None:
        return None

    try:
        return int(float(value))
    except Exception:
        return None


def safe_symbol(value: Any) -> str | None:
    symbol = str(value or "").strip().upper()
    return symbol or None

def is_derivative_symbol(symbol: str) -> bool:
    clean = str(symbol or "").strip().upper()

    return (
        clean.startswith("VN30F")
        or clean.startswith("GB05F")
        or clean.startswith("GB10F")
        or clean.startswith("GB20F")
        or clean.startswith("GB30F")
    )


def is_index_symbol(symbol: str) -> bool:
    clean = str(symbol or "").strip().upper()
    return clean in {"VNINDEX", "VN30", "HNX", "UPCOM", "HNXINDEX", "UPCOMINDEX"}


def quantity_multiplier(symbol: str, raw: dict[str, Any] | None = None) -> int:
    clean = str(symbol or "").strip().upper()

    if not clean:
        return 1

    if is_index_symbol(clean) or is_derivative_symbol(clean):
        return 1

    raw = raw or {}

    product_group = str(
        raw.get("productGrpId")
        or raw.get("productGroupId")
        or ""
    ).upper()

    security_group = str(raw.get("securityGroupId") or "").upper()
    instrument_type = str(raw.get("type") or raw.get("instrumentType") or "").upper()

    if "FUT" in product_group or "FUT" in security_group or "FUT" in instrument_type:
        return 1

    return 10


def normalize_quantity(
    value: Any,
    *,
    symbol: str,
    raw: dict[str, Any] | None = None,
) -> int | None:
    quantity = safe_int(value)

    if quantity is None:
        return None

    return quantity * quantity_multiplier(symbol, raw)


def normalize_dnse_time(value: Any) -> str:
    if value is None:
        return now_iso()

    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat(timespec="seconds")

    text = str(value).strip()
    if not text:
        return now_iso()

    # DNSE transactTime ví dụ: "2026-05-13 06:02:35.045"
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
        except Exception:
            pass

    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.isoformat(timespec="seconds")
    except Exception:
        return now_iso()


def normalize_market_index(data: Any) -> dict[str, Any] | None:
    raw = to_plain_dict(data)

    symbol = safe_symbol(raw.get("indexName"))
    if not symbol:
        return None

    price = safe_float(raw.get("valueIndexes"))
    reference_price = safe_float(raw.get("priorValueIndexes"))

    change_value = safe_float(raw.get("changedValue"))
    change_pct = safe_float(raw.get("changedRatio"))

    if price is not None and reference_price not in (None, 0):
        change_value = price - reference_price
        change_pct = change_value / reference_price * 100.0

    return {
        "symbol": symbol,
        "name": symbol,
        "price": price,
        "last_price": price,
        "reference_price": reference_price,
        "change": change_value,
        "change_value": change_value,
        "change_pct": change_pct,
        "open": None,
        "high": safe_float(raw.get("highestValueIndexes")),
        "low": safe_float(raw.get("lowestValueIndexes")),
        "volume": safe_int(raw.get("totalVolumeTraded")),
        "value": safe_float(raw.get("grossTradeAmount")),
        "matched_volume": safe_int(raw.get("contauctAccTrdVol")),
        "matched_value": safe_float(raw.get("contauctAccTrdVal")),
        "putthrough_volume": safe_int(raw.get("blkTrdAccTrdVol")),
        "putthrough_value": safe_float(raw.get("blkTrdAccTrdVal")),
        "advances": safe_int(raw.get("fluctuationUpIssueCount")),
        "declines": safe_int(raw.get("fluctuationDownIssueCount")),
        "unchanged": safe_int(raw.get("fluctuationSteadinessIssueCount")),
        "ceilings": safe_int(raw.get("fluctuationUpperLimitIssueCount")),
        "floors": safe_int(raw.get("fluctuationLowerLimitIssueCount")),
        "market_id": raw.get("marketId"),
        "market_index_class": raw.get("marketIndexClass"),
        "index_type_code": raw.get("indexTypeCode"),
        "trading_session_id": raw.get("tradingSessionId"),
        "snapshot_time": normalize_dnse_time(raw.get("transactTime") or raw.get("receivedAt")),
        "updated_at": now_iso(),
        "source": "dnse_market_index_ws",
    }


def normalize_trade(data: Any) -> dict[str, Any] | None:
    raw = to_plain_dict(data)

    symbol = safe_symbol(raw.get("symbol"))
    if not symbol:
        return None

    price = safe_float(raw.get("price"))
    volume = normalize_quantity(raw.get("totalVolumeTraded"), symbol=symbol, raw=raw)
    last_volume = normalize_quantity(raw.get("quantity"), symbol=symbol, raw=raw)

    return {
        "symbol": symbol,
        "exchange": raw.get("marketId"),
        "board_id": raw.get("boardId"),
        "isin": raw.get("isin"),
        "price": price,
        "last_price": price,
        "last_volume": last_volume,
        "volume": volume,
        "value": safe_float(raw.get("grossTradeAmount")),
        "open": safe_float(raw.get("openPrice")),
        "high": safe_float(raw.get("highestPrice")),
        "low": safe_float(raw.get("lowestPrice")),
        "trading_session_id": raw.get("tradingSessionId"),
        "snapshot_time": normalize_dnse_time(raw.get("time") or raw.get("receivedAt")),
        "updated_at": now_iso(),
        "source": "dnse_trade_ws",
        "quantity_multiplier": quantity_multiplier(symbol, raw),
    }


def _level(
    items: list[Any],
    index: int,
    field: str,
    *,
    symbol: str = "",
    raw: dict[str, Any] | None = None,
) -> float | int | None:
    if len(items) <= index:
        return None

    item = items[index]
    if not isinstance(item, dict):
        item = to_plain_dict(item)

    value = item.get(field)

    if field == "quantity":
        return normalize_quantity(value, symbol=symbol, raw=raw)

    return safe_float(value)

def normalize_quote(data: Any) -> dict[str, Any] | None:
    raw = to_plain_dict(data)

    symbol = safe_symbol(raw.get("symbol"))
    if not symbol:
        return None

    bid = raw.get("bid") if isinstance(raw.get("bid"), list) else []
    offer = raw.get("offer") if isinstance(raw.get("offer"), list) else []

    return {
        "symbol": symbol,
        "exchange": raw.get("marketId"),
        "board_id": raw.get("boardId"),
        "isin": raw.get("isin"),

        "bid_price_1": _level(bid, 0, "price"),
        "bid_volume_1": _level(bid, 0, "quantity", symbol=symbol, raw=raw),
        "bid_vol_1": _level(bid, 0, "quantity", symbol=symbol, raw=raw),
        "bid_price_2": _level(bid, 1, "price"),
        "bid_volume_2": _level(bid, 1, "quantity", symbol=symbol, raw=raw),
        "bid_vol_2": _level(bid, 1, "quantity", symbol=symbol, raw=raw),
        "bid_price_3": _level(bid, 2, "price"),
        "bid_volume_3": _level(bid, 2, "quantity", symbol=symbol, raw=raw),
        "bid_vol_3": _level(bid, 2, "quantity", symbol=symbol, raw=raw),

        "ask_price_1": _level(offer, 0, "price"),
        "ask_volume_1": _level(offer, 0, "quantity", symbol=symbol, raw=raw),
        "ask_vol_1": _level(offer, 0, "quantity", symbol=symbol, raw=raw),
        "ask_price_2": _level(offer, 1, "price"),
        "ask_volume_2": _level(offer, 1, "quantity", symbol=symbol, raw=raw),
        "ask_vol_2": _level(offer, 1, "quantity", symbol=symbol, raw=raw),
        "ask_price_3": _level(offer, 2, "price"),
        "ask_volume_3": _level(offer, 2, "quantity", symbol=symbol, raw=raw),
        "ask_vol_3": _level(offer, 2, "quantity", symbol=symbol, raw=raw),

        "total_bid_volume": normalize_quantity(
            raw.get("totalBidQtty"),
            symbol=symbol,
            raw=raw,
        ),
        "total_ask_volume": normalize_quantity(
            raw.get("totalOfferQtty"),
            symbol=symbol,
            raw=raw,
        ),
        "snapshot_time": normalize_dnse_time(raw.get("time") or raw.get("receivedAt")),
        "updated_at": now_iso(),
        "source_orderbook": "dnse_quote_ws",
        "quantity_multiplier": quantity_multiplier(symbol, raw),
    }


def normalize_ohlc(data: Any) -> dict[str, Any] | None:
    raw = to_plain_dict(data)

    symbol = safe_symbol(raw.get("symbol"))
    resolution = str(raw.get("resolution") or "").strip()

    if not symbol or not resolution:
        return None

    candle_time = safe_int(raw.get("time"))
    last_updated = safe_int(raw.get("lastUpdated"))

    return {
        "symbol": symbol,
        "resolution": resolution,
        "type": raw.get("type"),
        "time": candle_time,
        "open": safe_float(raw.get("open")),
        "high": safe_float(raw.get("high")),
        "low": safe_float(raw.get("low")),
        "close": safe_float(raw.get("close")),
        "volume": safe_int(raw.get("volume")),
        "last_updated": last_updated,
        "snapshot_time": normalize_dnse_time(last_updated or raw.get("receivedAt") or candle_time),
        "updated_at": now_iso(),
        "source": "dnse_ohlc_ws",
    }


def merge_keep_new(existing: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = dict(existing)

    for key, value in patch.items():
        if value is not None:
            merged[key] = value
        elif key not in merged:
            merged[key] = value

    return merged
