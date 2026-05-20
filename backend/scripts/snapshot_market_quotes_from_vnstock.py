from __future__ import annotations

import argparse
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv
from vnstock_data import Market


BACKEND_DIR = Path(__file__).resolve().parents[1]
INDEX_MAP = {
    "VNINDEX": "VNINDEX",
    "VN30": "VN30",
    "HNX": "HNXINDEX",
    "UPCOM": "UPCOMINDEX",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_env() -> None:
    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    load_dotenv()


def get_redis() -> redis.Redis:
    load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
        if math.isnan(number):
            return None
        return number
    except Exception:
        return None


def safe_int(value: Any) -> int | None:
    number = safe_float(value)
    if number is None:
        return None

    try:
        return int(number)
    except Exception:
        return None


def normalize_price(value: Any, digits: int = 4) -> float | None:
    number = safe_float(value)
    if number is None:
        return None

    if abs(number) >= 1000:
        number = number / 1000.0

    return round(number, digits)


def read_json(client: redis.Redis, key: str) -> dict[str, Any]:
    raw = client.get(key)
    if not raw:
        return {}

    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def set_json(client: redis.Redis, key: str, payload: dict[str, Any], ttl: int | None = None) -> None:
    raw = json.dumps(payload, ensure_ascii=False, default=str)
    if ttl:
        client.setex(key, ttl, raw)
    else:
        client.set(key, raw)


def merge_keep_existing_when_none(existing: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    output = dict(existing)

    for key, value in patch.items():
        if value is not None:
            output[key] = value
        elif key not in output:
            output[key] = value

    return output


def first_record(df: Any) -> dict[str, Any] | None:
    if df is None or getattr(df, "empty", False):
        return None

    rows = df.to_dict("records")
    return rows[0] if rows else None


def load_symbols(client: redis.Redis, cli_symbols: str) -> list[str]:
    if cli_symbols.strip():
        raw_symbols = cli_symbols.split(",")
    else:
        payload = read_json(client, "dc:universe:realtime")
        raw_symbols = payload.get("symbols") or []

    output: list[str] = []
    seen: set[str] = set()

    for raw in raw_symbols:
        symbol = str(raw or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        output.append(symbol)

    return output


def snapshot_symbol(
    client: redis.Redis,
    market: Market,
    symbol: str,
    *,
    quote_ttl: int,
    snapshot_ttl: int,
) -> bool:
    row = first_record(market.quote([symbol]))

    if not row:
        print({"snapshot": "skip", "symbol": symbol, "reason": "empty"})
        return False

    reference_price = normalize_price(row.get("reference_price"))
    price = normalize_price(
        row.get("close_price")
        if row.get("close_price") is not None
        else row.get("last_price")
        if row.get("last_price") is not None
        else row.get("price")
    )

    # Một số mã trong Market.quote trả close/last = 0 khi chưa có giá khớp hợp lệ.
    # Không được xem 0 là giá thật vì sẽ tạo change_pct = -100%.
    if price is not None and price <= 0:
        price = None

    open_price = normalize_price(row.get("open_price"))
    high_price = normalize_price(row.get("high_price"))
    low_price = normalize_price(row.get("low_price"))
    volume = safe_int(row.get("total_volume") or row.get("volume"))

    # Nếu không có giá hợp lệ, volume snapshot cũng không nên dùng để tính dòng tiền.
    if price is None:
        volume = None
        
    change = None
    change_pct = None

    if price is not None and reference_price not in (None, 0):
        change = price - reference_price
        change_pct = change / reference_price * 100.0

    payload = {
        "symbol": symbol,
        "price": price,
        "last_price": price,
        "reference_price": reference_price,
        "basic_price": reference_price,
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "volume": volume,
        "change": change,
        "change_value": change,
        "change_pct": change_pct,
        "snapshot_time": now_iso(),
        "updated_at": now_iso(),
        "source": "vnstock_market_quote_snapshot",
        "quote_is_live": False,
    }

    snapshot_key = f"dc:snapshot:quote:{symbol}"
    quote_key = f"dc:quote:{symbol}"
    security_key = f"dc:security:{symbol}"

    set_json(client, snapshot_key, payload, ttl=snapshot_ttl)

    existing_quote = read_json(client, quote_key)
    merged_quote = merge_keep_existing_when_none(existing_quote, payload)
    set_json(client, quote_key, merged_quote, ttl=quote_ttl)

    existing_security = read_json(client, security_key)
    security_payload = merge_keep_existing_when_none(
        existing_security,
        {
            "symbol": symbol,
            "reference_price": reference_price,
            "basic_price": reference_price,
            "snapshot_time": now_iso(),
            "updated_at": now_iso(),
            "source": existing_security.get("source") or "vnstock_market_quote_snapshot",
        },
    )
    set_json(client, security_key, security_payload, ttl=snapshot_ttl)

    print(
        {
            "snapshot": "ok",
            "symbol": symbol,
            "price": price,
            "reference_price": reference_price,
            "change_pct": change_pct,
        },
        flush=True,
    )

    return True


def snapshot_index(
    client: redis.Redis,
    market: Market,
    redis_symbol: str,
    vnstock_symbol: str,
    *,
    index_ttl: int,
    snapshot_ttl: int,
) -> bool:
    row = first_record(market.quote([vnstock_symbol]))

    if not row:
        print({"snapshot_index": "skip", "symbol": redis_symbol, "reason": "empty"})
        return False

    reference_price = safe_float(row.get("reference_price"))
    price = safe_float(row.get("close_price"))
    if price is not None and price <= 0:
        price = None
    open_price = safe_float(row.get("open_price"))
    high_price = safe_float(row.get("high_price"))
    low_price = safe_float(row.get("low_price"))
    volume = safe_int(row.get("total_volume"))

    change = None
    change_pct = None

    if price is not None and reference_price not in (None, 0):
        change = price - reference_price
        change_pct = change / reference_price * 100.0

    patch = {
        "symbol": redis_symbol,
        "name": redis_symbol,
        "price": price,
        "last_price": price,
        "reference_price": reference_price,
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "volume": volume,
        "change": change,
        "change_value": change,
        "change_pct": change_pct,
        "snapshot_time": now_iso(),
        "updated_at": now_iso(),
        "source": "vnstock_market_index_snapshot",
        "source_open": "vnstock_market_quote_snapshot",
        "quote_is_live": False,
    }

    index_key = f"dc:index:{redis_symbol}"
    snapshot_key = f"dc:snapshot:index:{redis_symbol}"

    set_json(client, snapshot_key, patch, ttl=snapshot_ttl)

    existing = read_json(client, index_key)
    merged = merge_keep_existing_when_none(existing, patch)
    set_json(client, index_key, merged, ttl=index_ttl)

    print(
        {
            "snapshot_index": "ok",
            "symbol": redis_symbol,
            "price": price,
            "open": open_price,
            "reference_price": reference_price,
        },
        flush=True,
    )

    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--quote-ttl", type=int, default=900)
    parser.add_argument("--snapshot-ttl", type=int, default=36 * 60 * 60)
    args = parser.parse_args()

    client = get_redis()
    market = Market()

    symbols = load_symbols(client, args.symbols)

    if args.limit and args.limit > 0:
        symbols = symbols[: args.limit]

    ok = 0
    failed = 0

    for symbol in symbols:
        try:
            if snapshot_symbol(
                client,
                market,
                symbol,
                quote_ttl=args.quote_ttl,
                snapshot_ttl=args.snapshot_ttl,
            ):
                ok += 1
            else:
                failed += 1
        except Exception as exc:
            failed += 1
            print({"snapshot": "failed", "symbol": symbol, "error": repr(exc)}, flush=True)

    index_ok = 0

    for redis_symbol, vnstock_symbol in INDEX_MAP.items():
        try:
            if snapshot_index(
                client,
                market,
                redis_symbol,
                vnstock_symbol,
                index_ttl=args.quote_ttl,
                snapshot_ttl=args.snapshot_ttl,
            ):
                index_ok += 1
        except Exception as exc:
            print({"snapshot_index": "failed", "symbol": redis_symbol, "error": repr(exc)}, flush=True)

    print(
        {
            "snapshot": "done",
            "symbols": len(symbols),
            "quote_ok": ok,
            "quote_failed": failed,
            "index_ok": index_ok,
            "updated_at": now_iso(),
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
