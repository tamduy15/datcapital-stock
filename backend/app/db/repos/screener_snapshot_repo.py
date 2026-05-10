from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Iterable

from app.db.postgres_sync import get_postgres_connection


COLUMNS = [
    "symbol",
    "snapshot_time",

    "company_name",
    "exchange",
    "industry",
    "sector",

    "mode",
    "timeframe",

    "price",
    "reference_price",
    "change_value",
    "change_pct",
    "volume",
    "avg_volume_15",
    "avg_volume_bucket",
    "is_volume_spike",

    "signal",
    "signal_code",
    "signal_side",
    "holding",
    "action",

    "entry_price",
    "stop_loss",
    "target1",
    "target2",
    "target3",
    "target4",
    "trailing_stop",

    "has_buy_today",
    "has_sell_today",
    "has_buy_5",
    "has_sell_5",
    "has_buy_10",
    "has_sell_10",
    "has_buy_20",
    "has_sell_20",
    "has_buy_60",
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

    "ma20",
    "ma50",
    "ma100",
    "ma150",
    "ma200",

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

    "macd",
    "macd_signal",
    "macd_cross_up_signal",
    "macd_above_signal",

    "bb_upper",
    "bb_middle",
    "bb_lower",
    "bb_break_upper",
    "bb_break_lower",
    "bb_touch_upper",
    "bb_touch_lower",

    "rsi",
    "rsi_ge_70",
    "rsi_le_30",

    "psar",
    "psar_cross_up",
    "price_above_psar",

    "ichimoku_span_a",
    "ichimoku_span_b",
    "price_above_ichimoku_cloud",
    "last_signal_label",
    "last_signal_time",
    "signal_snapshot_time",
]

BOOL_COLUMNS = {
    "is_volume_spike",
    "holding",
    "has_buy_today",
    "has_sell_today",
    "has_buy_5",
    "has_sell_5",
    "has_buy_10",
    "has_sell_10",
    "has_buy_20",
    "has_sell_20",
    "has_buy_60",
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

FLOAT_COLUMNS = {
    "price",
    "reference_price",
    "change_value",
    "change_pct",
    "volume",
    "avg_volume_15",
    "entry_price",
    "stop_loss",
    "target1",
    "target2",
    "target3",
    "target4",
    "trailing_stop",
    "ma20",
    "ma50",
    "ma100",
    "ma150",
    "ma200",
    "macd",
    "macd_signal",
    "bb_upper",
    "bb_middle",
    "bb_lower",
    "rsi",
    "psar",
    "ichimoku_span_a",
    "ichimoku_span_b",
}

DATETIME_COLUMNS = {
    "snapshot_time",
    "last_signal_time",
    "signal_snapshot_time",
}

TEXT_COLUMNS = set(COLUMNS) - BOOL_COLUMNS - FLOAT_COLUMNS - DATETIME_COLUMNS


def _is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        if bool(math.isnan(value)):
            return True
    except Exception:
        pass

    try:
        import pandas as pd

        if pd.isna(value):
            return True
    except Exception:
        pass

    return False


def _to_builtin(value: Any) -> Any:
    if _is_nullish(value):
        return None

    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass

    return value


def _safe_text(value: Any) -> str | None:
    value = _to_builtin(value)
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    value = _to_builtin(value)
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_bool(value: Any) -> bool:
    value = _to_builtin(value)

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


def _parse_datetime(value: Any) -> datetime | None:
    value = _to_builtin(value)

    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text = _safe_text(value)
    if not text:
        return None

    candidates = [
        text,
        text.replace("Z", "+00:00"),
        text.replace(" ", "T"),
        text.replace(" ", "T").replace("Z", "+00:00"),
    ]

    for candidate in candidates:
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            pass

    return None


def _normalize_value(column: str, value: Any) -> Any:
    if column in BOOL_COLUMNS:
        return _safe_bool(value)

    if column in FLOAT_COLUMNS:
        return _safe_float(value)

    if column in DATETIME_COLUMNS:
        return _parse_datetime(value)

    if column in TEXT_COLUMNS:
        text = _safe_text(value)

        if column == "symbol" and text:
            return text.upper()

        if column == "mode" and text:
            return text.lower()

        if column == "timeframe" and text:
            return text.upper()

        if column == "exchange" and text:
            return text.upper()

        return text

    return _to_builtin(value)


def _normalize_row(row: tuple) -> dict[str, Any]:
    if len(row) != len(COLUMNS):
        raise ValueError(
            f"screener row length mismatch: expected {len(COLUMNS)}, got {len(row)}"
        )

    item = {
        column: _normalize_value(column, row[index])
        for index, column in enumerate(COLUMNS)
    }

    if not item.get("symbol"):
        raise ValueError("screener row missing symbol")

    item["mode"] = item.get("mode") or "mid"
    item["timeframe"] = item.get("timeframe") or "D"

    return item


INSERT_SQL = f"""
INSERT INTO screener_snapshot_latest (
    {", ".join(COLUMNS)},
    updated_at
)
VALUES (
    {", ".join([f"%({column})s" for column in COLUMNS])},
    now()
)
ON CONFLICT (symbol, mode, timeframe) DO UPDATE SET
    {", ".join(
        [
            f"{column} = EXCLUDED.{column}"
            for column in COLUMNS
            if column not in {"symbol", "mode", "timeframe"}
        ]
        + ["updated_at = now()"]
    )}
"""


def upsert_screener_rows(rows: Iterable[tuple]) -> None:
    rows = list(rows)
    if not rows:
        return

    normalized_rows: list[dict[str, Any]] = []

    for idx, row in enumerate(rows):
        try:
            normalized_rows.append(_normalize_row(row))
        except Exception as exc:
            raise ValueError(f"invalid screener row at index {idx}: {exc}") from exc

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for item in normalized_rows:
                cur.execute(INSERT_SQL, item)

        con.commit()