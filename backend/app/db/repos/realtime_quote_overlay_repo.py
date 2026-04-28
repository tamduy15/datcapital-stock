from __future__ import annotations

from typing import Iterable

from app.db.duckdb import get_duckdb_connection


def upsert_quote_snapshot_rows(rows: Iterable[tuple]) -> None:
    rows = list(rows)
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
            row[1],  # price
            row[2],  # reference_price
            row[3],  # change_value
            row[4],  # change_pct
            row[5],  # volume
            row[6],  # snapshot_time
            row[0],  # symbol
        )
        for row in rows
    ]

    with get_duckdb_connection() as con:
        con.executemany(sql, payload)
        con.commit()