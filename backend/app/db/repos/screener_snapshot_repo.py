from __future__ import annotations

from typing import Iterable

from app.db.duckdb import get_duckdb_connection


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

UPSERT_SQL = f"""
INSERT OR REPLACE INTO screener_snapshot_latest (
  {", ".join(COLUMNS)}
)
VALUES (
  {", ".join(["?"] * len(COLUMNS))}
)
"""


def upsert_screener_rows(rows: Iterable[tuple]) -> None:
    rows = list(rows)
    if not rows:
        return

    expected = len(COLUMNS)

    bad_rows = []
    for idx, row in enumerate(rows[:10]):
        actual = len(row)
        if actual != expected:
            bad_rows.append((idx, actual))

    if bad_rows:
        sample = bad_rows[0]
        raise ValueError(
            f"screener row length mismatch: expected {expected}, got {sample[1]} at row index {sample[0]}"
        )

    with get_duckdb_connection() as con:
        con.executemany(UPSERT_SQL, rows)
        con.commit()