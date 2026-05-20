from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import duckdb

from app.core.config import get_settings


INDEX_EXCHANGE_MAP = {
    "VNINDEX": ("HSX", "HOSE"),
    "VN30": ("HSX", "HOSE"),
    "HNXINDEX": ("HNX",),
    "UPCOMINDEX": ("UPCOM",),
}


def is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(math.isnan(value))
    except Exception:
        return False


def safe_float(value: Any) -> float | None:
    if is_nullish(value):
        return None

    try:
        return float(value)
    except Exception:
        return None


def safe_int(value: Any) -> int | None:
    if is_nullish(value):
        return None

    try:
        return int(float(value))
    except Exception:
        return None


def safe_text(value: Any) -> str | None:
    if is_nullish(value):
        return None

    text = str(value).strip()
    return text or None


def row_to_item(row: dict) -> dict:
    return {
        "symbol": safe_text(row.get("symbol")),
        "exchange": safe_text(row.get("exchange")),
        "price": safe_float(row.get("price")),
        "change": safe_float(row.get("change")),
        "change_pct": safe_float(row.get("change_pct")),
        "value": safe_float(row.get("value")),
        "volume": safe_int(row.get("volume")),
        "industry": safe_text(row.get("industry")),
        "last_updated": safe_text(row.get("last_updated")),
    }


def load_rows(con: duckdb.DuckDBPyConnection, index: str) -> list[dict]:
    exchanges = INDEX_EXCHANGE_MAP.get(index.upper())

    exchange_sql = ""
    params: list[Any] = []

    if exchanges:
        placeholders = ",".join(["?"] * len(exchanges))
        exchange_sql = f"AND UPPER(COALESCE(s.exchange, '')) IN ({placeholders})"
        params.extend(exchanges)

    sql = f"""
        SELECT
            s.symbol,
            COALESCE(q.exchange, s.exchange) AS exchange,
            COALESCE(q.last_price, s.price) AS price,
            COALESCE(q.change, s.change_value) AS change,
            COALESCE(q.change_pct, s.change_pct) AS change_pct,
            COALESCE(
                q.value,
                COALESCE(q.last_price, s.price, 0) * COALESCE(q.volume, s.volume, 0)
            ) AS value,
            COALESCE(q.volume, s.volume) AS volume,
            s.industry,
            COALESCE(q.snapshot_time, s.snapshot_time) AS last_updated
        FROM screener_snapshot_latest s
        LEFT JOIN quote_snapshot_latest q
          ON UPPER(q.symbol) = UPPER(s.symbol)
        WHERE UPPER(s.mode) = 'MID'
          AND UPPER(s.timeframe) = 'D'
          AND s.symbol IS NOT NULL
          AND TRIM(s.symbol) <> ''
          {exchange_sql}
    """

    result = con.execute(sql, params)
    columns = [desc[0] for desc in result.description]
    return [dict(zip(columns, row)) for row in result.fetchall()]


def sort_float(row: dict, key: str, default: float = 0) -> float:
    value = safe_float(row.get(key))
    return default if value is None else value


def sort_int(row: dict, key: str, default: int = 0) -> int:
    value = safe_int(row.get(key))
    return default if value is None else value


def build_for_index(con: duckdb.DuckDBPyConnection, index: str, limit: int = 20) -> dict:
    rows = load_rows(con, index)

    gainers = sorted(
        rows,
        key=lambda row: (
            -sort_float(row, "change_pct"),
            -sort_int(row, "volume"),
            safe_text(row.get("symbol")) or "",
        ),
    )[:limit]

    losers = sorted(
        rows,
        key=lambda row: (
            sort_float(row, "change_pct"),
            -sort_int(row, "volume"),
            safe_text(row.get("symbol")) or "",
        ),
    )[:limit]

    top_value = sorted(
        rows,
        key=lambda row: (
            -sort_float(row, "value"),
            -sort_float(row, "change_pct"),
            safe_text(row.get("symbol")) or "",
        ),
    )[:limit]

    top_volume = sorted(
        rows,
        key=lambda row: (
            -sort_int(row, "volume"),
            -sort_float(row, "change_pct"),
            safe_text(row.get("symbol")) or "",
        ),
    )[:limit]

    return {
        "index": index,
        "gainers": [row_to_item(row) for row in gainers],
        "losers": [row_to_item(row) for row in losers],
        "top_value": [row_to_item(row) for row in top_value],
        "top_volume": [row_to_item(row) for row in top_volume],
    }


def main() -> None:
    settings = get_settings()
    db_path = Path(settings.duckdb_path)
    snapshot_dir = db_path.parent / "snapshots"
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    output_path = snapshot_dir / "dashboard_top_movers.json"
    tmp_path = output_path.with_suffix(".json.tmp")

    payload = {
        "by_index": {},
    }

    con = duckdb.connect(str(db_path), read_only=True)
    try:
        con.execute("PRAGMA threads=1")

        for index in ["VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"]:
            payload["by_index"][index] = build_for_index(con, index=index, limit=20)
    finally:
        con.close()

    with tmp_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)

    tmp_path.replace(output_path)

    print(f"Wrote {output_path}")
    for index, data in payload["by_index"].items():
        print(
            index,
            "gainers:", len(data["gainers"]),
            "losers:", len(data["losers"]),
            "top_value:", len(data["top_value"]),
            "top_volume:", len(data["top_volume"]),
        )


if __name__ == "__main__":
    main()
