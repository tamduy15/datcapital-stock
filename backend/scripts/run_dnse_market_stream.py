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
    try:
        if value is None:
            return None
        return float(value)
    except Exception:
        return None


def safe_int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(float(value))
    except Exception:
        return None


def parse_time(value: Any) -> str:
    if value is None:
        return now_iso()

    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat(timespec="seconds")

    text = str(value).strip()
    if not text:
        return now_iso()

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


def parse_csv(value: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in value.split(","):
        item = raw.strip().upper()
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def redis_client() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def get_json(r: redis.Redis, key: str) -> dict[str, Any]:
    raw = r.get(key)
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def set_json(r: redis.Redis, key: str, payload: dict[str, Any], ttl: int) -> None:
    r.setex(key, ttl, json.dumps(payload, ensure_ascii=False, default=str))


def merge(existing: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = dict(existing)
    for k, v in patch.items():
        if v is not None:
            out[k] = v
        elif k not in out:
            out[k] = v
    return out


def level(items: Any, idx: int, field: str) -> Any:
    if not isinstance(items, list) or len(items) <= idx:
        return None
    item = items[idx]
    if not isinstance(item, dict):
        item = to_plain_dict(item)
    val = item.get(field)
    return safe_int(val) if field == "quantity" else safe_float(val)


class DatcapRedisWriter:
    def __init__(self, ttl: int = 300, max_print_per_type: int = 20) -> None:
        self.redis = redis_client()
        self.ttl = ttl
        self.max_print_per_type = max_print_per_type
        self.counts: dict[str, int] = {}
        self.last_dedupe: dict[str, str] = {}

    def _count(self, event_type: str) -> int:
        self.counts[event_type] = self.counts.get(event_type, 0) + 1
        return self.counts[event_type]

    def _dedupe(self, key: str, payload: dict[str, Any]) -> bool:
        token = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        if self.last_dedupe.get(key) == token:
            return False
        self.last_dedupe[key] = token
        return True

    def _print(self, event_type: str, payload: dict[str, Any]) -> None:
        count = self._count(event_type)
        if count <= self.max_print_per_type or count % 100 == 0:
            print(
                {
                    "provider": "dnse",
                    "event": event_type,
                    "count": count,
                    **payload,
                },
                flush=True,
            )

    def write_market_index(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("indexName") or "").strip().upper()
        if not symbol:
            return

        price = safe_float(raw.get("valueIndexes"))
        ref = safe_float(raw.get("priorValueIndexes"))
        change = safe_float(raw.get("changedValue"))
        pct = safe_float(raw.get("changedRatio"))

        if price is not None and ref not in (None, 0):
            change = price - ref
            pct = change / ref * 100.0

        payload = {
            "symbol": symbol,
            "name": symbol,
            "price": price,
            "last_price": price,
            "reference_price": ref,
            "change": change,
            "change_value": change,
            "change_pct": pct,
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
            "trading_session_id": raw.get("tradingSessionId"),
            "snapshot_time": parse_time(raw.get("transactTime") or raw.get("receivedAt")),
            "updated_at": now_iso(),
            "source": "dnse_market_index_ws",
        }

        key = f"dc:index:{symbol}"
        if not self._dedupe(key, {"price": price, "volume": payload["volume"], "snapshot_time": payload["snapshot_time"]}):
            return

        set_json(self.redis, key, payload, self.ttl)
        set_json(self.redis, f"dc:audit:dnse:index:{symbol}", {"raw": raw, "payload": payload}, self.ttl)
        self._print("market_index", {"symbol": symbol, "price": price, "change_pct": pct})

    def write_trade(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("symbol") or "").strip().upper()
        if not symbol:
            return

        patch = {
            "symbol": symbol,
            "exchange": raw.get("marketId"),
            "board_id": raw.get("boardId"),
            "isin": raw.get("isin"),
            "price": safe_float(raw.get("price")),
            "last_price": safe_float(raw.get("price")),
            "last_volume": safe_int(raw.get("quantity")),
            "volume": safe_int(raw.get("totalVolumeTraded")),
            "value": safe_float(raw.get("grossTradeAmount")),
            "open": safe_float(raw.get("openPrice")),
            "high": safe_float(raw.get("highestPrice")),
            "low": safe_float(raw.get("lowestPrice")),
            "trading_session_id": raw.get("tradingSessionId"),
            "snapshot_time": parse_time(raw.get("time") or raw.get("receivedAt")),
            "updated_at": now_iso(),
            "source": "dnse_trade_ws",
        }

        key = f"dc:quote:{symbol}"
        if not self._dedupe(f"{key}:trade", {"price": patch["price"], "volume": patch["volume"], "snapshot_time": patch["snapshot_time"]}):
            return

        payload = merge(get_json(self.redis, key), patch)
        set_json(self.redis, key, payload, self.ttl)
        set_json(self.redis, f"dc:audit:dnse:trade:{symbol}", {"raw": raw, "patch": patch}, self.ttl)
        self._print("trade", {"symbol": symbol, "price": patch["price"], "volume": patch["volume"]})

    def write_quote(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("symbol") or "").strip().upper()
        if not symbol:
            return

        bid = raw.get("bid") if isinstance(raw.get("bid"), list) else []
        offer = raw.get("offer") if isinstance(raw.get("offer"), list) else []

        patch = {
            "symbol": symbol,
            "exchange": raw.get("marketId"),
            "board_id": raw.get("boardId"),
            "isin": raw.get("isin"),
            "bid_price_1": level(bid, 0, "price"),
            "bid_volume_1": level(bid, 0, "quantity"),
            "bid_vol_1": level(bid, 0, "quantity"),
            "bid_price_2": level(bid, 1, "price"),
            "bid_volume_2": level(bid, 1, "quantity"),
            "bid_vol_2": level(bid, 1, "quantity"),
            "bid_price_3": level(bid, 2, "price"),
            "bid_volume_3": level(bid, 2, "quantity"),
            "bid_vol_3": level(bid, 2, "quantity"),
            "ask_price_1": level(offer, 0, "price"),
            "ask_volume_1": level(offer, 0, "quantity"),
            "ask_vol_1": level(offer, 0, "quantity"),
            "ask_price_2": level(offer, 1, "price"),
            "ask_volume_2": level(offer, 1, "quantity"),
            "ask_vol_2": level(offer, 1, "quantity"),
            "ask_price_3": level(offer, 2, "price"),
            "ask_volume_3": level(offer, 2, "quantity"),
            "ask_vol_3": level(offer, 2, "quantity"),
            "total_bid_volume": safe_int(raw.get("totalBidQtty")),
            "total_ask_volume": safe_int(raw.get("totalOfferQtty")),
            "snapshot_time": parse_time(raw.get("time") or raw.get("receivedAt")),
            "updated_at": now_iso(),
            "source_orderbook": "dnse_quote_ws",
        }

        key = f"dc:quote:{symbol}"
        if not self._dedupe(f"{key}:quote", {"bid": patch["bid_price_1"], "ask": patch["ask_price_1"], "snapshot_time": patch["snapshot_time"]}):
            return

        payload = merge(get_json(self.redis, key), patch)
        set_json(self.redis, key, payload, self.ttl)
        set_json(self.redis, f"dc:audit:dnse:quote:{symbol}", {"raw": raw, "patch": patch}, self.ttl)
        self._print("quote", {"symbol": symbol, "bid_price_1": patch["bid_price_1"], "ask_price_1": patch["ask_price_1"]})

    def write_ohlc(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("symbol") or "").strip().upper()
        resolution = str(raw.get("resolution") or "").strip()
        if not symbol or not resolution:
            return

        payload = {
            "symbol": symbol,
            "resolution": resolution,
            "type": raw.get("type"),
            "time": safe_int(raw.get("time")),
            "open": safe_float(raw.get("open")),
            "high": safe_float(raw.get("high")),
            "low": safe_float(raw.get("low")),
            "close": safe_float(raw.get("close")),
            "volume": safe_int(raw.get("volume")),
            "last_updated": safe_int(raw.get("lastUpdated")),
            "snapshot_time": parse_time(raw.get("lastUpdated") or raw.get("receivedAt") or raw.get("time")),
            "updated_at": now_iso(),
            "source": "dnse_ohlc_ws",
        }

        key = f"dc:ohlc_live:{symbol}:{resolution}"
        if not self._dedupe(key, {"time": payload["time"], "close": payload["close"], "volume": payload["volume"], "last_updated": payload["last_updated"]}):
            return

        set_json(self.redis, key, payload, self.ttl)
        set_json(self.redis, f"dc:audit:dnse:ohlc:{symbol}:{resolution}", {"raw": raw, "payload": payload}, self.ttl)
        self._print("ohlc", {"symbol": symbol, "resolution": resolution, "close": payload["close"], "volume": payload["volume"]})


def safe_callback(name: str, fn):
    def _inner(data):
        try:
            fn(data)
        except Exception as exc:
            print(
                {
                    "provider": "dnse",
                    "callback": name,
                    "error": repr(exc),
                    "data_repr": repr(data)[:2000],
                },
                flush=True,
            )
    return _inner


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="FPT,HPG,SSI,VIX,MBB,TCB,VND,VIC")
    parser.add_argument("--ohlc-symbols", default="FPT,HPG,VN30,VN30F1M")
    parser.add_argument("--indices", default="VNINDEX,VN30,HNX,UPCOM")
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--encoding", default="")
    parser.add_argument("--board-id", default="G1")
    parser.add_argument("--resolution", default="1")
    parser.add_argument("--ttl", type=int, default=300)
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

    symbols = parse_csv(args.symbols)
    ohlc_symbols = parse_csv(args.ohlc_symbols)
    indices = parse_csv(args.indices)

    writer = DatcapRedisWriter(ttl=args.ttl)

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
            "service": "market_stream",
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
        await client.subscribe_trades(symbols, on_trade=safe_callback("trade", writer.write_trade), encoding=encoding, board_id=args.board_id)

    if not args.no_quote and symbols:
        print({"provider": "dnse", "subscribe": "quote", "symbols": symbols}, flush=True)
        await client.subscribe_quotes(symbols, on_quote=safe_callback("quote", writer.write_quote), encoding=encoding, board_id=args.board_id)

    if not args.no_ohlc and ohlc_symbols:
        print({"provider": "dnse", "subscribe": "ohlc", "symbols": ohlc_symbols, "resolution": args.resolution}, flush=True)
        await client.subscribe_ohlc(ohlc_symbols, resolution=args.resolution, on_ohlc=safe_callback("ohlc", writer.write_ohlc), encoding=encoding)

    if not args.no_index and indices:
        for idx in indices:
            print({"provider": "dnse", "subscribe": "market_index", "symbol": idx}, flush=True)
            await client.subscribe_market_index(market_index=idx, on_market_index=safe_callback("market_index", writer.write_market_index), encoding=encoding)

    try:
        if args.seconds and args.seconds > 0:
            await asyncio.wait_for(stop_event.wait(), timeout=args.seconds)
        else:
            while not stop_event.is_set():
                await asyncio.sleep(1)
    except asyncio.TimeoutError:
        pass
    finally:
        print({"provider": "dnse", "status": "disconnecting", "counts": writer.counts}, flush=True)
        await client.disconnect()
        print({"provider": "dnse", "status": "disconnected"}, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
