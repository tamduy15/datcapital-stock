from __future__ import annotations

import math
from typing import Any

from vnstock_data import Insights


def _is_nullish(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(math.isnan(value))
    except Exception:
        return False


def _pick(row: dict, names: list[str]) -> Any:
    for name in names:
        if name in row and not _is_nullish(row.get(name)):
            return row.get(name)
    return None


def _safe_text(value: Any) -> str | None:
    if _is_nullish(value):
        return None
    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if _is_nullish(value):
        return None
    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    if _is_nullish(value):
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def _normalize_index(index: str | None) -> str | None:
    if not index:
        return "VNINDEX"

    upper = str(index).upper().strip()

    if upper in {"ALL", "MARKET", "HOSE", "HSX"}:
        return "VNINDEX"
    if upper == "HNXINDEX":
        return "HNX"
    if upper == "UPCOMINDEX":
        return "UPCOM"

    return upper


def _df_to_records(df: Any) -> list[dict]:
    if df is None or getattr(df, "empty", False):
        return []
    return df.to_dict("records")


def _row_to_item(row: dict) -> dict:
    return {
        "symbol": _safe_text(_pick(row, ["symbol", "ticker", "code"])),
        "exchange": _safe_text(_pick(row, ["exchange", "floor", "market"])),
        "price": _safe_float(_pick(row, ["last_price", "price", "close"])),
        "change": _safe_float(_pick(row, ["price_change_1d", "change", "change_value"])),
        "change_pct": _safe_float(_pick(row, ["price_change_pct_1d", "change_pct", "changePercent"])),
        "value": _safe_float(_pick(row, ["total_value", "value", "trading_value"])),
        # Vnstock Insights ranking chưa trả volume khớp lệnh trực tiếp ở output này.
        # Dùng avg_volume_20d tạm cho nhóm volume để frontend có số hiển thị.
        "volume": _safe_int(_pick(row, ["volume", "trading_volume", "avg_volume_20d"])),
        "industry": _safe_text(_pick(row, ["industry", "icb_name", "industryName"])),
        "last_updated": _safe_text(_pick(row, ["last_updated", "snapshot_time", "time", "date"])),
    }


def _ranking_call(method_name: str, index: str | None, limit: int) -> list[dict]:
    ins = Insights()
    ranking = ins.ranking()
    method = getattr(ranking, method_name)

    kwargs: dict[str, Any] = {"limit": limit}
    normalized_index = _normalize_index(index)
    if normalized_index:
        kwargs["index"] = normalized_index

    rows = _df_to_records(method(**kwargs))

    items = []
    for row in rows:
        item = _row_to_item(row)
        if item["symbol"]:
            items.append(item)

    return items[:limit]


def get_top_movers_from_vnstock_insights(index: str | None = None, limit: int = 8) -> dict:
    market_index = (index or "VNINDEX").upper().strip()

    return {
        "index": market_index,
        "limit": limit,
        "gainers": _ranking_call("gainer", market_index, limit),
        "losers": _ranking_call("loser", market_index, limit),
        "top_value": _ranking_call("value", market_index, limit),
        "top_volume": _ranking_call("volume", market_index, limit),
    }
