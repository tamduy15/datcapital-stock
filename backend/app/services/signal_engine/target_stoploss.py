from __future__ import annotations

import math


STOPLOSS_PCT = -0.07
TARGET_1_PCT = 0.10
TARGET_2_PCT = 0.15
TARGET_3_PCT = 0.25
TARGET_4_PCT = 0.40


def _normalize_number(value: float | None) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except Exception:
        return None

    if math.isnan(number) or math.isinf(number):
        return None

    return number


def build_trade_levels(entry_price: float | None) -> dict:
    entry = _normalize_number(entry_price)

    if entry is None or entry <= 0:
        return {
            "entry_price": None,
            "stop_loss": None,
            "target1": None,
            "target2": None,
            "target3": None,
            "target4": None,
        }

    return {
        "entry_price": round(entry, 4),
        "stop_loss": round(entry * (1 + STOPLOSS_PCT), 4),
        "target1": round(entry * (1 + TARGET_1_PCT), 4),
        "target2": round(entry * (1 + TARGET_2_PCT), 4),
        "target3": round(entry * (1 + TARGET_3_PCT), 4),
        "target4": round(entry * (1 + TARGET_4_PCT), 4),
    }