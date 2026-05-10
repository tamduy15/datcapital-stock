from datetime import datetime, timezone
from typing import Any

import pandas as pd
from vnstock_data import Market


INDEX_SYMBOLS = [
    ("VNINDEX", "VN-Index"),
    ("VN30", "VN30"),
    ("HNXINDEX", "HNX-Index"),
    ("UPCOMINDEX", "UPCoM"),
]


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return float(value)
    except Exception:
        return None


def get_index_quote(symbol: str, display_name: str) -> dict:
    df = Market().index(symbol=symbol).quote()
    if df is None or df.empty:
        raise ValueError(f"Không lấy được dữ liệu index cho {symbol}")

    row = df.iloc[0]

    reference_price = _safe_float(row.get("reference_price"))
    close_price = _safe_float(row.get("close_price"))
    open_price = _safe_float(row.get("open_price"))
    high_price = _safe_float(row.get("high_price"))
    low_price = _safe_float(row.get("low_price"))
    total_volume = row.get("total_volume")

    change = None
    change_pct = None
    if reference_price not in (None, 0) and close_price is not None:
        change = close_price - reference_price
        change_pct = (change / reference_price) * 100

    return {
        "symbol": symbol,
        "name": display_name,
        "last_price": close_price,
        "change": change,
        "change_pct": change_pct,
        "open": open_price,
        "high": high_price,
        "low": low_price,
        "reference_price": reference_price,
        "volume": int(total_volume) if total_volume is not None and not pd.isna(total_volume) else None,
        "snapshot_time": datetime.now(timezone.utc).isoformat(),
    }


def get_dashboard_indices() -> list[dict]:
    results = []
    for symbol, display_name in INDEX_SYMBOLS:
        results.append(get_index_quote(symbol, display_name))
    return results