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


def load_env() -> None:
    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    load_dotenv()


def redis_client() -> redis.Redis:
    load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(math.isnan(value))
    except Exception:
        return False


def safe_float(value: Any) -> float | None:
    if is_nullish(value):
        return None

    try:
        return float(value)
    except Exception:
        return None


def safe_int(value: Any) -> int | None:
    raw = safe_float(value)
    if raw is None:
        return None
    try:
        return int(raw)
    except Exception:
        return None


def normalize_vietnam_price(value: Any, digits: int = 2) -> float | None:
    raw = safe_float(value)
    if raw is None:
        return None

    # vnstock_data Market.quote có thể trả giá dạng VND đầy đủ:
    # 25800, 83800, 152500...
    # DNSE realtime trả dạng bảng điện:
    # 25.8, 83.8, 152.5...
    if abs(raw) >= 1000:
        raw = raw / 1000.0

    return round(raw, digits)


def round_price(value: Any, digits: int = 2) -> float | None:
    return normalize_vietnam_price(value, digits)


def get_json(client: redis.Redis, key: str) -> dict[str, Any]:
    raw = client.get(key)
    if not raw:
        return {}

    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def set_json(client: redis.Redis, key: str, payload: dict[str, Any], ttl: int) -> None:
    client.setex(key, ttl, json.dumps(payload, ensure_ascii=False, default=str))


def merge_keep_existing_when_none(
    existing: dict[str, Any],
    patch: dict[str, Any],
) -> dict[str, Any]:
    output = dict(existing)

    for key, value in patch.items():
        if value is not None:
            output[key] = value
        elif key not in output:
            output[key] = value

    return output


def compute_change(
    price: float | None,
    reference_price: float | None,
) -> tuple[float | None, float | None]:
    if price is None or reference_price in (None, 0):
        return None, None

    change = price - reference_price
    change_pct = change / reference_price * 100.0
    return change, change_pct


def first_record(df: Any) -> dict[str, Any] | None:
    if df is None or getattr(df, "empty", False):
        return None

    rows = df.to_dict("records")
    return rows[0] if rows else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", required=True)
    parser.add_argument("--ttl", type=int, default=300)
    parser.add_argument("--security-ttl", type=int, default=129600)
    args = parser.parse_args()

    symbols = []
    seen = set()

    for raw in args.symbols.split(","):
        symbol = raw.strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        symbols.append(symbol)

    client = redis_client()
    market = Market()

    written_security = 0
    written_quote = 0
    failed = 0

    for symbol in symbols:
        try:
            df = market.quote([symbol])
            row = first_record(df)

            if not row:
                failed += 1
                print({"seed": "skip", "symbol": symbol, "reason": "empty quote"})
                continue

            reference_price = round_price(row.get("reference_price"))
            ceiling_price = round_price(row.get("ceiling_price"))
            floor_price = round_price(row.get("floor_price"))

            # Một số source dùng close_price làm giá hiện tại.
            last_price = round_price(
                row.get("close_price")
                if row.get("close_price") is not None
                else row.get("price")
            )

            open_price = round_price(row.get("open_price"))
            high_price = round_price(row.get("high_price"))
            low_price = round_price(row.get("low_price"))
            volume = safe_int(row.get("total_volume"))

            if reference_price in (None, 0):
                failed += 1
                print(
                    {
                        "seed": "skip",
                        "symbol": symbol,
                        "reason": "missing reference_price",
                        "row_keys": list(row.keys()),
                    }
                )
                continue

            now = datetime.now(timezone.utc).isoformat(timespec="seconds")

            security_payload = {
                "symbol": symbol,
                "reference_price": reference_price,
                "basic_price": reference_price,
                "ceiling_price": ceiling_price,
                "floor_price": floor_price,
                "snapshot_time": now,
                "updated_at": now,
                "source": "vnstock_market_quote_seed",
            }

            quote_key = f"dc:quote:{symbol}"
            existing = get_json(client, quote_key)

            current_price = safe_float(existing.get("last_price") or existing.get("price"))
            price_for_change = current_price if current_price is not None else last_price
            change, change_pct = compute_change(price_for_change, reference_price)

            quote_patch = {
                "symbol": symbol,
                "reference_price": reference_price,
                "basic_price": reference_price,
                "ceiling_price": ceiling_price,
                "floor_price": floor_price,

                # Chỉ dùng vnstock price làm fallback nếu DNSE chưa có price.
                "price": existing.get("price") if existing.get("price") is not None else last_price,
                "last_price": existing.get("last_price")
                if existing.get("last_price") is not None
                else last_price,

                "change": change,
                "change_value": change,
                "change_pct": change_pct,

                "open": existing.get("open") if existing.get("open") is not None else open_price,
                "high": existing.get("high") if existing.get("high") is not None else high_price,
                "low": existing.get("low") if existing.get("low") is not None else low_price,
                "volume": existing.get("volume") if existing.get("volume") is not None else volume,

                "source_security": "vnstock_market_quote_seed",
                "seed_snapshot_time": now,
                "updated_at": now,
            }

            set_json(client, f"dc:security:{symbol}", security_payload, args.security_ttl)
            set_json(client, quote_key, merge_keep_existing_when_none(existing, quote_patch), args.ttl)

            written_security += 1
            written_quote += 1

            print(
                {
                    "seed": "ok",
                    "symbol": symbol,
                    "price": price_for_change,
                    "reference_price": reference_price,
                    "change_pct": change_pct,
                    "ceiling_price": ceiling_price,
                    "floor_price": floor_price,
                }
            )

        except Exception as exc:
            failed += 1
            print({"seed": "failed", "symbol": symbol, "error": repr(exc)})

    print(
        {
            "seed": "done",
            "symbols": len(symbols),
            "security_written": written_security,
            "quote_written": written_quote,
            "failed": failed,
        }
    )


if __name__ == "__main__":
    main()
