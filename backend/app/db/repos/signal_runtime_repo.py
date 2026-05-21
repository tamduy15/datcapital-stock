from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from app.db.postgres_sync import get_postgres_connection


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
    if number != number:
        return None
    return number


def _safe_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "t"}
    return bool(value)


def _normalize_symbol(symbol: Any) -> str:
    return str(symbol or "").strip().upper()


def _normalize_mode(mode: Any = None) -> str:
    value = str(mode or "mid").strip().lower()
    return "short" if value == "short" else "mid"


def _normalize_timeframe(timeframe: Any = None) -> str:
    value = str(timeframe or "D").strip().upper()
    return value if value in {"D", "W", "M"} else "D"


def _parse_date(value: Any) -> date | None:
    text = _safe_text(value)
    if not text:
        return None

    try:
        return datetime.fromisoformat(text[:10]).date()
    except Exception:
        return None


def _parse_datetime(value: Any) -> datetime | None:
    text = _safe_text(value)
    if not text:
        return None

    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        try:
            return datetime.fromisoformat(text[:19])
        except Exception:
            return None


def _row_to_dict(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None

    out = dict(row)

    for key, value in list(out.items()):
        if isinstance(value, (datetime, date)):
            out[key] = value.isoformat()

    raw_payload = out.get("raw_payload")
    if isinstance(raw_payload, str):
        try:
            out["raw_payload"] = json.loads(raw_payload)
        except Exception:
            pass

    return out


def upsert_signal_runtime(
    symbol: str,
    payload: dict[str, Any],
    *,
    mode: str = "mid",
    timeframe: str = "D",
    is_live: bool = True,
) -> None:
    clean_symbol = _normalize_symbol(symbol or payload.get("symbol"))
    if not clean_symbol:
        return

    clean_mode = _normalize_mode(mode or payload.get("mode"))
    clean_timeframe = _normalize_timeframe(timeframe or payload.get("timeframe"))

    signal_status = _safe_text(
        payload.get("signal_status")
        or payload.get("status")
        or payload.get("system_signal_status")
    )

    signal_label = _safe_text(
        payload.get("label")
        or payload.get("system_signal_label")
        or payload.get("signal")
    )

    price = _safe_float(payload.get("price") or payload.get("last_price"))
    last_price = _safe_float(payload.get("last_price") or payload.get("price"))

    latest_signal_time = _parse_datetime(
        payload.get("latest_signal_time")
        or payload.get("last_signal_time")
    )

    raw_payload = json.dumps(payload, ensure_ascii=False, default=str)

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO public.signal_runtime_latest (
                    symbol, mode, timeframe,

                    price, last_price, reference_price,
                    change_value, change_pct, volume,

                    signal, signal_status, signal_code, signal_side, signal_label,

                    system_signal, system_signal_label, system_signal_status,

                    event_signal_code, event_signal_side, event_signal_date,

                    latest_signal_code, latest_signal_side, latest_signal_time,

                    candle_state, candle_is_green,
                    action, recommendation,

                    holding, entry_price, stop_loss, trailing_stop,
                    target1, target2, target3, target4,

                    signal_date, signal_snapshot_time, snapshot_time,
                    source, is_live, is_provisional,
                    raw_payload, updated_at
                )
                VALUES (
                    %(symbol)s, %(mode)s, %(timeframe)s,

                    %(price)s, %(last_price)s, %(reference_price)s,
                    %(change_value)s, %(change_pct)s, %(volume)s,

                    %(signal)s, %(signal_status)s, %(signal_code)s, %(signal_side)s, %(signal_label)s,

                    %(system_signal)s, %(system_signal_label)s, %(system_signal_status)s,

                    %(event_signal_code)s, %(event_signal_side)s, %(event_signal_date)s,

                    %(latest_signal_code)s, %(latest_signal_side)s, %(latest_signal_time)s,

                    %(candle_state)s, %(candle_is_green)s,
                    %(action)s, %(recommendation)s,

                    %(holding)s, %(entry_price)s, %(stop_loss)s, %(trailing_stop)s,
                    %(target1)s, %(target2)s, %(target3)s, %(target4)s,

                    %(signal_date)s, %(signal_snapshot_time)s, %(snapshot_time)s,
                    %(source)s, %(is_live)s, %(is_provisional)s,
                    %(raw_payload)s::jsonb, now()
                )
                ON CONFLICT (symbol, mode, timeframe)
                DO UPDATE SET
                    price = COALESCE(EXCLUDED.price, signal_runtime_latest.price),
                    last_price = COALESCE(EXCLUDED.last_price, signal_runtime_latest.last_price),
                    reference_price = COALESCE(EXCLUDED.reference_price, signal_runtime_latest.reference_price),
                    change_value = COALESCE(EXCLUDED.change_value, signal_runtime_latest.change_value),
                    change_pct = COALESCE(EXCLUDED.change_pct, signal_runtime_latest.change_pct),
                    volume = COALESCE(EXCLUDED.volume, signal_runtime_latest.volume),

                    signal = COALESCE(EXCLUDED.signal, signal_runtime_latest.signal),
                    signal_status = COALESCE(EXCLUDED.signal_status, signal_runtime_latest.signal_status),
                    signal_code = COALESCE(EXCLUDED.signal_code, signal_runtime_latest.signal_code),
                    signal_side = EXCLUDED.signal_side,
                    signal_label = COALESCE(EXCLUDED.signal_label, signal_runtime_latest.signal_label),

                    system_signal = COALESCE(EXCLUDED.system_signal, signal_runtime_latest.system_signal),
                    system_signal_label = COALESCE(EXCLUDED.system_signal_label, signal_runtime_latest.system_signal_label),
                    system_signal_status = COALESCE(EXCLUDED.system_signal_status, signal_runtime_latest.system_signal_status),

                    event_signal_code = EXCLUDED.event_signal_code,
                    event_signal_side = EXCLUDED.event_signal_side,
                    event_signal_date = EXCLUDED.event_signal_date,

                    latest_signal_code = COALESCE(EXCLUDED.latest_signal_code, signal_runtime_latest.latest_signal_code),
                    latest_signal_side = COALESCE(EXCLUDED.latest_signal_side, signal_runtime_latest.latest_signal_side),
                    latest_signal_time = COALESCE(EXCLUDED.latest_signal_time, signal_runtime_latest.latest_signal_time),

                    candle_state = COALESCE(EXCLUDED.candle_state, signal_runtime_latest.candle_state),
                    candle_is_green = COALESCE(EXCLUDED.candle_is_green, signal_runtime_latest.candle_is_green),
                    action = COALESCE(EXCLUDED.action, signal_runtime_latest.action),
                    recommendation = COALESCE(EXCLUDED.recommendation, signal_runtime_latest.recommendation),

                    holding = COALESCE(EXCLUDED.holding, signal_runtime_latest.holding),
                    entry_price = COALESCE(EXCLUDED.entry_price, signal_runtime_latest.entry_price),
                    stop_loss = COALESCE(EXCLUDED.stop_loss, signal_runtime_latest.stop_loss),
                    trailing_stop = COALESCE(EXCLUDED.trailing_stop, signal_runtime_latest.trailing_stop),
                    target1 = COALESCE(EXCLUDED.target1, signal_runtime_latest.target1),
                    target2 = COALESCE(EXCLUDED.target2, signal_runtime_latest.target2),
                    target3 = COALESCE(EXCLUDED.target3, signal_runtime_latest.target3),
                    target4 = COALESCE(EXCLUDED.target4, signal_runtime_latest.target4),

                    signal_date = COALESCE(EXCLUDED.signal_date, signal_runtime_latest.signal_date),
                    signal_snapshot_time = COALESCE(EXCLUDED.signal_snapshot_time, signal_runtime_latest.signal_snapshot_time),
                    snapshot_time = COALESCE(EXCLUDED.snapshot_time, signal_runtime_latest.snapshot_time),
                    source = COALESCE(EXCLUDED.source, signal_runtime_latest.source),
                    is_live = EXCLUDED.is_live,
                    is_provisional = EXCLUDED.is_provisional,
                    raw_payload = EXCLUDED.raw_payload,
                    updated_at = now()
                """,
                {
                    "symbol": clean_symbol,
                    "mode": clean_mode,
                    "timeframe": clean_timeframe,

                    "price": price,
                    "last_price": last_price,
                    "reference_price": _safe_float(payload.get("reference_price")),
                    "change_value": _safe_float(payload.get("change_value") or payload.get("change")),
                    "change_pct": _safe_float(payload.get("change_pct")),
                    "volume": _safe_float(payload.get("volume")),

                    "signal": _safe_text(payload.get("signal")),
                    "signal_status": signal_status,
                    "signal_code": _safe_text(payload.get("signal_code")),
                    "signal_side": _safe_text(payload.get("signal_side") or payload.get("side")),
                    "signal_label": signal_label,

                    "system_signal": _safe_text(payload.get("system_signal")),
                    "system_signal_label": _safe_text(payload.get("system_signal_label")),
                    "system_signal_status": _safe_text(payload.get("system_signal_status")),

                    "event_signal_code": _safe_text(payload.get("event_signal_code")),
                    "event_signal_side": _safe_text(payload.get("event_signal_side")),
                    "event_signal_date": _parse_date(payload.get("event_signal_date")),

                    "latest_signal_code": _safe_text(payload.get("latest_signal_code") or payload.get("last_signal_code")),
                    "latest_signal_side": _safe_text(payload.get("latest_signal_side") or payload.get("last_signal_side")),
                    "latest_signal_time": latest_signal_time,

                    "candle_state": _safe_text(payload.get("candle_state")),
                    "candle_is_green": _safe_bool(payload.get("candle_is_green")),

                    "action": _safe_text(payload.get("action")),
                    "recommendation": _safe_text(payload.get("recommendation")),

                    "holding": _safe_bool(payload.get("holding")),
                    "entry_price": _safe_float(payload.get("entry_price")),
                    "stop_loss": _safe_float(payload.get("stop_loss")),
                    "trailing_stop": _safe_float(payload.get("trailing_stop")),
                    "target1": _safe_float(payload.get("target1")),
                    "target2": _safe_float(payload.get("target2")),
                    "target3": _safe_float(payload.get("target3")),
                    "target4": _safe_float(payload.get("target4")),

                    "signal_date": _parse_date(payload.get("signal_date")),
                    "signal_snapshot_time": _parse_datetime(payload.get("signal_snapshot_time")),
                    "snapshot_time": _parse_datetime(payload.get("snapshot_time")),
                    "source": _safe_text(payload.get("source")),
                    "is_live": is_live,
                    "is_provisional": bool(payload.get("is_provisional", True)),
                    "raw_payload": raw_payload,
                },
            )

        con.commit()


def get_signal_runtime(
    symbol: str,
    *,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, Any] | None:
    clean_symbol = _normalize_symbol(symbol)
    if not clean_symbol:
        return None

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT *
                FROM public.signal_runtime_latest
                WHERE symbol = %(symbol)s
                  AND mode = %(mode)s
                  AND timeframe = %(timeframe)s
                LIMIT 1
                """,
                {
                    "symbol": clean_symbol,
                    "mode": _normalize_mode(mode),
                    "timeframe": _normalize_timeframe(timeframe),
                },
            )
            return _row_to_dict(cur.fetchone())


def get_many_signal_runtime(
    symbols: list[str],
    *,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, dict[str, Any]]:
    clean_symbols: list[str] = []
    seen: set[str] = set()

    for raw in symbols:
        symbol = _normalize_symbol(raw)
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        clean_symbols.append(symbol)

    if not clean_symbols:
        return {}

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT *
                FROM public.signal_runtime_latest
                WHERE symbol = ANY(%(symbols)s)
                  AND mode = %(mode)s
                  AND timeframe = %(timeframe)s
                """,
                {
                    "symbols": clean_symbols,
                    "mode": _normalize_mode(mode),
                    "timeframe": _normalize_timeframe(timeframe),
                },
            )
            rows = cur.fetchall()

    out: dict[str, dict[str, Any]] = {}

    for row in rows:
        item = _row_to_dict(row)
        if not item:
            continue
        symbol = _normalize_symbol(item.get("symbol"))
        if symbol:
            out[symbol] = item

    return out