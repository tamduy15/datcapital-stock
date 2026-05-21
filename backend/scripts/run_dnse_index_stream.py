from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
DNSE_SDK_DIR = REPO_DIR / "external_dnse_openapi_sdk" / "python"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if DNSE_SDK_DIR.exists() and str(DNSE_SDK_DIR) not in sys.path:
    sys.path.insert(0, str(DNSE_SDK_DIR))

from dnse import TradingClient


INDEX_SYMBOLS = ["VNINDEX", "VN30", "HNX", "UPCOM"]
DEFAULT_TTL_SECONDS = 300


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_env() -> None:
    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    load_dotenv()


def get_redis() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def to_plain_dict(data: Any) -> dict[str, Any]:
    if data is None:
        return {}

    if isinstance(data, dict):
        return dict(data)

    if is_dataclass(data):
        return asdict(data)

    # DNSE SDK model object: lấy public attributes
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


def normalize_index_payload(data: Any) -> dict[str, Any] | None:
    raw = to_plain_dict(data)

    symbol = str(raw.get("indexName") or "").strip().upper()
    if not symbol:
        return None

    price = safe_float(raw.get("valueIndexes"))
    reference_price = safe_float(raw.get("priorValueIndexes"))
    change_value = safe_float(raw.get("changedValue"))
    change_pct = safe_float(raw.get("changedRatio"))

    # Chốt chặn: nếu có price/reference thì tính lại để nhất quán.
    if price is not None and reference_price not in (None, 0):
        change_value = price - reference_price
        change_pct = change_value / reference_price * 100.0

    snapshot_time = raw.get("transactTime") or now_iso()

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
        "snapshot_time": snapshot_time,
        "updated_at": now_iso(),
        "source": "dnse_market_index_ws",
        "raw": raw,
    }


class DnseIndexWriter:
    def __init__(self) -> None:
        self.redis = get_redis()
        self.ttl = int(os.getenv("DNSE_INDEX_TTL_SECONDS", str(DEFAULT_TTL_SECONDS)))
        self.last_keys: dict[str, str] = {}
        self.counts: dict[str, int] = {}

    def write(self, data: Any) -> None:
        payload = normalize_index_payload(data)
        if not payload:
            return

        symbol = payload["symbol"]
        dedupe_key = json.dumps(
            {
                "symbol": symbol,
                "price": payload.get("price"),
                "snapshot_time": payload.get("snapshot_time"),
                "volume": payload.get("volume"),
            },
            ensure_ascii=False,
            sort_keys=True,
        )

        if self.last_keys.get(symbol) == dedupe_key:
            return

        self.last_keys[symbol] = dedupe_key
        self.counts[symbol] = self.counts.get(symbol, 0) + 1

        redis_key = f"dc:index:{symbol}"
        self.redis.setex(
            redis_key,
            self.ttl,
            json.dumps(payload, ensure_ascii=False),
        )

        # Audit key phụ để dễ debug.
        self.redis.setex(
            f"dc:audit:dnse:index:{symbol}",
            self.ttl,
            json.dumps(payload, ensure_ascii=False),
        )

        print(
            {
                "provider": "dnse",
                "type": "market_index",
                "symbol": symbol,
                "price": payload.get("price"),
                "change_pct": payload.get("change_pct"),
                "snapshot_time": payload.get("snapshot_time"),
                "count": self.counts[symbol],
            },
            flush=True,
        )


async def main() -> None:
    load_env()

    api_key = os.getenv("DNSE_API_KEY")
    api_secret = os.getenv("DNSE_API_SECRET")
    ws_url = os.getenv("DNSE_WS_URL", "wss://ws-openapi.dnse.com.vn")
    encoding = os.getenv("DNSE_WS_ENCODING", "msgpack")

    if not api_key or not api_secret:
        raise RuntimeError("Missing DNSE_API_KEY or DNSE_API_SECRET in backend/.env")

    writer = DnseIndexWriter()

    client = TradingClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url=ws_url,
        encoding=encoding,
    )

    stop_event = asyncio.Event()

    def request_stop() -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, request_stop)
        except NotImplementedError:
            pass

    print(
        {
            "provider": "dnse",
            "service": "index_stream",
            "symbols": INDEX_SYMBOLS,
            "ws_url": ws_url,
            "encoding": encoding,
        },
        flush=True,
    )

    await client.connect()
    print({"provider": "dnse", "status": "connected"}, flush=True)

    for symbol in INDEX_SYMBOLS:
        print({"provider": "dnse", "subscribe_market_index": symbol}, flush=True)
        await client.subscribe_market_index(
            market_index=symbol,
            on_market_index=writer.write,
            encoding=encoding,
        )

    try:
        await stop_event.wait()
    finally:
        print({"provider": "dnse", "status": "disconnecting"}, flush=True)
        await client.disconnect()
        print({"provider": "dnse", "status": "disconnected"}, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
