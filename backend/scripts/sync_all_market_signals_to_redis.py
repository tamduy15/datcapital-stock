from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

from app.db.repos.company_master_repo import list_company_master_symbols
from app.db.repos.live_signal_repo import set_live_signal
from app.services.stock_analysis_service import build_signal_narrative
from app.services.stock_chart_service import get_stock_chart_payload

def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    env_path = backend_dir / ".env"
    if env_path.exists():
        load_dotenv(env_path)


def _redis_client() -> redis.Redis:
    _load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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
        number = float(value)
    except Exception:
        return None

    if not math.isfinite(number):
        return None

    return number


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
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "t"}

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
    clean_signal = str(signal or "").strip().upper()
    clean_side = str(signal_side or "").strip().upper()
    clean_code = str(signal_code or "").strip().upper()

    if holding:
        return "HOLD"

    if clean_signal in {"BUY", "HOLD", "SELL"}:
        return clean_signal

    if clean_side in {"BUY", "SELL"}:
        return clean_side

    if clean_code.startswith("BUY"):
        return "BUY"

    if clean_code.startswith("SELL"):
        return "SELL"

    return "HOLD"


def _pick_signal_event_time(snapshot: dict[str, Any]) -> str | None:
    """
    Đây là thời điểm phát sinh tín hiệu thật.
    Tuyệt đối không fallback sang datetime.now(), updated_at của job hoặc snapshot_time của job.

    Nếu signal engine chưa trả field này, kết quả nên là None để không sắp xếp sai.
    Khi đó cần sửa engine/build_signal_narrative để xuất last_signal_time.
    """
    candidates = [
        "last_signal_time",
        "last_signal_at",
        "signal_time",
        "signal_at",
        "event_time",
        "event_at",
        "triggered_at",
        "trigger_time",
        "signal_date",
        "last_signal_date",
        "bar_time",
        "bar_date",
        "date",
        "time",
    ]

    for key in candidates:
        text = _safe_text(snapshot.get(key))
        if text:
            return text

    return None

