from __future__ import annotations

import json
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv
from vnstock_data import Market


BACKEND_DIR = Path(__file__).resolve().parents[1]

INDEX_SPECS = [
    ("VNINDEX", "VNINDEX"),
    ("VN30", "VN30"),
    ("HNX", "HNXINDEX"),
    ("UPCOM", "UPCOMINDEX"),
]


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


def round_number(value: Any, digits: int = 2) -> float | None:
    number = safe_float(value)
    if number is None:
        return None
    return round(number, digits)


def first_record(df: Any) -> dict[str, Any] | None:
    if df is None or getattr(df, "empty", False):
        return None
    rows = df.to_dict("records")
    return rows[0] if rows else None


def get_json(client: redis.Redis, key: str) -> dict[str, Any]:
    raw = client.get(key)
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def set_json(client: redis.Redis, key: str, payload: dict[str, Any], ttl: int = 300) -> None:
    client.setex(key, ttl, json.dumps(payload, ensure_ascii=False, default=str))


def main() -> None:
    client = redis_client()
    market = Market()

    for redis_symbol, vnstock_symbol in INDEX_SPECS:
        key = f"dc:index:{redis_symbol}"

        try:
            row = first_record(market.quote([vnstock_symbol]))
            if not row:
                print({"seed_index_open": "skip", "symbol": redis_symbol, "reason": "empty"})
                continue

            existing = get_json(client, key)

            patch = {
                "open": round_number(row.get("open_price")),
                "high": existing.get("high") if existing.get("high") is not None else round_number(row.get("high_price")),
                "low": existing.get("low") if existing.get("low") is not None else round_number(row.get("low_price")),
                "reference_price": existing.get("reference_price") if existing.get("reference_price") is not None else round_number(row.get("reference_price")),
                "index_open_seed_time": datetime.now().isoformat(timespec="seconds"),
                "source_open": "vnstock_market_quote_seed",
            }

            next_payload = dict(existing)
            for k, v in patch.items():
                if v is not None:
                    next_payload[k] = v

            set_json(client, key, next_payload, ttl=300)

            print({
                "seed_index_open": "ok",
                "symbol": redis_symbol,
                "open": next_payload.get("open"),
                "price": next_payload.get("price"),
                "source": next_payload.get("source"),
                "source_open": next_payload.get("source_open"),
            })

        except Exception as exc:
            print({"seed_index_open": "failed", "symbol": redis_symbol, "error": repr(exc)})


if __name__ == "__main__":
    main()
