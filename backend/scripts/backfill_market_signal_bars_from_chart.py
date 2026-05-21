from __future__ import annotations

import argparse
import json
import math
from datetime import datetime
from typing import Any

from psycopg2.extras import execute_values, Json

from app.db.postgres_sync import get_postgres_connection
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


def _normalize_code(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None

    text = text.upper().replace(" ", "").replace("_", "").replace("-", "")

    if text.startswith("BUY") or text.startswith("SELL"):
        return text

    return None


def _normalize_side(value: Any) -> str | None:
    text = _safe_text(value)
    if text:
        text = text.upper()
        if text in {"BUY", "SELL"}:
            return text

    code = _normalize_code(value)
    if code and code.startswith("BUY"):
        return "BUY"
    if code and code.startswith("SELL"):
        return "SELL"

    return None


def _parse_date(value: Any):
    text = _safe_text(value)
    if not text:
        return None

    try:
        return datetime.fromisoformat(text[:10]).date()
    except Exception:
        return None


def _load_symbols(timeframe: str, symbols_arg: str, offset: int, limit: int) -> list[str]:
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

    symbols = [row["symbol"] if isinstance(row, dict) else row[0] for row in rows]

    if offset > 0:
        symbols = symbols[offset:]

    if limit > 0:
        symbols = symbols[:limit]

    return symbols


def _extract_signal_rows(symbol: str, mode: str, timeframe: str) -> list[dict[str, Any]]:
    payload = get_stock_chart_payload(
        symbol=symbol,
        mode=mode,
        timeframe=timeframe,
    )

    bars = payload.get("bars") if isinstance(payload, dict) else None
    if not isinstance(bars, list):
        return []

    rows: list[dict[str, Any]] = []

    for bar in bars:
        if not isinstance(bar, dict):
            continue

        trading_date = _parse_date(bar.get("time") or bar.get("date"))
        if not trading_date:
            continue

        signal_label = _safe_text(
            bar.get("signal_label")
            or bar.get("last_signal_label")
            or bar.get("signal_code")
        )
        signal_code = _normalize_code(signal_label)
        signal_side = _normalize_side(
            bar.get("signal_side")
            or bar.get("side")
            or signal_label
        )

        candle_state = _safe_text(bar.get("candle_state"))

        # Chỉ lưu bar có tín hiệu hoặc trạng thái nến liên quan.
        if not signal_label and not signal_side and not candle_state:
            continue

        rows.append(
            {
                "symbol": symbol,
                "mode": mode,
                "timeframe": timeframe,
                "trading_date": trading_date,
                "signal_label": signal_label,
                "signal_code": signal_code,
                "signal_side": signal_side,
                "candle_state": candle_state,
                "entry_price": _safe_float(bar.get("entry_price")),
                "target1": _safe_float(bar.get("target1") or bar.get("target")),
                "target2": _safe_float(bar.get("target2")),
                "target3": _safe_float(bar.get("target3")),
                "target4": _safe_float(bar.get("target4")),
                "stop_loss": _safe_float(bar.get("stop_loss") or bar.get("stoploss")),
                "holding": bar.get("holding") if isinstance(bar.get("holding"), bool) else None,
                "is_provisional": False,
                "source": "stock_chart_service_backfill",
                "raw_payload": bar,
            }
        )

    return rows


def _upsert_rows(rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0

    sql = """
        INSERT INTO public.market_signal_bars (
            symbol,
            mode,
            timeframe,
            trading_date,
            signal_label,
            signal_code,
            signal_side,
            candle_state,
            entry_price,
            target1,
            target2,
            target3,
            target4,
            stop_loss,
            holding,
            is_provisional,
            source,
            raw_payload
        )
        VALUES %s
        ON CONFLICT (symbol, mode, timeframe, trading_date)
        DO UPDATE SET
            signal_label = EXCLUDED.signal_label,
            signal_code = EXCLUDED.signal_code,
            signal_side = EXCLUDED.signal_side,
            candle_state = EXCLUDED.candle_state,
            entry_price = EXCLUDED.entry_price,
            target1 = EXCLUDED.target1,
            target2 = EXCLUDED.target2,
            target3 = EXCLUDED.target3,
            target4 = EXCLUDED.target4,
            stop_loss = EXCLUDED.stop_loss,
            holding = EXCLUDED.holding,
            is_provisional = EXCLUDED.is_provisional,
            source = EXCLUDED.source,
            raw_payload = EXCLUDED.raw_payload,
            updated_at = now()
    """

    values = [
        (
            row["symbol"],
            row["mode"],
            row["timeframe"],
            row["trading_date"],
            row["signal_label"],
            row["signal_code"],
            row["signal_side"],
            row["candle_state"],
            row["entry_price"],
            row["target1"],
            row["target2"],
            row["target3"],
            row["target4"],
            row["stop_loss"],
            row["holding"],
            row["is_provisional"],
            row["source"],
            Json(row["raw_payload"]),
        )
        for row in rows
    ]

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            execute_values(cur, sql, values, page_size=1000)
        con.commit()

    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="")
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--timeframe", default="D")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    symbols = _load_symbols(
        timeframe=args.timeframe,
        symbols_arg=args.symbols,
        offset=args.offset,
        limit=args.limit,
    )

    print(
        {
            "stage": "signal_bars_backfill_start",
            "symbols": len(symbols),
            "mode": args.mode,
            "timeframe": args.timeframe,
        },
        flush=True,
    )

    written = 0
    failed = 0
    empty = 0

    for index, symbol in enumerate(symbols, start=1):
        try:
            rows = _extract_signal_rows(symbol, args.mode, args.timeframe)
            count = _upsert_rows(rows)

            if count <= 0:
                empty += 1
            else:
                written += count

            print(
                {
                    "stage": "signal_bars_backfill_done",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "rows": count,
                },
                flush=True,
            )
        except Exception as exc:
            failed += 1
            print(
                {
                    "stage": "signal_bars_backfill_failed",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "error": repr(exc),
                },
                flush=True,
            )

    print(
        {
            "stage": "signal_bars_backfill_finished",
            "symbols": len(symbols),
            "written_rows": written,
            "empty_symbols": empty,
            "failed": failed,
        },
        flush=True,
    )


if __name__ == "__main__":
    main()
