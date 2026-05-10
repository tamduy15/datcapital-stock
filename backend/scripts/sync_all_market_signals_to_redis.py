from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

from app.db.repos.company_master_repo import list_company_master_symbols
from app.db.repos.live_signal_repo import set_live_signal
from app.services.stock_analysis_service import build_signal_narrative


def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    env_path = backend_dir / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    load_dotenv()


def _redis_client():
    _load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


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


def _safe_text(value: Any) -> str | None:
    if _is_nullish(value):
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


def _round_price(value: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None
    return round(number, 2)


def _normalize_status_signal(
    *,
    signal: str | None,
    signal_side: str | None,
    signal_code: str | None,
    holding: bool,
) -> str:
    if holding:
        return "HOLD"

    if signal in {"BUY", "HOLD", "SELL"}:
        return signal

    if signal_side in {"BUY", "SELL"}:
        return signal_side

    if signal_code:
        upper = signal_code.upper()
        if upper.startswith("BUY"):
            return "BUY"
        if upper.startswith("SELL"):
            return "SELL"

    return "HOLD"


def _build_signal_payload(symbol: str, mode: str, timeframe: str) -> dict | None:
    narrative = build_signal_narrative(symbol, mode=mode, timeframe=timeframe)
    snapshot = narrative.get("signal_snapshot") or {}

    signal_code = _safe_text(
        snapshot.get("signal_code")
        or snapshot.get("last_signal_code")
    )
    signal_side = _safe_text(snapshot.get("signal_side"))
    holding = _safe_bool(snapshot.get("holding"))

    signal = _normalize_status_signal(
        signal=_safe_text(snapshot.get("signal")),
        signal_side=signal_side,
        signal_code=signal_code,
        holding=holding,
    )

    return {
        "symbol": symbol,
        "mode": mode,
        "timeframe": timeframe,
        "signal": signal,
        "signal_code": signal_code,
        "signal_side": signal_side,
        "action": _safe_text(narrative.get("recommendation_label"))
        or _safe_text(snapshot.get("action")),
        "entry_price": _round_price(snapshot.get("entry_price")),
        "target": _round_price(snapshot.get("target1")),
        "target1": _round_price(snapshot.get("target1")),
        "target2": _round_price(snapshot.get("target2")),
        "target3": _round_price(snapshot.get("target3")),
        "target4": _round_price(snapshot.get("target4")),
        "stoploss": _round_price(snapshot.get("stop_loss")),
        "stop_loss": _round_price(snapshot.get("stop_loss")),
        "holding": holding,
        "candle_state": _safe_text(snapshot.get("candle_state")),
        "is_provisional": True,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "datcap_signal_engine",
    }


async def _load_company_master_symbols(limit: int) -> list[str]:
    return await list_company_master_symbols(limit=limit if limit > 0 else None)


def _load_symbols_from_redis_quotes(limit: int) -> list[str]:
    client = _redis_client()
    rows: list[tuple[str, float]] = []

    for key in client.scan_iter("dc:quote:*"):
        raw = client.get(key)
        if not raw:
            continue

        try:
            payload = json.loads(raw)
        except Exception:
            continue

        symbol = str(payload.get("symbol") or "").strip().upper()
        if not symbol:
            continue

        price = _safe_float(payload.get("price") or payload.get("last_price"))
        if price is None or price <= 0:
            continue

        volume = _safe_float(payload.get("volume") or payload.get("last_volume")) or 0
        rows.append((symbol, volume))

    rows = sorted(rows, key=lambda item: item[1], reverse=True)

    symbols: list[str] = []
    for symbol, _volume in rows:
        if symbol not in symbols:
            symbols.append(symbol)

    if limit > 0:
        return symbols[:limit]

    return symbols


async def _load_symbols(
    *,
    limit: int,
    symbols_arg: str | None,
    universe: str,
) -> list[str]:
    if symbols_arg:
        raw_symbols = [
            item.strip().upper()
            for item in symbols_arg.split(",")
            if item.strip()
        ]
    elif universe == "redis_quotes":
        raw_symbols = _load_symbols_from_redis_quotes(limit=limit)
    else:
        raw_symbols = await _load_company_master_symbols(limit=limit)

    cleaned: list[str] = []
    for symbol in raw_symbols:
        clean = str(symbol or "").strip().upper()
        if clean and clean not in cleaned:
            cleaned.append(clean)

    return cleaned


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default=None, help="Comma-separated symbols")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--universe", default="redis_quotes", choices=["redis_quotes", "company_master"])
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--timeframe", default="D")
    parser.add_argument("--ttl", type=int, default=1800)
    args = parser.parse_args()

    symbols = await _load_symbols(
        limit=args.limit,
        symbols_arg=args.symbols,
        universe=args.universe,
    )

    if not symbols:
        print("No symbols to sync")
        return

    print(f"Sync all-market signals: {len(symbols)} symbols")
    print(f"Universe: {args.universe}")

    written = 0
    failed = 0

    for index, symbol in enumerate(symbols, start=1):
        try:
            payload = _build_signal_payload(
                symbol,
                mode=args.mode,
                timeframe=args.timeframe,
            )

            if not payload:
                failed += 1
                print(f"[{index}/{len(symbols)}] empty payload {symbol}")
                continue

            set_live_signal(
                symbol,
                payload,
                mode=args.mode,
                timeframe=args.timeframe,
                ttl_seconds=args.ttl,
            )

            written += 1
            print(
                f"[{index}/{len(symbols)}] {symbol}: "
                f"{payload.get('signal')} {payload.get('signal_code')} "
                f"holding={payload.get('holding')}"
            )
        except Exception as exc:
            failed += 1
            print(f"[{index}/{len(symbols)}] failed {symbol}: {exc}")

    print(f"Redis signals written: {written}")
    print(f"Failed: {failed}")


if __name__ == "__main__":
    asyncio.run(main())