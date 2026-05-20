from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.duckdb import get_duckdb_connection
from app.db.postgres_sync import get_postgres_connection


TEXT_COLUMNS = {
    "symbol",
    "mode",
    "timeframe",
    "company_name",
    "industry",
    "exchange",
    "signal",
    "signal_code",
    "signal_side",
    "action",
    "last_signal_label",
    "avg_volume_bucket",
}

FLOAT_COLUMNS = {
    "price",
    "change_value",
    "change_pct",
    "volume",
    "entry_price",
    "target1",
    "target2",
    "target3",
    "stop_loss",
}

DATETIME_COLUMNS = {
    "last_signal_time",
    "snapshot_time",
}

BOOL_COLUMNS = {
    "holding",
    "has_buy_today",
    "has_buy_5",
    "has_buy_10",
    "has_buy_20",
    "has_buy_60",
    "has_sell_today",
    "has_sell_5",
    "has_sell_10",
    "has_sell_20",
    "has_sell_60",
    "is_week_high",
    "is_week_low",
    "is_month_high",
    "is_month_low",
    "is_quarter_high",
    "is_quarter_low",
    "is_six_month_high",
    "is_six_month_low",
    "is_year_high",
    "is_year_low",
    "is_all_time_high",
    "is_all_time_low",
    "is_volume_spike",
    "ma50_cross_up_ma200",
    "ma50_above_ma200",
    "price_cross_up_ma20",
    "price_above_ma20",
    "price_cross_up_ma50",
    "price_above_ma50",
    "price_cross_up_ma100",
    "price_above_ma100",
    "price_cross_up_ma200",
    "price_above_ma200",
    "macd_cross_up_signal",
    "macd_above_signal",
    "bb_break_upper",
    "bb_break_lower",
    "bb_touch_upper",
    "bb_touch_lower",
    "rsi_ge_70",
    "rsi_le_30",
    "psar_cross_up",
    "price_above_psar",
    "price_above_ichimoku_cloud",
}

ALL_COLUMNS = [
    "symbol",
    "mode",
    "timeframe",
    "company_name",
    "industry",
    "exchange",
    "price",
    "change_value",
    "change_pct",
    "volume",
    "signal",
    "signal_code",
    "signal_side",
    "action",
    "entry_price",
    "target1",
    "target2",
    "target3",
    "stop_loss",
    "holding",
    "last_signal_label",
    "last_signal_time",
    "has_buy_today",
    "has_buy_5",
    "has_buy_10",
    "has_buy_20",
    "has_buy_60",
    "has_sell_today",
    "has_sell_5",
    "has_sell_10",
    "has_sell_20",
    "has_sell_60",
    "is_week_high",
    "is_week_low",
    "is_month_high",
    "is_month_low",
    "is_quarter_high",
    "is_quarter_low",
    "is_six_month_high",
    "is_six_month_low",
    "is_year_high",
    "is_year_low",
    "is_all_time_high",
    "is_all_time_low",
    "avg_volume_bucket",
    "is_volume_spike",
    "ma50_cross_up_ma200",
    "ma50_above_ma200",
    "price_cross_up_ma20",
    "price_above_ma20",
    "price_cross_up_ma50",
    "price_above_ma50",
    "price_cross_up_ma100",
    "price_above_ma100",
    "price_cross_up_ma200",
    "price_above_ma200",
    "macd_cross_up_signal",
    "macd_above_signal",
    "bb_break_upper",
    "bb_break_lower",
    "bb_touch_upper",
    "bb_touch_lower",
    "rsi_ge_70",
    "rsi_le_30",
    "psar_cross_up",
    "price_above_psar",
    "price_above_ichimoku_cloud",
    "snapshot_time",
]


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "t"}
    try:
        return bool(int(value))
    except Exception:
        return bool(value)


def _parse_datetime(value: Any):
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text = _safe_text(value)
    if not text:
        return None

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

    return None


def _normalize_value(column: str, value: Any):
    if column in TEXT_COLUMNS:
        return _safe_text(value)

    if column in FLOAT_COLUMNS:
        return _safe_float(value)

    if column in BOOL_COLUMNS:
        return _safe_bool(value)

    if column in DATETIME_COLUMNS:
        return _parse_datetime(value)

    return value


def _duckdb_table_exists() -> bool:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.tables
            WHERE table_name = 'screener_snapshot_latest'
            """
        ).fetchone()

    return bool(row and row[0])


def _duckdb_columns() -> set[str]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'screener_snapshot_latest'
            """
        ).fetchall()

    return {str(row[0]) for row in rows}


def _load_rows() -> list[dict]:
    available_columns = _duckdb_columns()

    selected_columns = [col for col in ALL_COLUMNS if col in available_columns]
    if "symbol" not in selected_columns:
        raise RuntimeError("DuckDB screener_snapshot_latest missing symbol column")

    sql = f"""
        SELECT {", ".join(selected_columns)}
        FROM screener_snapshot_latest
    """

    with get_duckdb_connection() as con:
        result = con.execute(sql)
        result_columns = [desc[0] for desc in result.description]
        raw_rows = [dict(zip(result_columns, row)) for row in result.fetchall()]

    rows = []

    for raw in raw_rows:
        symbol = _safe_text(raw.get("symbol"))
        if not symbol:
            continue

        item = {}

        for column in ALL_COLUMNS:
            if column in raw:
                item[column] = _normalize_value(column, raw.get(column))
            else:
                if column in BOOL_COLUMNS:
                    item[column] = False
                else:
                    item[column] = None

        item["symbol"] = symbol.upper()
        item["mode"] = (_safe_text(item.get("mode")) or "mid").lower()
        item["timeframe"] = (_safe_text(item.get("timeframe")) or "D").upper()

        rows.append(item)

    return rows


def _upsert_rows(rows: list[dict]) -> int:
    if not rows:
        return 0

    columns = ALL_COLUMNS

    insert_columns = columns + ["updated_at"]
    value_sql = ", ".join([f"%({column})s" for column in columns] + ["now()"])

    update_columns = [
        column
        for column in columns
        if column not in {"symbol", "mode", "timeframe"}
    ]

    update_sql = ", ".join(
        [f"{column} = EXCLUDED.{column}" for column in update_columns]
        + ["updated_at = now()"]
    )

    sql = f"""
        INSERT INTO screener_snapshot_latest (
            {", ".join(insert_columns)}
        )
        VALUES (
            {value_sql}
        )
        ON CONFLICT (symbol, mode, timeframe) DO UPDATE SET
            {update_sql}
    """

    imported = 0

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for row in rows:
                cur.execute(sql, row)
                imported += 1

        con.commit()

    return imported


def main() -> None:
    if not _duckdb_table_exists():
        print("DuckDB table screener_snapshot_latest not found")
        return

    rows = _load_rows()
    imported = _upsert_rows(rows)

    print(f"Rows loaded from DuckDB: {len(rows)}")
    print(f"Rows imported to PostgreSQL: {imported}")


if __name__ == "__main__":
    main()