def _normalize_signal_code_text(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None

    return (
        text.upper()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
    )


def _bar_signal_code(bar: dict[str, Any]) -> str | None:
    """
    Chart bar đang dùng signal_label dạng 'BUY 1', 'SELL 2'.
    Screener/signal dùng dạng 'BUY1', 'SELL2'.
    """
    return _normalize_signal_code_text(
        bar.get("signal_code")
        or bar.get("signal_label")
        or bar.get("last_signal_label")
    )


def _bar_signal_side(bar: dict[str, Any]) -> str | None:
    side = _safe_text(bar.get("signal_side") or bar.get("side"))
    if not side:
        code = _bar_signal_code(bar)
        if code and code.startswith("BUY"):
            return "BUY"
        if code and code.startswith("SELL"):
            return "SELL"
        return None

    side = side.upper()
    return side if side in {"BUY", "SELL"} else None


def _bar_time(bar: dict[str, Any]) -> str | None:
    return _safe_text(
        bar.get("time")
        or bar.get("date")
        or bar.get("bar_time")
        or bar.get("bar_date")
    )


def _pick_signal_event_time_from_chart(
    *,
    symbol: str,
    mode: str,
    timeframe: str,
    expected_signal_code: str | None,
    expected_signal_side: str | None,
) -> str | None:
    """
    Fallback chính xác cho last_signal_time.

    Nguồn chart bars có:
    - time
    - signal_label: BUY 1 / SELL 2
    - signal_side: BUY / SELL

    Quy tắc:
    1. Ưu tiên bar gần nhất có signal_label khớp signal_code hiện tại.
    2. Nếu không có signal_code, dùng signal_side.
    3. Nếu vẫn không có, lấy bar gần nhất có bất kỳ BUY/SELL label nào.
    """
    expected_code = _normalize_signal_code_text(expected_signal_code)
    expected_side = _safe_text(expected_signal_side)
    expected_side = expected_side.upper() if expected_side else None

    try:
        chart = get_stock_chart_payload(
            symbol=symbol,
            mode=mode,
            timeframe=timeframe,
        )
    except Exception as exc:
        print(
            {
                "stage": "chart_signal_time_failed",
                "symbol": symbol,
                "error": repr(exc),
            }
        )
        return None

    bars = chart.get("bars") if isinstance(chart, dict) else None
    if not isinstance(bars, list) or not bars:
        return None

    # 1. Match đúng signal_code: SELL2 == SELL 2
    if expected_code:
        for raw_bar in reversed(bars):
            if not isinstance(raw_bar, dict):
                continue

            if _bar_signal_code(raw_bar) == expected_code:
                return _bar_time(raw_bar)

    # 2. Fallback theo side BUY/SELL
    if expected_side in {"BUY", "SELL"}:
        for raw_bar in reversed(bars):
            if not isinstance(raw_bar, dict):
                continue

            if _bar_signal_side(raw_bar) == expected_side:
                return _bar_time(raw_bar)

    # 3. Fallback cuối: bất kỳ bar có tín hiệu
    for raw_bar in reversed(bars):
        if not isinstance(raw_bar, dict):
            continue

        code = _bar_signal_code(raw_bar)
        if code and (code.startswith("BUY") or code.startswith("SELL")):
            return _bar_time(raw_bar)

    return None


def _build_signal_payload(symbol: str, mode: str, timeframe: str) -> dict | None:
    narrative = build_signal_narrative(symbol, mode=mode, timeframe=timeframe)
    snapshot = narrative.get("signal_snapshot") or {}

    signal_code = _safe_text(
        snapshot.get("signal_code")
        or snapshot.get("last_signal_code")
        or snapshot.get("last_signal_label")
    )
    signal_side = _safe_text(snapshot.get("signal_side") or snapshot.get("side"))
    holding = _safe_bool(snapshot.get("holding"))

    signal = _normalize_status_signal(
        signal=_safe_text(snapshot.get("signal")),
        signal_side=signal_side,
        signal_code=signal_code,
        holding=holding,
    )

    last_signal_time = _pick_signal_event_time(snapshot)

    if not last_signal_time:
        last_signal_time = _pick_signal_event_time_from_chart(
            symbol=symbol,
            mode=mode,
            timeframe=timeframe,
            expected_signal_code=signal_code,
            expected_signal_side=signal_side,
        )

    sync_time = _now_iso()
    
    return {
        "symbol": symbol,
        "mode": mode,
        "timeframe": timeframe,

        "signal": signal,
        "signal_code": signal_code,
        "signal_side": signal_side,

        "action": (
            _safe_text(narrative.get("recommendation_label"))
            or _safe_text(snapshot.get("action"))
        ),

        "entry_price": _round_price(snapshot.get("entry_price")),
        "target": _round_price(snapshot.get("target1") or snapshot.get("target")),
        "target1": _round_price(snapshot.get("target1") or snapshot.get("target")),
        "target2": _round_price(snapshot.get("target2")),
        "target3": _round_price(snapshot.get("target3")),
        "target4": _round_price(snapshot.get("target4")),
        "stoploss": _round_price(snapshot.get("stop_loss") or snapshot.get("stoploss")),
        "stop_loss": _round_price(snapshot.get("stop_loss") or snapshot.get("stoploss")),

        "holding": holding,
        "candle_state": _safe_text(snapshot.get("candle_state")),

        # Field dùng để sort "Tín hiệu gần nhất"
        "last_signal_time": last_signal_time,
        "last_signal_label": signal_code,

        # Field dùng để biết job mới/chưa
        "signal_snapshot_time": sync_time,
        "updated_at": sync_time,

        "is_provisional": True,
        "source": "datcap_signal_engine",
    }


async def _load_company_master_symbols(limit: int) -> list[str]:
    return await list_company_master_symbols(limit=limit if limit > 0 else None)


def _symbols_from_dataframe(df: Any) -> list[str]:
    if df is None:
        return []

    try:
        columns = {str(c).lower(): c for c in df.columns}
    except Exception:
        return []

    symbol_column = None
    for candidate in ["symbol", "ticker", "code"]:
        if candidate in columns:
            symbol_column = columns[candidate]
            break

    if symbol_column is None:
        # Một số hàm all_symbols() có thể trả Series/list trực tiếp.
        try:
            values = list(df)
        except Exception:
            return []
    else:
        values = df[symbol_column].tolist()

    output: list[str] = []
    seen: set[str] = set()

    for value in values:
        symbol = str(value or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        if symbol in {"SYMBOL", "TICKER", "CODE"}:
            continue
        seen.add(symbol)
        output.append(symbol)

    return output


def _load_symbols_from_vnstock_listing(limit: int, source: str = "vci") -> list[str]:
    """
    Nguồn universe chuẩn: vnstock_data Listing.all_symbols().
    vnstock_data yêu cầu Listing(source='vci'|'kbs'|'vnd').
    """
    errors: list[str] = []

    sources = [source]
    for fallback in ["vci", "kbs", "vnd"]:
        if fallback not in sources:
            sources.append(fallback)

    for item_source in sources:
        try:
            from vnstock_data import Listing

            listing = Listing(source=item_source)
            df = listing.all_symbols()
            symbols = _symbols_from_dataframe(df)
            if symbols:
                print({
                    "stage": "vnstock_listing_loaded",
                    "source": item_source,
                    "symbols": len(symbols),
                })
                return symbols[:limit] if limit > 0 else symbols
        except Exception as exc:
            errors.append(f"vnstock_data.Listing(source={item_source!r}).all_symbols(): {repr(exc)}")

    print({"stage": "load_vnstock_listing_failed", "errors": errors})
    return []


def _load_symbols_from_universe_key(limit: int) -> list[str]:
    client = _redis_client()
    raw = client.get("dc:universe:all_symbols") or client.get("dc:universe:realtime")

    if not raw:
        return []

    try:
        payload = json.loads(raw)
    except Exception:
        return []

    values = payload.get("symbols") if isinstance(payload, dict) else []
    if not isinstance(values, list):
        return []

    output: list[str] = []
    seen: set[str] = set()

    for value in values:
        symbol = str(value or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        if symbol in {"VNINDEX", "VN30", "HNX", "UPCOM", "HNXINDEX", "UPCOMINDEX", "VN30F1M"}:
            continue
        seen.add(symbol)
        output.append(symbol)

    return output[:limit] if limit > 0 else output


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
    seen: set[str] = set()

    for symbol, _volume in rows:
        if symbol not in seen:
            seen.add(symbol)
            symbols.append(symbol)

    return symbols[:limit] if limit > 0 else symbols


async def _load_symbols(
    *,
    limit: int,
    symbols_arg: str | None,
    universe: str,
    listing_source: str,
) -> list[str]:
    if symbols_arg:
        raw_symbols = [
            item.strip().upper()
            for item in symbols_arg.split(",")
            if item.strip()
        ]
    elif universe == "vnstock_listing":
        raw_symbols = _load_symbols_from_vnstock_listing(
            limit=limit,
            source=listing_source,
        )
    elif universe == "universe_key":
        raw_symbols = _load_symbols_from_universe_key(limit=limit)
    elif universe == "redis_quotes":
        raw_symbols = _load_symbols_from_redis_quotes(limit=limit)
    else:
        raw_symbols = await _load_company_master_symbols(limit=limit)

    cleaned: list[str] = []
    seen: set[str] = set()

    for symbol in raw_symbols:
        clean = str(symbol or "").strip().upper()
        if not clean or clean in seen:
            continue
        if clean in {"SYMBOL", "TICKER", "CODE"}:
            continue
        seen.add(clean)
        cleaned.append(clean)

    return cleaned


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default=None, help="Comma-separated symbols")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--universe",
        default="vnstock_listing",
        choices=["vnstock_listing", "universe_key", "redis_quotes", "company_master"],
    )
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--timeframe", default="D")
    parser.add_argument("--ttl", type=int, default=129600)
    parser.add_argument("--listing-source", default="vci", choices=["vci", "kbs", "vnd"])
    args = parser.parse_args()

    symbols = await _load_symbols(
        limit=args.limit,
        symbols_arg=args.symbols,
        universe=args.universe,
        listing_source=args.listing_source,
    )

    if not symbols:
        print("No symbols to sync")
        return

    print(f"Sync all-market signals: {len(symbols)} symbols")
    print(f"Universe: {args.universe}")

    written = 0
    failed = 0
    missing_signal_time = 0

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

            if not payload.get("last_signal_time"):
                missing_signal_time += 1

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
                f"holding={payload.get('holding')} "
                f"last_signal_time={payload.get('last_signal_time')}"
            )
        except Exception as exc:
            failed += 1
            print(f"[{index}/{len(symbols)}] failed {symbol}: {exc}")

    print(f"Redis signals written: {written}")
    print(f"Missing last_signal_time: {missing_signal_time}")
    print(f"Failed: {failed}")


if __name__ == "__main__":
    asyncio.run(main())