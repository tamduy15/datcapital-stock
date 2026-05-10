from __future__ import annotations

import argparse
import math
from datetime import datetime
from typing import Any

from vnstock_data import Insights

from app.db.repos.live_quote_repo import set_live_ranking


def _is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(math.isnan(value))
    except Exception:
        return False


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


def _pick(row: dict, names: list[str]) -> Any:
    for name in names:
        if name in row and not _is_nullish(row.get(name)):
            return row.get(name)
    return None


def _normalize_index(index: str) -> str:
    upper = str(index or "VNINDEX").upper().strip()

    if upper in {"HOSE", "HSX"}:
        return "VNINDEX"

    if upper == "HNXINDEX":
        return "HNX"

    if upper == "UPCOMINDEX":
        return "UPCOM"

    return upper


def _display_index(index: str) -> str:
    upper = str(index or "VNINDEX").upper().strip()

    if upper == "HNX":
        return "HNXINDEX"

    if upper == "UPCOM":
        return "UPCOMINDEX"

    return upper


def _df_to_records(df: Any) -> list[dict]:
    if df is None or getattr(df, "empty", False):
        return []

    return df.to_dict("records")


def _row_to_item(row: dict) -> dict:
    symbol = _pick(row, ["symbol", "ticker", "code", "stock_code", "stockCode"])
    exchange = _pick(row, ["exchange", "floor", "market", "exchangeName"])

    price = _pick(
        row,
        ["last_price", "price", "lastPrice", "close", "match_price", "matchPrice"],
    )

    change = _pick(
        row,
        ["price_change_1d", "change", "change_value", "changeValue", "price_change", "priceChange"],
    )

    change_pct = _pick(
        row,
        ["price_change_pct_1d", "change_pct", "changePercent", "change_percent", "pct_change", "percent"],
    )

    value = _pick(
        row,
        ["total_value", "value", "trading_value", "tradingValue", "match_value", "matchValue"],
    )

    volume = _pick(
        row,
        ["volume", "trading_volume", "tradingVolume", "match_volume", "matchVolume", "avg_volume_20d"],
    )

    industry = _pick(row, ["industry", "icb_name", "industryName"])
    last_updated = _pick(row, ["last_updated", "snapshot_time", "time", "tradingDate", "date"])

    return {
        "symbol": _safe_text(symbol),
        "exchange": _safe_text(exchange),
        "price": _safe_float(price),
        "change": _safe_float(change),
        "change_pct": _safe_float(change_pct),
        "value": _safe_float(value),
        "volume": _safe_int(volume),
        "industry": _safe_text(industry),
        "last_updated": _safe_text(last_updated),
    }


def _ranking_call(method_name: str, index: str, limit: int) -> list[dict]:
    ins = Insights()
    ranking = ins.ranking()
    method = getattr(ranking, method_name)

    vnstock_index = _normalize_index(index)

    kwargs: dict[str, Any] = {
        "limit": limit,
    }

    if vnstock_index:
        kwargs["index"] = vnstock_index

    df = method(**kwargs)
    rows = _df_to_records(df)

    items = []
    for row in rows:
        item = _row_to_item(row)
        if item.get("symbol"):
            items.append(item)

    return items[:limit]


def build_payload(index: str, limit: int) -> dict:
    display_index = _display_index(index)

    return {
        "index": display_index,
        "limit": limit,
        "source": "vnstock_insights_ranking",
        "snapshot_time": datetime.now().isoformat(timespec="seconds"),
        "gainers": _ranking_call("gainer", index, limit),
        "losers": _ranking_call("loser", index, limit),
        "top_value": _ranking_call("value", index, limit),
        "top_volume": _ranking_call("volume", index, limit),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--indices", default="VNINDEX,HNX,UPCOM")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--ttl", type=int, default=300)
    args = parser.parse_args()

    indices = [
        item.strip().upper()
        for item in args.indices.split(",")
        if item.strip()
    ]

    for index in indices:
        try:
            payload = build_payload(index=index, limit=args.limit)
            redis_index = _display_index(index)

            set_live_ranking(redis_index, payload, ttl_seconds=args.ttl)

            print(
                f"[top movers] {redis_index}: "
                f"gainers={len(payload['gainers'])}, "
                f"losers={len(payload['losers'])}, "
                f"value={len(payload['top_value'])}, "
                f"volume={len(payload['top_volume'])}"
            )
        except Exception as exc:
            print(f"[top movers] failed {index}: {exc}")


if __name__ == "__main__":
    main()
