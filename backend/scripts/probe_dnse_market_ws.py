from __future__ import annotations

import argparse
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


def safe_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


class AuditWriter:
    def __init__(self, *, ttl: int = 1800, max_print_per_type: int = 20) -> None:
        self.redis = get_redis()
        self.ttl = ttl
        self.max_print_per_type = max_print_per_type
        self.counts: dict[str, int] = {}

    def write(self, event_type: str, data: Any) -> None:
        payload = to_plain_dict(data)
        payload["_audit_event_type"] = event_type
        payload["_audit_written_at"] = now_iso()

        self.counts[event_type] = self.counts.get(event_type, 0) + 1
        count = self.counts[event_type]

        self.redis.setex(
            f"dc:audit:dnse:last:{event_type}",
            self.ttl,
            safe_json(payload),
        )

        symbol = str(
            payload.get("symbol")
            or payload.get("indexName")
            or payload.get("marketIndex")
            or ""
        ).upper()

        if symbol:
            self.redis.setex(
                f"dc:audit:dnse:last:{event_type}:{symbol}",
                self.ttl,
                safe_json(payload),
            )

        if count <= self.max_print_per_type or count % 50 == 0:
            print(
                {
                    "provider": "dnse",
                    "event_type": event_type,
                    "count": count,
                    "symbol": symbol or None,
                    "keys": list(payload.keys()),
                    "payload": payload,
                },
                flush=True,
            )


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="FPT,HPG,SSI,VIX,MBB")
    parser.add_argument("--ohlc-symbols", default="FPT,HPG,VN30,VN30F1M")
    parser.add_argument("--indices", default="VNINDEX,VN30,HNX,UPCOM")
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--encoding", default="")
    parser.add_argument("--board-id", default="G1")
    parser.add_argument("--resolution", default="1")
    parser.add_argument("--no-trade", action="store_true")
    parser.add_argument("--no-quote", action="store_true")
    parser.add_argument("--no-ohlc", action="store_true")
    parser.add_argument("--no-index", action="store_true")
    args = parser.parse_args()

    load_env()

    api_key = os.getenv("DNSE_API_KEY")
    api_secret = os.getenv("DNSE_API_SECRET")
    ws_url = os.getenv("DNSE_WS_URL", "wss://ws-openapi.dnse.com.vn")
    encoding = args.encoding or os.getenv("DNSE_WS_ENCODING", "msgpack")

    if not api_key or not api_secret:
        raise RuntimeError("Missing DNSE_API_KEY or DNSE_API_SECRET in backend/.env")

    symbols = [x.strip().upper() for x in args.symbols.split(",") if x.strip()]
    ohlc_symbols = [x.strip().upper() for x in args.ohlc_symbols.split(",") if x.strip()]
    indices = [x.strip().upper() for x in args.indices.split(",") if x.strip()]

    writer = AuditWriter()

    client = TradingClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url=ws_url,
        encoding=encoding,
    )

    stop_event = asyncio.Event()

    def stop() -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop)
        except NotImplementedError:
            pass

    print(
        {
            "provider": "dnse",
            "service": "market_probe",
            "ws_url": ws_url,
            "encoding": encoding,
            "symbols": symbols,
            "ohlc_symbols": ohlc_symbols,
            "indices": indices,
            "board_id": args.board_id,
            "resolution": args.resolution,
            "seconds": args.seconds,
        },
        flush=True,
    )

    await client.connect()
    print({"provider": "dnse", "status": "connected"}, flush=True)

    if not args.no_trade and symbols:
        print({"provider": "dnse", "subscribe": "trade", "symbols": symbols}, flush=True)
        await client.subscribe_trades(
            symbols,
            on_trade=lambda data: writer.write("trade", data),
            encoding=encoding,
            board_id=args.board_id,
        )

    if not args.no_quote and symbols:
        print({"provider": "dnse", "subscribe": "quote", "symbols": symbols}, flush=True)
        await client.subscribe_quotes(
            symbols,
            on_quote=lambda data: writer.write("quote", data),
            encoding=encoding,
            board_id=args.board_id,
        )

    if not args.no_ohlc and ohlc_symbols:
        print(
            {
                "provider": "dnse",
                "subscribe": "ohlc",
                "symbols": ohlc_symbols,
                "resolution": args.resolution,
            },
            flush=True,
        )
        await client.subscribe_ohlc(
            ohlc_symbols,
            resolution=args.resolution,
            on_ohlc=lambda data: writer.write("ohlc", data),
            encoding=encoding,
        )

    if not args.no_index and indices:
        for idx in indices:
            print({"provider": "dnse", "subscribe": "market_index", "symbol": idx}, flush=True)
            await client.subscribe_market_index(
                market_index=idx,
                on_market_index=lambda data: writer.write("market_index", data),
                encoding=encoding,
            )

    try:
        await asyncio.wait_for(stop_event.wait(), timeout=args.seconds)
    except asyncio.TimeoutError:
        pass
    finally:
        print({"provider": "dnse", "status": "disconnecting", "counts": writer.counts}, flush=True)
        await client.disconnect()
        print({"provider": "dnse", "status": "disconnected"}, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
