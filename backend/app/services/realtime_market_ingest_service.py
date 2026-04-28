from __future__ import annotations

from datetime import datetime
from typing import Any

from app.db.duckdb import get_duckdb_connection
from pathlib import Path
import shutil
import time

def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    try:
        return int(raw)
    except Exception:
        return None


def _pick_existing(row: dict, *keys: str):
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def _normalize_price(value: Any) -> float | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    if raw > 1000:
        return raw / 1000.0
    return raw


def _resolve_realtime_db_path() -> str:
    return "data/realtime/market_data.db"

def _resolve_realtime_snapshot_path() -> str:
    return "data/realtime/market_data_snapshot.db"


def _create_realtime_db_snapshot(max_retries: int = 5, sleep_seconds: float = 0.5) -> str:
    source = Path(_resolve_realtime_db_path())
    target = Path(_resolve_realtime_snapshot_path())

    if not source.exists():
        raise FileNotFoundError(f"Realtime DB not found: {source}")

    target.parent.mkdir(parents=True, exist_ok=True)

    last_error: Exception | None = None
    for _ in range(max_retries):
        try:
            shutil.copy2(source, target)
            return str(target)
        except Exception as exc:
            last_error = exc
            time.sleep(sleep_seconds)

    raise RuntimeError(f"Cannot snapshot realtime DB: {last_error}")

def _fetch_latest_stockps_rows(limit: int | None = None) -> list[dict]:
    db_path = _create_realtime_db_snapshot()

    sql = """
    WITH latest AS (
      SELECT *
      FROM realtime_db.market_data_stockps
      QUALIFY ROW_NUMBER() OVER (
        PARTITION BY symbol
        ORDER BY COALESCE(ts, timestamp, time, created_at) DESC
      ) = 1
    )
    SELECT *
    FROM latest
    """

    if limit:
        sql += f" LIMIT {int(limit)}"

    with get_duckdb_connection() as con:
        con.execute(f"ATTACH '{db_path}' AS realtime_db")
        df = con.execute(sql).df()
        con.execute("DETACH realtime_db")

    return df.to_dict(orient="records")


def _fetch_latest_index_rows() -> list[dict]:
    db_path = _create_realtime_db_snapshot()

    sql = """
    WITH latest AS (
      SELECT *
      FROM realtime_db.market_data_index
      QUALIFY ROW_NUMBER() OVER (
        PARTITION BY symbol
        ORDER BY COALESCE(ts, timestamp, time, created_at) DESC
      ) = 1
    )
    SELECT *
    FROM latest
    """

    with get_duckdb_connection() as con:
        con.execute(f"ATTACH '{db_path}' AS realtime_db")
        df = con.execute(sql).df()
        con.execute("DETACH realtime_db")

    return df.to_dict(orient="records")


def _build_quote_row(row: dict) -> tuple | None:
    symbol = str(_pick_existing(row, "symbol", "code") or "").strip().upper()
    if not symbol:
        return None

    exchange = _pick_existing(row, "exchange")
    last_price = _normalize_price(
        _pick_existing(row, "last_price", "match_price", "close_price", "price", "close")
    )
    reference_price = _normalize_price(_pick_existing(row, "reference_price", "ref_price", "reference"))
    open_price = _normalize_price(_pick_existing(row, "open_price", "open"))
    high_price = _normalize_price(_pick_existing(row, "high_price", "high"))
    low_price = _normalize_price(_pick_existing(row, "low_price", "low"))
    volume = _safe_int(_pick_existing(row, "total_volume", "volume", "match_volume"))

    change_value = None
    change_pct = None
    if last_price is not None and reference_price not in (None, 0):
        change_value = last_price - reference_price
        change_pct = (change_value / reference_price) * 100.0

    value = None
    if last_price is not None and volume is not None:
        value = last_price * volume

    snapshot_time = datetime.now()

    return (
        symbol,
        exchange,
        last_price,
        change_value,
        change_pct,
        open_price,
        high_price,
        low_price,
        reference_price,
        volume,
        value,
        snapshot_time,
    )


