from __future__ import annotations

from typing import Any

import pandas as pd
from vnstock_data import Insights

from app.db.repos.live_quote_repo import set_live_ranking


INDEXES = ["VNINDEX", "HNXINDEX", "UPCOMINDEX", "VN30"]
DEFAULT_LIMIT = 10

# Luu them cac key phu de frontend/dashboard co the dung chung
KEY_MAP = {
    "gainers": "gainer",
    "losers": "loser",
    "top_value": "value",
    "top_volume": "volume",
}


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    try:
        return int(raw)
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    text = str(value).strip()
    return text or None


def _normalize_index(index: str) -> str:
    upper = str(index).upper().strip()
    if upper == "HNX":
        return "HNXINDEX"
    if upper == "UPCOM":
        return "UPCOMINDEX"
    return upper


def _to_provider_index(index: str) -> str:
    upper = _normalize_index(index)
    if upper == "HNXINDEX":
        return "HNX"
    if upper == "UPCOMINDEX":
        return "UPCOM"
    return upper


def _pick(row: pd.Series, *keys: str):
    for key in keys:
        if key in row:
            value = row[key]
            try:
                if pd.isna(value):
                    continue
            except Exception:
                pass
            return value
    return None


def _normalize_ranking_df(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty:
        return []

    items: list[dict] = []

    for _, row in df.iterrows():
        symbol = _safe_text(
            _pick(row, "code", "ticker", "symbol")
        )
        if not symbol:
            continue

        exchange = _safe_text(
            _pick(row, "exchange", "market", "floor")
        )

        price = _safe_float(
            _pick(row, "price", "close", "close_price", "match_price")
        )

        change = _safe_float(
            _pick(row, "change", "change_value", "price_change", "delta")
        )

        change_pct = _safe_float(
            _pick(row, "change_pct", "pct_change", "percent_change", "changePercent")
        )

        volume = _safe_int(
            _pick(row, "volume", "match_volume", "matched_volume", "total_volume")
        )

        value = _safe_float(
            _pick(row, "value", "match_value", "matched_value", "total_value")
        )

        industry = _safe_text(
            _pick(row, "industry", "industry_name", "sector", "group_name")
        )

        foreign_buy = _safe_int(
            _pick(row, "foreign_buy", "foreign_buy_volume", "foreignBuy")
        )

        foreign_sell = _safe_int(
            _pick(row, "foreign_sell", "foreign_sell_volume", "foreignSell")
        )

        item = {
            "symbol": symbol,
            "exchange": exchange,
            "price": price,
            "change": change,
            "change_pct": change_pct,
            "volume": volume,
            "value": value,
            "industry": industry,
            "foreign_buy_volume": foreign_buy,
            "foreign_sell_volume": foreign_sell,
        }
        items.append(item)

    return items


def _call_ranking(ins: Insights, method_name: str, index: str, limit: int) -> list[dict]:
    provider_index = _to_provider_index(index)
    ranking = ins.ranking()
    method = getattr(ranking, method_name)
    df = method(index=provider_index, limit=limit)
    return _normalize_ranking_df(df)


def build_payload_for_index(index: str, limit: int = DEFAULT_LIMIT) -> dict:
    ins = Insights()
    normalized_index = _normalize_index(index)

    gainers = _call_ranking(ins, "gainer", normalized_index, limit)
    losers = _call_ranking(ins, "loser", normalized_index, limit)
    top_value = _call_ranking(ins, "value", normalized_index, limit)
    top_volume = _call_ranking(ins, "volume", normalized_index, limit)

    payload = {
        "index": normalized_index,
        "limit": limit,
        "gainers": gainers,
        "losers": losers,
        "top_value": top_value,
        "top_volume": top_volume,
        "source": "insights",
    }

    return payload


def main(limit: int = DEFAULT_LIMIT) -> None:
    for index in INDEXES:
        try:
            payload = build_payload_for_index(index=index, limit=limit)
            set_live_ranking(index, payload, ttl_seconds=180)
            print(
                {
                    "sync": "insights_rankings",
                    "index": index,
                    "gainers": len(payload["gainers"]),
                    "losers": len(payload["losers"]),
                    "top_value": len(payload["top_value"]),
                    "top_volume": len(payload["top_volume"]),
                }
            )
        except Exception as exc:
            print(
                {
                    "sync": "insights_rankings",
                    "index": index,
                    "status": "error",
                    "error": str(exc),
                }
            )


if __name__ == "__main__":
    main()