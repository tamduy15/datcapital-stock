from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


from app.db.repos.live_quote_repo import get_live_quote
from app.db.repos.live_signal_repo import set_live_signal
from app.db.repos.signal_runtime_repo import upsert_signal_runtime
from app.services.stock_chart_runtime_service import get_stock_chart_payload_runtime


MODE = "mid"
TIMEFRAME = "D"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_symbol(value: Any) -> str:
    return str(value or "").strip().upper()


def safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    if number != number:
        return None

    return number


def safe_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}

    return bool(value)


def safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def load_env() -> None:
    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    load_dotenv()


def parse_symbols(value: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    for raw in str(value or "").replace("\n", ",").split(","):
        symbol = normalize_symbol(raw)

        if not symbol or symbol in seen:
            continue

        seen.add(symbol)
        out.append(symbol)

    return out


def load_symbols(symbols_arg: str | None, symbols_file: str | None) -> list[str]:
    if symbols_arg:
        return parse_symbols(symbols_arg)

    if symbols_file:
        path = Path(symbols_file).expanduser()
    else:
        path = BACKEND_DIR / "storage" / "runtime" / "realtime_symbols.txt"

    if not path.exists():
        return []

    return parse_symbols(path.read_text(encoding="utf-8"))


def latest_bar(payload: dict[str, Any]) -> dict[str, Any] | None:
    bars = payload.get("bars")

    if not isinstance(bars, list) or not bars:
        return None

    for item in reversed(bars):
        if isinstance(item, dict):
            return item

    return None


def latest_marker_for_bar(
    payload: dict[str, Any],
    bar_time: str | None,
) -> dict[str, Any] | None:
    markers = payload.get("markers")

    if not isinstance(markers, list) or not markers:
        return None

    if bar_time:
        for item in reversed(markers):
            if isinstance(item, dict) and str(item.get("time")) == str(bar_time):
                return item

    for item in reversed(markers):
        if isinstance(item, dict):
            return item

    return None


def normalize_signal_side(value: Any) -> str | None:
    text = safe_text(value)
    if not text:
        return None

    upper = text.upper()

    if upper.startswith("BUY") or upper == "MUA":
        return "BUY"

    if upper.startswith("SELL") or upper == "BÁN":
        return "SELL"

    return upper


def vietnamese_signal(side: str | None, holding: bool) -> str:
    clean = normalize_signal_side(side)

    if clean == "BUY":
        return "Mua"

    if clean == "SELL":
        return "Bán"

    if holding:
        return "Nắm giữ"

    return "Theo dõi"

def normalize_signal_code(value: Any) -> str | None:
    text = safe_text(value)
    if not text:
        return None

    # Chuẩn hoá "BUY 1" -> "BUY1", "SELL 2" -> "SELL2" để so sánh.
    return text.upper().replace(" ", "")


def display_signal_code(value: Any) -> str | None:
    text = safe_text(value)
    if not text:
        return None

    upper = text.upper().replace(" ", "")

    if upper.startswith("BUY") and len(upper) > 3:
        return f"BUY {upper[3:]}"

    if upper.startswith("SELL") and len(upper) > 4:
        return f"SELL {upper[4:]}"

    return text.upper()


def marker_side(marker: dict[str, Any] | None) -> str | None:
    if not marker:
        return None

    return normalize_signal_side(
        marker.get("side")
        or marker.get("signal_side")
        or marker.get("signal")
        or marker.get("type")
    )


def marker_code(marker: dict[str, Any] | None) -> str | None:
    if not marker:
        return None

    raw = (
        marker.get("signal_code")
        or marker.get("label")
        or marker.get("text")
        or marker.get("code")
    )

    return display_signal_code(raw)


def _is_signal_marker(marker: dict[str, Any]) -> bool:
    side = marker_side(marker)
    code = normalize_signal_code(
        marker.get("signal_code")
        or marker.get("label")
        or marker.get("text")
        or marker.get("code")
    )

    return bool(
        side in {"BUY", "SELL"}
        or (code and (code.startswith("BUY") or code.startswith("SELL")))
    )


def find_marker_on_date(
    payload: dict[str, Any],
    bar_time: str | None,
) -> dict[str, Any] | None:
    """
    Marker phát sinh đúng trong phiên hiện tại.
    Đây là cơ sở duy nhất để kết luận trạng thái MUA/BÁN hôm nay.
    """
    if not bar_time:
        return None

    markers = payload.get("markers")
    if not isinstance(markers, list):
        return None

    for item in reversed(markers):
        if not isinstance(item, dict):
            continue

        if str(item.get("time")) != str(bar_time):
            continue

        if _is_signal_marker(item):
            return item

    return None


def find_latest_signal_marker(payload: dict[str, Any]) -> dict[str, Any] | None:
    """
    Marker BUY/SELL gần nhất trong toàn bộ lịch sử chart.
    Đây là card tín hiệu gần nhất: BUY1 / BUY2 / SELL1...
    """
    markers = payload.get("markers")
    if not isinstance(markers, list):
        return None

    for item in reversed(markers):
        if not isinstance(item, dict):
            continue

        if _is_signal_marker(item):
            return item

    return None


def is_green_system_candle(
    bar: dict[str, Any],
    current_position: dict[str, Any],
) -> bool:
    """
    Nến hệ thống xanh/đỏ phải ưu tiên trạng thái do engine sinh ra.
    Không dùng màu nến giá thường để thay thế khi engine đã có candle_state.
    """
    texts = [
        bar.get("candle_state"),
        bar.get("candle_color"),
        bar.get("system_state"),
        current_position.get("candle_state"),
        current_position.get("status"),
    ]

    joined = " ".join(str(x or "").upper() for x in texts)

    if any(token in joined for token in ["RED", "ĐỎ", "DO", "BEAR", "SELL"]):
        return False

    if any(token in joined for token in ["GREEN", "XANH", "BUY_HOLD", "HOLD", "BULL", "BUY"]):
        return True

    return safe_bool(current_position.get("holding"))


def build_system_state(
    *,
    today_side: str | None,
    today_code: str | None,
    is_green_candle: bool,
) -> tuple[str, str, str]:
    """
    Return:
      label, status, recommendation
    """
    clean_code = normalize_signal_code(today_code)

    if today_side == "BUY":
        if clean_code == "BUY1":
            return "Mua", "MUA", "Có thể mua thăm dò"
        if clean_code == "BUY2":
            return "Mua", "MUA", "Có thể mua"
        if clean_code == "BUY3":
            return "Mua", "MUA", "Có thể mua khi xác nhận"
        return "Mua", "MUA", "Có thể mua"

    if today_side == "SELL":
        return "Bán", "BÁN", "Có thể bán / thoát vị thế"

    if is_green_candle:
        return "Nắm giữ", "NẮM GIỮ", "Tiếp tục nắm giữ"

    return "Theo dõi", "THEO DÕI", "Tiếp tục theo dõi"

def build_live_signal_payload(symbol: str) -> dict[str, Any] | None:
    chart = get_stock_chart_payload_runtime(
        symbol=symbol,
        mode=MODE,
        timeframe=TIMEFRAME,
        limit=None,
        include_current_overlay=True,
        allow_legacy_fallback=True,
    )

    if not isinstance(chart, dict) or not chart:
        return None

    bar = latest_bar(chart)
    if not bar:
        return None

    bar_time = safe_text(bar.get("time"))

    current_position = chart.get("current_position")
    if not isinstance(current_position, dict):
        current_position = {}

    target_levels = chart.get("target_levels")
    if not isinstance(target_levels, dict):
        target_levels = {}

    today_marker = find_marker_on_date(chart, bar_time)
    today_side = marker_side(today_marker)
    today_code = marker_code(today_marker)

    latest_marker = find_latest_signal_marker(chart)
    latest_side = marker_side(latest_marker)
    latest_code = marker_code(latest_marker)
    latest_time = safe_text(latest_marker.get("time")) if latest_marker else None

    holding = safe_bool(
        bar.get("is_holding")
        if bar.get("is_holding") is not None
        else current_position.get("holding")
    )

    green_candle = is_green_system_candle(bar, current_position)

    system_label, system_status, recommendation = build_system_state(
        today_side=today_side,
        today_code=today_code,
        is_green_candle=green_candle,
    )

    event_signal_date = bar_time if today_side in {"BUY", "SELL"} else None

    quote = get_live_quote(symbol) or {}

    price = (
        safe_float(quote.get("last_price"))
        or safe_float(quote.get("price"))
        or safe_float(bar.get("close"))
    )

    reference_price = (
        safe_float(quote.get("reference_price"))
        or safe_float(quote.get("basic_price"))
    )

    change = safe_float(quote.get("change_value"))
    if change is None:
        change = safe_float(quote.get("change"))

    if change is None and price is not None and reference_price is not None:
        change = price - reference_price

    change_pct = safe_float(quote.get("change_pct"))
    if (
        change_pct is None
        and change is not None
        and reference_price not in (None, 0)
    ):
        change_pct = change / reference_price * 100.0

    volume = (
        safe_float(quote.get("volume"))
        or safe_float(quote.get("total_volume"))
        or safe_float(bar.get("volume"))
    )

    entry_price = safe_float(
        current_position.get("entry_price")
        if current_position.get("entry_price") is not None
        else bar.get("entry_price")
    )

    target1 = safe_float(
        target_levels.get("target1")
        if target_levels.get("target1") is not None
        else bar.get("target1")
    )
    target2 = safe_float(
        target_levels.get("target2")
        if target_levels.get("target2") is not None
        else bar.get("target2")
    )
    target3 = safe_float(
        target_levels.get("target3")
        if target_levels.get("target3") is not None
        else bar.get("target3")
    )
    target4 = safe_float(
        target_levels.get("target4")
        if target_levels.get("target4") is not None
        else bar.get("target4")
    )
    stop_loss = safe_float(
        target_levels.get("stop_loss")
        if target_levels.get("stop_loss") is not None
        else bar.get("stop_loss")
    )

    candle_state = (
        safe_text(current_position.get("candle_state"))
        or safe_text(bar.get("candle_state"))
        or safe_text(bar.get("candle_color"))
    )

    now = now_iso()
    source = "datcap_realtime_mid_d_signal_worker"

    return {
        "symbol": symbol,
        "mode": MODE,
        "timeframe": TIMEFRAME,

        "signal": system_label,
        "label": system_label,
        "status": system_status,
        "system_signal": system_status,
        "system_signal_label": system_label,
        "system_signal_status": system_status,

        "signal_side": today_side,
        "side": today_side,

        "action": recommendation,
        "recommendation": recommendation,

        "event_signal_code": today_code,
        "event_signal_side": today_side,
        "event_signal_date": event_signal_date,

        "signal_code": latest_code,
        "last_signal_code": latest_code,
        "last_signal_side": latest_side,
        "last_signal_time": latest_time,
        "latest_signal_code": latest_code,
        "latest_signal_side": latest_side,
        "latest_signal_time": latest_time,

        "price": price,
        "last_price": price,
        "reference_price": reference_price,
        "change": change,
        "change_value": change,
        "change_pct": change_pct,
        "volume": volume,

        "entry_price": entry_price,
        "target1": target1,
        "target2": target2,
        "target3": target3,
        "target4": target4,
        "stop_loss": stop_loss,

        "holding": holding,
        "candle_state": candle_state,
        "candle_is_green": green_candle,

        "signal_date": bar_time,
        "signal_snapshot_time": now,
        "snapshot_time": safe_text(quote.get("snapshot_time")) or now,
        "updated_at": now,

        "is_provisional": True,
        "has_current_overlay": bool(chart.get("has_current_overlay")),
        "current_overlay": chart.get("current_overlay"),
        "source": source,
    }

def payload_fingerprint(payload: dict[str, Any]) -> str:
    keys = [
        "symbol",
        "signal",
        "signal_code",
        "signal_side",
        "price",
        "change",
        "change_pct",
        "volume",
        "holding",
        "signal_date",
        "entry_price",
        "target1",
        "target2",
        "target3",
        "target4",
        "stop_loss",
    ]

    compact = {key: payload.get(key) for key in keys}
    return json.dumps(compact, ensure_ascii=False, sort_keys=True, default=str)


def run_once(symbols: list[str], ttl: int, print_changes: bool = True) -> dict[str, int]:
    stats = {
        "symbols": len(symbols),
        "written": 0,
        "failed": 0,
        "skipped": 0,
    }

    for symbol in symbols:
        try:
            payload = build_live_signal_payload(symbol)

            if not payload:
                stats["skipped"] += 1
                continue

            set_live_signal(
                symbol,
                payload,
                mode=MODE,
                timeframe=TIMEFRAME,
                ttl_seconds=ttl,
            )

            upsert_signal_runtime(
                symbol,
                payload,
                mode=MODE,
                timeframe=TIMEFRAME,
                is_live=True,
            )
            stats["written"] += 1

            if print_changes:
                print(
                    {
                        "event": "signal_written",
                        "symbol": symbol,
                        "signal": payload.get("signal"),
                        "signal_code": payload.get("signal_code"),
                        "signal_side": payload.get("signal_side"),
                        "price": payload.get("price"),
                        "volume": payload.get("volume"),
                        "updated_at": payload.get("updated_at"),
                    },
                    flush=True,
                )

        except Exception as exc:
            stats["failed"] += 1
            print(
                {
                    "event": "signal_failed",
                    "symbol": symbol,
                    "error": repr(exc),
                    "updated_at": now_iso(),
                },
                flush=True,
            )

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Datcap realtime MID/D signal worker"
    )
    parser.add_argument("--symbols", default="")
    parser.add_argument("--symbols-file", default="")
    parser.add_argument("--interval", type=float, default=10.0)
    parser.add_argument("--ttl", type=int, default=300)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    load_env()

    symbols = load_symbols(args.symbols or None, args.symbols_file or None)

    if not symbols:
        raise RuntimeError(
            "No symbols found. Pass --symbols or create storage/runtime/realtime_symbols.txt"
        )

    stop = False

    def _stop(*_: Any) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    print(
        {
            "service": "realtime_mid_d_signal_worker",
            "mode": MODE,
            "timeframe": TIMEFRAME,
            "symbol_count": len(symbols),
            "first_symbols": symbols[:20],
            "interval": args.interval,
            "ttl": args.ttl,
            "started_at": now_iso(),
        },
        flush=True,
    )

    while True:
        started = time.time()
        stats = run_once(symbols, ttl=args.ttl, print_changes=not args.quiet)

        print(
            {
                "service": "realtime_mid_d_signal_worker",
                "stats": stats,
                "elapsed_seconds": round(time.time() - started, 3),
                "updated_at": now_iso(),
            },
            flush=True,
        )

        if args.once or stop:
            break

        sleep_seconds = max(args.interval - (time.time() - started), 0.5)
        time.sleep(sleep_seconds)


if __name__ == "__main__":
    main()