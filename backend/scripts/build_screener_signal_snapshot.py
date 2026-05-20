from __future__ import annotations

import argparse
import math
from datetime import datetime, timezone
from typing import Any

from app.db.postgres_sync import get_postgres_connection
from app.db.repos.live_signal_repo import set_live_signal
from app.services.stock_analysis_service import build_signal_narrative
from app.services.stock_chart_service import get_stock_chart_payload


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    if not math.isfinite(number):
        return None

    return number


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "t"}

    return bool(value)


def _normalize_signal_code(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None

    text = (
        text.upper()
        .replace(" ", "")
        .replace("_", "")
        .replace("-", "")
    )

    if text.startswith("BUY") or text.startswith("SELL"):
        return text

    return None


def _normalize_signal_side(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None

    text = text.upper()
    if text in {"BUY", "SELL"}:
        return text

    code = _normalize_signal_code(text)
    if code and code.startswith("BUY"):
        return "BUY"
    if code and code.startswith("SELL"):
        return "SELL"

    return None


def _status_signal(
    *,
    signal: Any,
    signal_code: Any,
    signal_side: Any,
    holding: bool,
) -> str:
    if holding:
        return "HOLD"

    clean_signal = _safe_text(signal)
    clean_signal = clean_signal.upper() if clean_signal else None

    if clean_signal in {"BUY", "HOLD", "SELL"}:
        return clean_signal

    side = _normalize_signal_side(signal_side)
    if side in {"BUY", "SELL"}:
        return side

    code = _normalize_signal_code(signal_code)
    if code and code.startswith("BUY"):
        return "BUY"
    if code and code.startswith("SELL"):
        return "SELL"

    return "HOLD"


def _bar_signal_code(bar: dict[str, Any]) -> str | None:
    return _normalize_signal_code(
        bar.get("signal_code")
        or bar.get("signal_label")
        or bar.get("last_signal_label")
    )


def _bar_signal_side(bar: dict[str, Any]) -> str | None:
    return _normalize_signal_side(
        bar.get("signal_side")
        or bar.get("side")
        or bar.get("signal_label")
        or bar.get("signal_code")
    )


def _bar_time(bar: dict[str, Any]) -> str | None:
    return _safe_text(
        bar.get("time")
        or bar.get("date")
        or bar.get("bar_time")
        or bar.get("bar_date")
    )


def _latest_signal_from_chart(
    *,
    symbol: str,
    mode: str,
    timeframe: str,
    expected_signal_code: str | None,
    expected_signal_side: str | None,
) -> dict[str, Any]:
    chart = get_stock_chart_payload(
        symbol=symbol,
        mode=mode,
        timeframe=timeframe,
    )

    bars = chart.get("bars") if isinstance(chart, dict) else None
    if not isinstance(bars, list) or not bars:
        return {}

    expected_code = _normalize_signal_code(expected_signal_code)
    expected_side = _normalize_signal_side(expected_signal_side)

    # Ưu tiên bar khớp đúng signal_code hiện tại.
    if expected_code:
        for raw_bar in reversed(bars):
            if not isinstance(raw_bar, dict):
                continue

            if _bar_signal_code(raw_bar) == expected_code:
                return {
                    "last_signal_time": _bar_time(raw_bar),
                    "last_signal_label": _bar_signal_code(raw_bar),
                    "last_signal_side": _bar_signal_side(raw_bar),
                }

    # Fallback theo BUY/SELL side.
    if expected_side:
        for raw_bar in reversed(bars):
            if not isinstance(raw_bar, dict):
                continue

            if _bar_signal_side(raw_bar) == expected_side:
                return {
                    "last_signal_time": _bar_time(raw_bar),
                    "last_signal_label": _bar_signal_code(raw_bar),
                    "last_signal_side": _bar_signal_side(raw_bar),
                }

    # Fallback cuối: bar gần nhất có tín hiệu.
    for raw_bar in reversed(bars):
        if not isinstance(raw_bar, dict):
            continue

        code = _bar_signal_code(raw_bar)
        side = _bar_signal_side(raw_bar)

        if code or side:
            return {
                "last_signal_time": _bar_time(raw_bar),
                "last_signal_label": code,
                "last_signal_side": side,
            }

    return {}


def _load_symbols(
    *,
    symbols_arg: str,
    timeframe: str,
    offset: int,
    limit: int,
) -> list[str]:
    if symbols_arg.strip():
        return [
            item.strip().upper()
            for item in symbols_arg.split(",")
            if item.strip()
        ]

    sql = """
        SELECT DISTINCT symbol
        FROM public.market_ohlc_bars
        WHERE UPPER(timeframe)=UPPER(%s)
          AND source='vnstock'
          AND is_adjusted=FALSE
        ORDER BY symbol
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, (timeframe,))
            rows = cur.fetchall()

    symbols = [
        row["symbol"] if isinstance(row, dict) else row[0]
        for row in rows
    ]

    if offset > 0:
        symbols = symbols[offset:]

    if limit > 0:
        symbols = symbols[:limit]

    return symbols


def _ensure_screener_row(symbol: str, mode: str, timeframe: str) -> None:
    sql = """
        INSERT INTO public.screener_snapshot_latest (
            symbol,
            mode,
            timeframe,
            updated_at
        )
        SELECT %(symbol)s, %(mode)s, %(timeframe)s, now()
        WHERE NOT EXISTS (
            SELECT 1
            FROM public.screener_snapshot_latest
            WHERE UPPER(symbol)=UPPER(%(symbol)s)
              AND UPPER(mode)=UPPER(%(mode)s)
              AND UPPER(timeframe)=UPPER(%(timeframe)s)
        )
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                sql,
                {
                    "symbol": symbol,
                    "mode": mode,
                    "timeframe": timeframe,
                },
            )
        con.commit()


def _update_screener_signal(
    *,
    symbol: str,
    mode: str,
    timeframe: str,
    payload: dict[str, Any],
) -> None:
    _ensure_screener_row(symbol, mode, timeframe)

    sql = """
        UPDATE public.screener_snapshot_latest
        SET
            signal = %(signal)s,
            signal_code = %(signal_code)s,
            signal_side = %(signal_side)s,
            action = %(action)s,
            entry_price = %(entry_price)s,
            target1 = %(target1)s,
            target2 = %(target2)s,
            target3 = %(target3)s,
            target4 = %(target4)s,
            stop_loss = %(stop_loss)s,
            holding = %(holding)s,
            last_signal_label = %(last_signal_label)s,
            last_signal_time = %(last_signal_time)s,
            signal_snapshot_time = %(signal_snapshot_time)s,
            updated_at = now()
        WHERE UPPER(symbol)=UPPER(%(symbol)s)
          AND UPPER(mode)=UPPER(%(mode)s)
          AND UPPER(timeframe)=UPPER(%(timeframe)s)
    """

    params = {
        **payload,
        "symbol": symbol,
        "mode": mode,
        "timeframe": timeframe,
    }

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
        con.commit()


def _build_signal_payload(symbol: str, mode: str, timeframe: str) -> dict[str, Any]:
    narrative = build_signal_narrative(
        symbol=symbol,
        mode=mode,
        timeframe=timeframe,
    )

    snapshot = narrative.get("signal_snapshot") or {}

    signal_code = _normalize_signal_code(
        snapshot.get("signal_code")
        or snapshot.get("last_signal_code")
        or snapshot.get("last_signal_label")
    )

    signal_side = _normalize_signal_side(
        snapshot.get("signal_side")
        or snapshot.get("side")
        or signal_code
    )

    holding = _safe_bool(snapshot.get("holding"))

    signal = _status_signal(
        signal=snapshot.get("signal"),
        signal_code=signal_code,
        signal_side=signal_side,
        holding=holding,
    )

    chart_signal = _latest_signal_from_chart(
        symbol=symbol,
        mode=mode,
        timeframe=timeframe,
        expected_signal_code=signal_code,
        expected_signal_side=signal_side,
    )

    last_signal_time = (
        _safe_text(snapshot.get("last_signal_time"))
        or _safe_text(snapshot.get("signal_time"))
        or chart_signal.get("last_signal_time")
    )

    last_signal_label = (
        signal_code
        or chart_signal.get("last_signal_label")
    )

    now = datetime.now(timezone.utc)

    action = (
        _safe_text(narrative.get("recommendation_label"))
        or _safe_text(snapshot.get("action"))
        or signal
    )

    target1 = _safe_float(snapshot.get("target1") or snapshot.get("target"))
    target2 = _safe_float(snapshot.get("target2"))
    target3 = _safe_float(snapshot.get("target3"))
    target4 = _safe_float(snapshot.get("target4"))

    stop_loss = _safe_float(
        snapshot.get("stop_loss")
        or snapshot.get("stoploss")
    )

    return {
        "symbol": symbol,
        "mode": mode,
        "timeframe": timeframe,

        "signal": signal,
        "signal_code": signal_code,
        "signal_side": signal_side,
        "action": action,

        "entry_price": _safe_float(snapshot.get("entry_price")),
        "target": target1,
        "target1": target1,
        "target2": target2,
        "target3": target3,
        "target4": target4,
        "stoploss": stop_loss,
        "stop_loss": stop_loss,

        "holding": holding,
        "candle_state": _safe_text(snapshot.get("candle_state")),

        "last_signal_label": last_signal_label,
        "last_signal_time": last_signal_time,
        "signal_snapshot_time": now.isoformat(timespec="seconds"),
        "updated_at": now.isoformat(timespec="seconds"),

        "is_provisional": False,
        "source": "datcap_signal_engine_snapshot",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="")
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--timeframe", default="D")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--ttl", type=int, default=129600)
    args = parser.parse_args()

    symbols = _load_symbols(
        symbols_arg=args.symbols,
        timeframe=args.timeframe,
        offset=args.offset,
        limit=args.limit,
    )

    print(
        {
            "stage": "signal_start",
            "symbols": len(symbols),
            "mode": args.mode,
            "timeframe": args.timeframe,
        },
        flush=True,
    )

    written = 0
    failed = 0
    missing_last_signal_time = 0

    for index, symbol in enumerate(symbols, start=1):
        try:
            payload = _build_signal_payload(
                symbol=symbol,
                mode=args.mode,
                timeframe=args.timeframe,
            )

            if not payload.get("last_signal_time"):
                missing_last_signal_time += 1

            _update_screener_signal(
                symbol=symbol,
                mode=args.mode,
                timeframe=args.timeframe,
                payload=payload,
            )

            set_live_signal(
                symbol,
                payload,
                mode=args.mode,
                timeframe=args.timeframe,
                ttl_seconds=args.ttl,
            )

            written += 1

            print(
                {
                    "stage": "signal_done",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "signal": payload.get("signal"),
                    "signal_code": payload.get("signal_code"),
                    "holding": payload.get("holding"),
                    "last_signal_time": payload.get("last_signal_time"),
                },
                flush=True,
            )
        except Exception as exc:
            failed += 1

            print(
                {
                    "stage": "signal_failed",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "error": repr(exc),
                },
                flush=True,
            )

    print(
        {
            "stage": "signal_finished",
            "symbols": len(symbols),
            "written": written,
            "failed": failed,
            "missing_last_signal_time": missing_last_signal_time,
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