def _build_screener_overlay_row(row: dict) -> tuple | None:
    symbol = str(_pick_existing(row, "symbol", "code") or "").strip().upper()
    if not symbol:
        return None

    last_price = _normalize_price(
        _pick_existing(row, "last_price", "match_price", "close_price", "price", "close")
    )
    reference_price = _normalize_price(_pick_existing(row, "reference_price", "ref_price", "reference"))
    volume = _safe_int(_pick_existing(row, "total_volume", "volume", "match_volume"))

    change_value = None
    change_pct = None
    if last_price is not None and reference_price not in (None, 0):
        change_value = last_price - reference_price
        change_pct = (change_value / reference_price) * 100.0

    snapshot_time = datetime.now()

    return (
        symbol,
        last_price,
        reference_price,
        change_value,
        change_pct,
        volume,
        snapshot_time,
    )


def _build_index_row(row: dict) -> tuple | None:
    symbol = str(_pick_existing(row, "symbol", "code") or "").strip().upper()
    if not symbol:
        return None

    last_price = _normalize_price(
        _pick_existing(row, "last_price", "match_price", "close_price", "price", "close")
    )
    reference_price = _normalize_price(_pick_existing(row, "reference_price", "ref_price", "reference"))
    open_price = _normalize_price(_pick_existing(row, "open_price", "open"))
    high_price = _normalize_price(_pick_existing(row, "high_price", "high"))
    low_price = _normalize_price(_pick_existing(row, "low_price", "low"))
    volume = _safe_int(_pick_existing(row, "total_volume", "volume"))

    change_value = None
    change_pct = None
    if last_price is not None and reference_price not in (None, 0):
        change_value = last_price - reference_price
        change_pct = (change_value / reference_price) * 100.0

    snapshot_time = datetime.now()

    return (
        symbol,
        None,
        last_price,
        change_value,
        change_pct,
        open_price,
        high_price,
        low_price,
        reference_price,
        volume,
        snapshot_time,
    )


def _upsert_quote_snapshot(rows: list[tuple]) -> None:
    if not rows:
        return

    sql = """
    INSERT OR REPLACE INTO quote_snapshot_latest (
      symbol,
      exchange,
      last_price,
      change,
      change_pct,
      open,
      high,
      low,
      reference_price,
      volume,
      value,
      snapshot_time
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    with get_duckdb_connection() as con:
        con.executemany(sql, rows)
        con.commit()


def _apply_quote_overlay_to_screener(rows: list[tuple]) -> None:
    if not rows:
        return

    sql = """
    UPDATE screener_snapshot_latest
    SET
      price = ?,
      reference_price = ?,
      change_value = ?,
      change_pct = ?,
      volume = ?,
      snapshot_time = ?
    WHERE symbol = ?
    """

    payload = [
        (
            row[1],
            row[2],
            row[3],
            row[4],
            row[5],
            row[6],
            row[0],
        )
        for row in rows
    ]

    with get_duckdb_connection() as con:
        con.executemany(sql, payload)
        con.commit()


def _upsert_market_index_snapshot(rows: list[tuple]) -> None:
    if not rows:
        return

    sql = """
    INSERT OR REPLACE INTO market_index_snapshot_latest (
      symbol,
      name,
      last_price,
      change,
      change_pct,
      open,
      high,
      low,
      reference_price,
      volume,
      snapshot_time
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """

    with get_duckdb_connection() as con:
        con.executemany(sql, rows)
        con.commit()


def ingest_realtime_market_data(stock_limit: int | None = None) -> dict:
    stockps_rows = _fetch_latest_stockps_rows(limit=stock_limit)
    index_rows = _fetch_latest_index_rows()

    quote_rows = [x for x in (_build_quote_row(row) for row in stockps_rows) if x]
    screener_overlay_rows = [x for x in (_build_screener_overlay_row(row) for row in stockps_rows) if x]
    market_index_rows = [x for x in (_build_index_row(row) for row in index_rows) if x]

    _upsert_quote_snapshot(quote_rows)
    _apply_quote_overlay_to_screener(screener_overlay_rows)
    _upsert_market_index_snapshot(market_index_rows)

    return {
        "ok": True,
        "stockps_rows": len(stockps_rows),
        "quote_upserted": len(quote_rows),
        "screener_overlay_updated": len(screener_overlay_rows),
        "index_upserted": len(market_index_rows),
    }