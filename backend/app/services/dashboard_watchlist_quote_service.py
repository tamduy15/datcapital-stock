from __future__ import annotations
import time
from app.services.stock_analysis_service import build_signal_narrative

import math
from typing import Any

from vnstock_data import Market

from app.db.repos.watchlist_repo import list_watchlist_symbols


DEFAULT_SYMBOLS = ["FPT", "HPG", "SSI", "VIX"]
_SIGNAL_CACHE_TTL_SECONDS = 300
_SIGNAL_CACHE: dict[str, tuple[float, dict]] = {}

def _is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(math.isnan(value))
    except Exception:
        return False


def _safe_text(value: Any) -> str | None:
    if _is_nullish(value):
        return None

    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if _is_nullish(value):
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    if _is_nullish(value):
        return None

    try:
        return int(float(value))
    except Exception:
        return None


def _pick(row: dict, names: list[str]) -> Any:
    for name in names:
        if name in row and not _is_nullish(row.get(name)):
            return row.get(name)
    return None


def _normalize_symbol(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None
    return text.upper()


def _normalize_vietnam_price(value: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None

    if abs(number) >= 1000:
        return number / 1000

    return number


def _df_to_records(df: Any) -> list[dict]:
    if df is None or getattr(df, "empty", False):
        return []

    return df.to_dict("records")


def _quote_rows(symbols: list[str]) -> list[dict]:
    if not symbols:
        return []

    cleaned = []
    for symbol in symbols:
        clean = str(symbol or "").strip().upper()
        if clean and clean not in cleaned:
            cleaned.append(clean)

    if not cleaned:
        return []

    mkt = Market()
    rows: list[dict] = []

    # Gọi theo batch nhỏ để một mã lỗi không làm hỏng cả watchlist.
    batch_size = 10

    for start in range(0, len(cleaned), batch_size):
        batch = cleaned[start : start + batch_size]

        try:
            df = mkt.quote(batch)
            rows.extend(_df_to_records(df))
            continue
        except Exception as exc:
            print(f"[dashboard_watchlist_quote] quote batch failed {batch}: {exc}")

        # Fallback: batch lỗi thì gọi từng mã.
        for symbol in batch:
            try:
                df = mkt.quote([symbol])
                rows.extend(_df_to_records(df))
            except Exception as exc:
                print(f"[dashboard_watchlist_quote] quote symbol failed {symbol}: {exc}")

    return rows


def _build_fallback_item(symbol: str) -> dict:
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
        "signal_code": None,
        "signal_side": None,
        "action": "Theo dõi, chờ tín hiệu hệ thống",
        "target": None,
        "stoploss": None,
        "entry_price": None,
        "holding": False,
        "candle_state": None,
        "reference_price": None,
        "open": None,
        "high": None,
        "low": None,
        "last_updated": None,
        "foreign_buy_volume": None,
        "foreign_sell_volume": None,
    }


def _row_to_item(row: dict, fallback_symbol: str | None = None) -> dict:
    symbol = _normalize_symbol(
        _pick(row, ["symbol", "ticker", "code", "stock_code", "stockCode"])
    ) or fallback_symbol

    close_price_raw = _pick(
        row,
        [
            "close_price",
            "last_price",
            "lastPrice",
            "match_price",
            "matchPrice",
            "price",
            "close",
            "matchedPrice",
        ],
    )

    reference_price_raw = _pick(
        row,
        [
            "reference_price",
            "ref_price",
            "refPrice",
            "basicPrice",
            "priorClosePrice",
        ],
    )

    open_price_raw = _pick(row, ["open_price", "open"])
    high_price_raw = _pick(row, ["high_price", "high"])
    low_price_raw = _pick(row, ["low_price", "low"])

    price = _normalize_vietnam_price(close_price_raw)
    reference_price = _normalize_vietnam_price(reference_price_raw)
    open_price = _normalize_vietnam_price(open_price_raw)
    high_price = _normalize_vietnam_price(high_price_raw)
    low_price = _normalize_vietnam_price(low_price_raw)

    change_value = None
    change_pct = None

    if price is not None and reference_price is not None:
        change_value = price - reference_price
        if reference_price != 0:
            change_pct = change_value / reference_price * 100

    bid_vol_1 = _safe_int(_pick(row, ["bid_vol_1", "bidVolume1"]))
    ask_vol_1 = _safe_int(_pick(row, ["ask_vol_1", "askVolume1"]))

    volume = None
    if bid_vol_1 is not None or ask_vol_1 is not None:
        volume = (bid_vol_1 or 0) + (ask_vol_1 or 0)

    exchange = _safe_text(_pick(row, ["exchange", "floor", "market", "exchangeName"]))

    item = _build_fallback_item(symbol or "")

    item.update(
        {
            "symbol": symbol,
            "company_name": None,
            "industry": exchange,
            "exchange": exchange,
            "price": price,
            "change_value": change_value,
            "change_pct": change_pct,
            "volume": volume,
            "signal": "HOLD",
            "signal_code": None,
            "signal_side": None,
            "action": "Theo dõi, chờ tín hiệu hệ thống",
            "target": None,
            "stoploss": None,
            "entry_price": None,
            "holding": False,
            "candle_state": None,
            "reference_price": reference_price,
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "last_updated": None,
            "foreign_buy_volume": _safe_int(_pick(row, ["foreign_buy_volume"])),
            "foreign_sell_volume": _safe_int(_pick(row, ["foreign_sell_volume"])),
        }
    )

    return item


def get_dashboard_watchlist_from_market_quote(user_id: str) -> dict:
    try:
        symbols = list_watchlist_symbols(user_id)
    except Exception:
        symbols = DEFAULT_SYMBOLS

    symbols = [
        symbol
        for symbol in [str(item or "").strip().upper() for item in symbols]
        if symbol
    ]

    if not symbols:
        symbols = DEFAULT_SYMBOLS

    try:
        rows = _quote_rows(symbols)
    except Exception:
        rows = []

    by_symbol: dict[str, dict] = {}

    for row in rows:
        item = _row_to_item(row)
        symbol = _normalize_symbol(item.get("symbol"))
        if symbol:
            by_symbol[symbol] = item

    items = []

    for symbol in symbols:
        item = by_symbol.get(symbol) or _build_fallback_item(symbol)

        signal_item = _load_signal_item(symbol)
        if signal_item:
            item.update(signal_item)

        items.append(item)

    buy = sum(1 for item in items if item.get("signal") == "BUY")
    sell = sum(1 for item in items if item.get("signal") == "SELL")
    hold = sum(1 for item in items if item.get("signal") == "HOLD")
    failed = sum(1 for item in items if item.get("price") is None)

    return {
        "user_id": user_id,
        "source": "vnstock_market_quote",
        "summary": {
            "total": len(items),
            "buy": buy,
            "hold": hold,
            "sell": sell,
            "failed": failed,
        },
        "items": items,
        "errors": [],
    }

def _normalize_dashboard_signal(signal_side: Any, signal_code: Any, holding: bool) -> str:
    side = _safe_text(signal_side)
    code = _safe_text(signal_code)

    if side:
        upper_side = side.upper()
        if upper_side == "BUY":
            return "BUY"
        if upper_side == "SELL":
            return "SELL"

    if code:
        upper_code = code.upper()
        if upper_code.startswith("BUY"):
            return "BUY"
        if upper_code.startswith("SELL"):
            return "SELL"

    if holding:
        return "HOLD"

    return "HOLD"


def _load_signal_narrative_cached(symbol: str) -> dict:
    clean_symbol = str(symbol or "").strip().upper()
    now = time.time()

    cached = _SIGNAL_CACHE.get(clean_symbol)
    if cached:
        cached_at, payload = cached
        if now - cached_at <= _SIGNAL_CACHE_TTL_SECONDS:
            return payload

    payload = build_signal_narrative(clean_symbol, mode="mid", timeframe="D")
    _SIGNAL_CACHE[clean_symbol] = (now, payload)
    return payload


def _load_signal_item(symbol: str) -> dict:
    try:
        narrative = _load_signal_narrative_cached(symbol)
    except Exception:
        return {}

    snapshot = narrative.get("signal_snapshot") or {}

    holding = bool(snapshot.get("holding") or False)
    signal_code = _safe_text(snapshot.get("signal_code") or snapshot.get("last_signal_code"))
    signal_side = _safe_text(snapshot.get("signal_side"))
    signal = _normalize_dashboard_signal(signal_side, signal_code, holding)

    return {
        "signal": signal,
        "signal_code": signal_code,
        "signal_side": signal_side,
        "action": _safe_text(narrative.get("recommendation_label")) or "Quan sát",
        "entry_price": _safe_float(snapshot.get("entry_price")),
        "target": _safe_float(snapshot.get("target1")),
        "stoploss": _safe_float(snapshot.get("stop_loss")),
        "holding": holding,
        "candle_state": _safe_text(snapshot.get("candle_state")),
    }