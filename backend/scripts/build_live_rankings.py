from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.duckdb import get_duckdb_connection
from app.db.repos.live_quote_repo import get_many_live_quotes, set_live_ranking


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


def _normalize_index(index: str | None) -> str:
    if not index:
        return "VNINDEX"
    upper = str(index).upper().strip()
    if upper == "HNX":
        return "HNXINDEX"
    if upper == "UPCOM":
        return "UPCOMINDEX"
    return upper


def _load_symbol_metadata() -> pd.DataFrame:
    with get_duckdb_connection() as con:
        return con.execute(
            """
            SELECT DISTINCT
                symbol,
                exchange,
                industry
            FROM screener_snapshot_latest
            WHERE UPPER(mode) = 'MID'
              AND UPPER(timeframe) = 'D'
              AND symbol IS NOT NULL
              AND TRIM(symbol) <> ''
            """
        ).df()


def _index_exchange_filter(index: str) -> set[str] | None:
    upper = _normalize_index(index)
    if upper in {"VNINDEX", "VN30", "VN30INDEX"}:
        return {"HOSE", "HSX"}
    if upper in {"HNX", "HNXINDEX"}:
        return {"HNX"}
    if upper in {"UPCOM", "UPCOMINDEX"}:
        return {"UPCOM"}
    return None


def _to_items(df: pd.DataFrame) -> list[dict]:
    items: list[dict] = []
    if df.empty:
        return items

    for _, row in df.iterrows():
        items.append(
            {
                "symbol": _safe_text(row.get("symbol")),
                "exchange": _safe_text(row.get("exchange")),
                "price": _safe_float(row.get("price")),
                "change": _safe_float(row.get("change")),
                "change_pct": _safe_float(row.get("change_pct")),
                "value": _safe_float(row.get("value")),
                "volume": _safe_int(row.get("volume")),
                "industry": _safe_text(row.get("industry")),
                "last_updated": _safe_text(row.get("last_updated")),
            }
        )
    return items


def build_live_top_movers(index: str = "VNINDEX", limit: int = 8) -> dict:
    meta_df = _load_symbol_metadata()
    if meta_df.empty:
        return {
            "index": _normalize_index(index),
            "limit": limit,
            "gainers": [],
            "losers": [],
            "top_value": [],
            "top_volume": [],
            "source": "redis",
        }

    symbols = [str(x).upper().strip() for x in meta_df["symbol"].tolist() if str(x).strip()]
    live_map = get_many_live_quotes(symbols)

    rows: list[dict] = []
    for _, row in meta_df.iterrows():
        symbol = _safe_text(row.get("symbol"))
        if not symbol:
            continue

        live = live_map.get(symbol.upper())
        if not live:
            continue

        price = _safe_float(live.get("last_price"))
        change = _safe_float(live.get("change"))
        change_pct = _safe_float(live.get("change_pct"))
        volume = _safe_int(live.get("volume"))
        value = _safe_float(live.get("value"))
        last_updated = _safe_text(live.get("snapshot_time"))

        if price is None or change_pct is None:
            continue

        rows.append(
            {
                "symbol": symbol.upper(),
                "exchange": _safe_text(live.get("exchange")) or _safe_text(row.get("exchange")),
                "price": price,
                "change": change,
                "change_pct": change_pct,
                "value": value,
                "volume": volume,
                "industry": _safe_text(row.get("industry")),
                "last_updated": last_updated,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return {
            "index": _normalize_index(index),
            "limit": limit,
            "gainers": [],
            "losers": [],
            "top_value": [],
            "top_volume": [],
            "source": "redis",
        }

    exchange_filter = _index_exchange_filter(index)
    if exchange_filter:
        df = df[df["exchange"].fillna("").str.upper().isin(exchange_filter)]

    if df.empty:
        return {
            "index": _normalize_index(index),
            "limit": limit,
            "gainers": [],
            "losers": [],
            "top_value": [],
            "top_volume": [],
            "source": "redis",
        }

    gainers_df = df.sort_values(by=["change_pct", "volume", "symbol"], ascending=[False, False, True]).head(limit)
    losers_df = df.sort_values(by=["change_pct", "volume", "symbol"], ascending=[True, False, True]).head(limit)
    top_value_df = df.sort_values(by=["value", "change_pct", "symbol"], ascending=[False, False, True]).head(limit)
    top_volume_df = df.sort_values(by=["volume", "change_pct", "symbol"], ascending=[False, False, True]).head(limit)

    return {
        "index": _normalize_index(index),
        "limit": limit,
        "gainers": _to_items(gainers_df),
        "losers": _to_items(losers_df),
        "top_value": _to_items(top_value_df),
        "top_volume": _to_items(top_volume_df),
        "source": "redis",
    }


def main() -> None:
    for index in ["VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"]:
        payload = build_live_top_movers(index=index, limit=8)
        set_live_ranking(index, payload, ttl_seconds=120)
        print(
            {
                "builder": "live_rankings",
                "index": index,
                "gainers": len(payload["gainers"]),
                "losers": len(payload["losers"]),
                "top_value": len(payload["top_value"]),
                "top_volume": len(payload["top_volume"]),
            }
        )


if __name__ == "__main__":
    main()