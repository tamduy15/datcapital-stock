from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import redis
from dotenv import load_dotenv

from app.db.postgres_sync import get_postgres_connection


def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parents[3]
    env_path = backend_dir / ".env"

    if env_path.exists():
        load_dotenv(env_path)

    load_dotenv()


def _redis_client():
    _load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _to_iso(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")

    return str(value)


def _to_datetime(value: Any) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text = str(value).strip()

    for candidate in [
        text,
        text.replace("Z", "+00:00"),
        text.replace(" ", "T"),
        text.replace(" ", "T").replace("Z", "+00:00"),
    ]:
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            pass

    return datetime.now(timezone.utc)


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    number = _safe_float(value)
    if number is None:
        return None

    try:
        return int(number)
    except Exception:
        return None


def _quote_payload_from_row(row: tuple) -> dict | None:
    if len(row) != 12:
        raise ValueError(f"quote row length mismatch: expected 12, got {len(row)}")

    symbol = str(row[0] or "").strip().upper()
    if not symbol:
        return None

    return {
        "symbol": symbol,
        "exchange": str(row[1]).strip().upper() if row[1] else None,
        "price": _safe_float(row[2]),
        "last_price": _safe_float(row[2]),
        "change": _safe_float(row[3]),
        "change_value": _safe_float(row[3]),
        "change_pct": _safe_float(row[4]),
        "open": _safe_float(row[5]),
        "high": _safe_float(row[6]),
        "low": _safe_float(row[7]),
        "reference_price": _safe_float(row[8]),
        "volume": _safe_int(row[9]),
        "last_volume": _safe_int(row[9]),
        "value": _safe_float(row[10]),
        "snapshot_time": _to_iso(row[11]),
        "updated_at": _to_iso(row[11]),
        "source": "realtime_overlay",
    }


def upsert_quote_snapshot_rows(rows: Iterable[tuple]) -> None:
    rows = list(rows)
    if not rows:
        return

    client = _redis_client()
    pipe = client.pipeline()

    written = 0

    for row in rows:
        payload = _quote_payload_from_row(row)
        if not payload:
            continue

        symbol = payload["symbol"]
        pipe.setex(f"dc:quote:{symbol}", 300, json.dumps(payload, ensure_ascii=False))
        written += 1

    if written:
        pipe.execute()


def apply_realtime_overlay_to_screener(rows: Iterable[tuple]) -> None:
    """
    rows:
      (
        symbol,
        last_price,
        reference_price,
        change_value,
        change_pct,
        volume,
        snapshot_time,
      )
    """
    rows = list(rows)
    if not rows:
        return

    payload = []

    for row in rows:
        if len(row) != 7:
            raise ValueError(f"screener overlay row length mismatch: expected 7, got {len(row)}")

        symbol = str(row[0] or "").strip().upper()
        if not symbol:
            continue

        payload.append(
            {
                "symbol": symbol,
                "price": _safe_float(row[1]),
                "reference_price": _safe_float(row[2]),
                "change_value": _safe_float(row[3]),
                "change_pct": _safe_float(row[4]),
                "volume": _safe_int(row[5]),
                "snapshot_time": _to_datetime(row[6]),
            }
        )

    if not payload:
        return

    sql = """
    UPDATE screener_snapshot_latest
    SET
        price = COALESCE(%(price)s, price),
        reference_price = COALESCE(%(reference_price)s, reference_price),
        change_value = COALESCE(%(change_value)s, change_value),
        change_pct = COALESCE(%(change_pct)s, change_pct),
        volume = COALESCE(%(volume)s, volume),
        snapshot_time = %(snapshot_time)s,
        updated_at = now()
    WHERE UPPER(symbol) = UPPER(%(symbol)s)
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for item in payload:
                cur.execute(sql, item)

        con.commit()