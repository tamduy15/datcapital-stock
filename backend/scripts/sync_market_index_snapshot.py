from __future__ import annotations

from datetime import datetime, UTC

from vnstock_data import Market

from app.db.duckdb import get_duckdb_connection


INDEX_MAP = [
    ("VNINDEX", "VN-Index"),
    ("VN30", "VN30"),
    ("HNXINDEX", "HNX-Index"),
    ("UPCOMINDEX", "UPCoM"),
]


def _safe_float(value):
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value):
    if value is None:
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def _pick(row, *keys):
    for key in keys:
        if key in row and row[key] is not None:
            return row[key]
    return None


def main():
    market = Market()
    rows = []

    for symbol, name in INDEX_MAP:
        try:
            df = market.index(symbol=symbol).quote()
        except Exception as exc:
            print(f"skip {symbol}: {exc}")
            continue

        if df is None or df.empty:
            print(f"skip {symbol}: empty")
            continue

        row = df.iloc[0]

        reference_price = _safe_float(_pick(row, "reference_price"))
        open_price = _safe_float(_pick(row, "open_price"))
        high_price = _safe_float(_pick(row, "high_price"))
        low_price = _safe_float(_pick(row, "low_price"))
        close_price = _safe_float(_pick(row, "close_price", "last_price"))
        volume = _safe_int(_pick(row, "total_volume", "volume"))

        change = None
        change_pct = None
        if close_price is not None and reference_price not in (None, 0):
            change = close_price - reference_price
            change_pct = (change / reference_price) * 100.0

        rows.append(
            [
                symbol,
                name,
                close_price,
                change,
                change_pct,
                open_price,
                high_price,
                low_price,
                reference_price,
                volume,
                datetime.now(UTC),
            ]
        )

        print(f"ok {symbol}: price={close_price} change_pct={change_pct}")

    with get_duckdb_connection() as con:
        con.execute("DELETE FROM market_index_snapshot_latest")

        if rows:
            con.executemany(
                """
                INSERT INTO market_index_snapshot_latest (
                    symbol, name, last_price, change, change_pct,
                    open, high, low, reference_price, volume, snapshot_time
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        con.commit()

    print(f"Done. upserted={len(rows)}")


if __name__ == "__main__":
    main()