from __future__ import annotations

import asyncio
import math
from datetime import datetime
from typing import Any

from vnstock_data import Market

from app.db.repos.live_quote_repo import set_live_quote
from app.db.repos.watchlist_postgres_repo import list_watchlist_symbols


DEFAULT_SYMBOLS = ["FPT", "HPG", "SSI", "VIX"]


def _is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(math.isnan(value))
    except Exception:
        return False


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


def _safe_text(value: Any) -> str | None:
    if _is_nullish(value):
        return None

    text = str(value).strip()
    return text or None


def _normalize_symbol(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None
    return text.upper()


def _normalize_price(value: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None

    # Vnstock Market().quote() trả VND, ví dụ FPT = 73000.
    # UI Datcap dùng nghìn đồng, ví dụ 73.0.
    if abs(number) >= 1000:
        return number / 1000.0

    return number


def _df_to_records(df: Any) -> list[dict]:
    if df is None or getattr(df, "empty", False):
        return []

    return df.to_dict("records")


def _row_to_quote_payload(row: dict) -> dict | None:
    symbol = _normalize_symbol(row.get("symbol"))
    if not symbol:
        return None

    close_price = _normalize_price(row.get("close_price"))
    reference_price = _normalize_price(row.get("reference_price"))

    change_value = None
    change_pct = None

    if close_price is not None and reference_price not in (None, 0):
        change_value = close_price - reference_price
        change_pct = change_value / reference_price * 100.0

    bid_vol_1 = _safe_int(row.get("bid_vol_1"))
    ask_vol_1 = _safe_int(row.get("ask_vol_1"))

    # Market().quote() output hiện chưa có total volume.
    # Tạm dùng bid/ask level 1 làm liquidity gần nhất, sau này WSS sẽ thay bằng volume thật.
    volume = None
    if bid_vol_1 is not None or ask_vol_1 is not None:
        volume = (bid_vol_1 or 0) + (ask_vol_1 or 0)

    return {
        "symbol": symbol,
        "exchange": _safe_text(row.get("exchange")),
        "price": close_price,
        "last_price": close_price,
        "reference_price": reference_price,
        "open": _normalize_price(row.get("open_price")),
        "high": _normalize_price(row.get("high_price")),
        "low": _normalize_price(row.get("low_price")),
        "change_value": round(change_value, 2) if change_value is not None else None,
        "change_pct": round(change_pct, 2) if change_pct is not None else None,
        "volume": volume,
        "bid_price_1": _normalize_price(row.get("bid_price_1")),
        "bid_vol_1": bid_vol_1,
        "ask_price_1": _normalize_price(row.get("ask_price_1")),
        "ask_vol_1": ask_vol_1,
        "foreign_buy_volume": _safe_int(row.get("foreign_buy_volume")),
        "foreign_sell_volume": _safe_int(row.get("foreign_sell_volume")),
        "snapshot_time": datetime.now().isoformat(timespec="seconds"),
        "source": "vnstock_market_quote",
    }


def _quote_batch(symbols: list[str]) -> list[dict]:
    mkt = Market()
    rows: list[dict] = []

    batch_size = 20

    for start in range(0, len(symbols), batch_size):
        batch = symbols[start : start + batch_size]

        try:
            df = mkt.quote(batch)
            rows.extend(_df_to_records(df))
            continue
        except Exception as exc:
            print(f"[quote sync] batch failed {batch}: {exc}")

        for symbol in batch:
            try:
                df = mkt.quote([symbol])
                rows.extend(_df_to_records(df))
            except Exception as exc:
                print(f"[quote sync] symbol failed {symbol}: {exc}")

    return rows


async def _load_user_symbols(user_id: str | None) -> list[str]:
    if not user_id:
        return DEFAULT_SYMBOLS

    symbols = await list_watchlist_symbols(user_id)

    cleaned: list[str] = []
    for symbol in symbols:
        clean = str(symbol or "").strip().upper()
        if clean and clean not in cleaned:
            cleaned.append(clean)

    return cleaned or DEFAULT_SYMBOLS


async def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--user-id", default=None)
    parser.add_argument("--symbols", default=None, help="Comma-separated symbols, e.g. FPT,HPG,SSI")
    parser.add_argument("--ttl", type=int, default=300)
    args = parser.parse_args()

    if args.symbols:
        symbols = [
            item.strip().upper()
            for item in args.symbols.split(",")
            if item.strip()
        ]
    else:
        symbols = await _load_user_symbols(args.user_id)

    if not symbols:
        print("No symbols to sync")
        return

    print(f"Sync symbols: {symbols}")

    rows = _quote_batch(symbols)

    written = 0

    for row in rows:
        payload = _row_to_quote_payload(row)
        if not payload:
            continue

        price = payload.get("price")
        change_pct = payload.get("change_pct")

        if price is None or price <= 0:
            continue

        if change_pct is not None and abs(change_pct) > 25:
            continue

        set_live_quote(payload["symbol"], payload, ttl_seconds=args.ttl)
        written += 1

    print(f"Rows fetched: {len(rows)}")
    print(f"Redis quotes written: {written}")


if __name__ == "__main__":
    asyncio.run(main())
