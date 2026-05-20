from __future__ import annotations

import argparse
import math
from datetime import datetime
from typing import Any

from vnstock_data import Market

from app.db.repos.live_quote_repo import set_live_index


INDEX_SPECS = [
    {
        "redis_symbol": "VNINDEX",
        "vnstock_symbol": "VNINDEX",
        "name": "VN-Index",
    },
    {
        "redis_symbol": "VN30",
        "vnstock_symbol": "VN30",
        "name": "VN30",
    },
    {
        "redis_symbol": "HNX",
        "vnstock_symbol": "HNXINDEX",
        "name": "HNX-Index",
    },
    {
        "redis_symbol": "UPCOM",
        "vnstock_symbol": "UPCOMINDEX",
        "name": "UPCoM-Index",
    },
]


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
        return float(value)
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if _is_nullish(value):
        return None

    text = str(value).strip()
    return text or None


def _df_first_record(df: Any) -> dict | None:
    if df is None or getattr(df, "empty", False):
        return None

    rows = df.to_dict("records")
    return rows[0] if rows else None


def _round_number(value: Any, digits: int = 2) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None
    return round(number, digits)


def _build_index_payload(
    *,
    redis_symbol: str,
    name: str,
    row: dict,
) -> dict:
    close_price = _safe_float(row.get("close_price"))
    reference_price = _safe_float(row.get("reference_price"))

    change = None
    change_pct = None

    if close_price is not None and reference_price not in (None, 0):
        change = close_price - reference_price
        change_pct = change / reference_price * 100

    return {
        "symbol": redis_symbol,
        "name": name,
        "last_price": _round_number(close_price, 2),
        "price": _round_number(close_price, 2),
        "change": _round_number(change, 2),
        "change_value": _round_number(change, 2),
        "change_pct": _round_number(change_pct, 2),
        "reference_price": _round_number(reference_price, 2),
        "open": _round_number(row.get("open_price"), 2),
        "high": _round_number(row.get("high_price"), 2),
        "low": _round_number(row.get("low_price"), 2),
        "volume": _safe_float(row.get("total_volume")),
        "snapshot_time": datetime.now().isoformat(timespec="seconds"),
        "source": "vnstock_market_quote",
        "vnstock_symbol": _safe_text(row.get("symbol")),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ttl", type=int, default=300)
    args = parser.parse_args()

    mkt = Market()

    written = 0
    failed = 0

    for spec in INDEX_SPECS:
        redis_symbol = spec["redis_symbol"]
        vnstock_symbol = spec["vnstock_symbol"]
        name = spec["name"]

        try:
            df = mkt.quote([vnstock_symbol])
            row = _df_first_record(df)

            if not row or "close_price" not in row:
                failed += 1
                print(f"[index sync] empty/invalid data {vnstock_symbol}: {row}")
                continue

            payload = _build_index_payload(
                redis_symbol=redis_symbol,
                name=name,
                row=row,
            )

            set_live_index(redis_symbol, payload, ttl_seconds=args.ttl)

            written += 1
            print(
                f"[index sync] {redis_symbol}: "
                f"last={payload['last_price']} "
                f"change={payload['change']} "
                f"change_pct={payload['change_pct']}"
            )
        except Exception as exc:
            failed += 1
            print(f"[index sync] failed {redis_symbol}/{vnstock_symbol}: {exc}")

    print(f"Redis indices written: {written}")
    print(f"Failed: {failed}")


if __name__ == "__main__":
    main()
