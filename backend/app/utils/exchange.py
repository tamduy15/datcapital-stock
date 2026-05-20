from __future__ import annotations

from typing import Any


EXCHANGE_MAP = {
    # DNSE / market ids
    "STO": "HOSE",
    "HSX": "HOSE",
    "HOSE": "HOSE",

    "STX": "HNX",
    "HNX": "HNX",

    "UPX": "UPCOM",
    "UPC": "UPCOM",
    "UPCOM": "UPCOM",

    # Common variants
    "HNXINDEX": "HNX",
    "UPCOMINDEX": "UPCOM",
}


def normalize_exchange(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip().upper()

    if not text:
        return None

    return EXCHANGE_MAP.get(text, text)
