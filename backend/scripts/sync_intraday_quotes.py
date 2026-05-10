from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd
from vnstock_data import Market

from app.db.duckdb import get_duckdb_connection
from app.services.hot_universe_service import get_hot_hose_symbols


INDEX_SYMBOLS = ["VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"]
DEFAULT_LIMIT = 80


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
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


def _pick(row: pd.Series | dict[str, Any] | None, *keys: str):
    if row is None:
        return None

    for key in keys:
        try:
            if isinstance(row, dict):
                if key in row and row[key] is not None:
                    return row[key]
            else:
                if key in row and row[key] is not None:
                    value = row[key]
                    try:
                        if pd.isna(value):
                            continue
                    except Exception:
                        pass
                    return value
        except Exception:
            continue
    return None


def _normalize_price(value: Any) -> float | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    if raw > 1000:
        return raw / 1000.0
    return raw


def _normalize_exchange(value: Any) -> str | None:
    text = str(value).strip().upper() if value is not None else ""
    if not text:
        return None
    if text == "HSX":
        return "HOSE"
    return text


def _load_symbol_quote(market: Market, symbol: str) -> tuple | None:
    try:
        df = market.equity(symbol).quote()
    except Exception as exc:
        print(f"[sync_intraday_quotes] quote failed {symbol}: {exc}")
        return None

    if df is None or df.empty:
        return None

    row = df.iloc[0]

    exchange = _normalize_exchange(_pick(row, "exchange", "listed_exchange"))
    last_price = _normalize_price(_pick(row, "close_price", "last_price", "price"))
    reference_price = _normalize_price(_pick(row, "reference_price"))
    open_price = _normalize_price(_pick(row, "open_price"))
    high_price = _normalize_price(_pick(row, "high_price"))
    low_price = _normalize_price(_pick(row, "low_price"))
    volume = _safe_int(_pick(row, "total_volume", "volume"))
    value = None
    if last_price is not None and volume is not None:
        value = last_price * volume

    change_value = None
    change_pct = None
    if last_price is not None and reference_price not in (None, 0):
        change_value = last_price - reference_price
        change_pct = (change_value / reference_price) * 100.0

    snapshot_time = datetime.now()

    return (
        symbol.upper(),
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


def _load_index_quote(market: Market, symbol: str) -> tuple | None:
    try:
        df = market.index(symbol=symbol).quote()
    except Exception as exc:
        print(f"[sync_intraday_quotes] index failed {symbol}: {exc}")
        return None

    if df is None or df.empty:
        return None

    row = df.iloc[0]

    last_price = _normalize_price(_pick(row, "close_price", "last_price", "price"))
    reference_price = _normalize_price(_pick(row, "reference_price"))
    open_price = _normalize_price(_pick(row, "open_price"))
    high_price = _normalize_price(_pick(row, "high_price"))
    low_price = _normalize_price(_pick(row, "low_price"))
    volume = _safe_int(_pick(row, "total_volume", "volume"))

    change_value = None
    change_pct = None
    if last_price is not None and reference_price not in (None, 0):
        change_value = last_price - reference_price
        change_pct = (change_value / reference_price) * 100.0

    snapshot_time = datetime.now()

    return (
        symbol.upper(),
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


def _upsert_quotes(rows: list[tuple]) -> None:
    if not rows:
        return

    with get_duckdb_connection() as con:
        con.executemany(
            """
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
            """,
            rows,
        )
        con.commit()


def _upsert_indices(rows: list[tuple]) -> None:
    if not rows:
        return

    with get_duckdb_connection() as con:
        con.executemany(
            """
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
            """,
            rows,
        )
        con.commit()


def main(limit: int = DEFAULT_LIMIT) -> None:
    market = Market()

    symbols = get_hot_hose_symbols(limit=limit)
    print(
        {
            "sync_type": "intraday_quotes",
            "symbol_count": len(symbols),
            "sample": symbols[:20],
        }
    )

    quote_rows: list[tuple] = []
    for symbol in symbols:
        row = _load_symbol_quote(market, symbol)
        if row:
            quote_rows.append(row)

    index_rows: list[tuple] = []
    for symbol in INDEX_SYMBOLS:
        row = _load_index_quote(market, symbol)
        if row:
            index_rows.append(row)

    _upsert_quotes(quote_rows)
    _upsert_indices(index_rows)

    print(
        {
            "quotes_upserted": len(quote_rows),
            "indices_upserted": len(index_rows),
        }
    )


if __name__ == "__main__":
    main()