from __future__ import annotations

from typing import Any

import pandas as pd
from vnstock_data import Insights

from app.core.redis_client import redis_set_json


CACHE_KEY = "dc:insights:market_insight"
INDEX_SYMBOLS = ["VNINDEX", "VN30", "HNX", "UPCOM"]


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


def _safe_int(value: Any) -> int:
    if value is None:
        return 0
    try:
        if pd.isna(value):
            return 0
    except Exception:
        pass
    try:
        return int(float(value))
    except Exception:
        return 0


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


def _normalize_screener_df(df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict] = []

    if df is None or df.empty:
        return pd.DataFrame(columns=["symbol", "industry", "change_pct", "exchange"])

    for _, row in df.iterrows():
        symbol = _safe_text(_pick(row, "ticker", "code", "symbol"))
        industry = _safe_text(
            _pick(
                row,
                "industry",
                "industry_name",
                "icb_name3",
                "sector",
                "group_name",
            )
        )
        change_pct = _safe_float(
            _pick(
                row,
                "change_pct",
                "pct_change",
                "percent_change",
                "price_change_pct",
            )
        )
        exchange = _safe_text(_pick(row, "exchange", "market", "floor"))

        if not symbol:
            continue

        rows.append(
            {
                "symbol": symbol,
                "industry": industry,
                "change_pct": change_pct,
                "exchange": exchange,
            }
        )

    return pd.DataFrame(rows)


def _normalize_index_df(df: pd.DataFrame, symbol: str) -> dict:
    if df is None or df.empty:
        return {
            "symbol": symbol,
            "name": symbol,
            "last_price": None,
            "change": None,
            "change_pct": None,
        }

    row = df.iloc[-1]

    return {
        "symbol": symbol,
        "name": _safe_text(_pick(row, "name", "index_name")) or symbol,
        "last_price": _safe_float(_pick(row, "close", "close_price", "index", "value", "last_price")),
        "change": _safe_float(_pick(row, "change", "change_value", "delta")),
        "change_pct": _safe_float(_pick(row, "change_pct", "pct_change", "percent_change")),
    }


def _label_from_market(advancers: int, decliners: int, vnindex_change_pct: float | None) -> tuple[str, str]:
    if advancers > decliners * 1.2 and (vnindex_change_pct or 0) > 0:
        return (
            "Tích cực",
            "Độ rộng thị trường nghiêng rõ về phía tăng, dòng tiền lan tỏa tương đối tốt.",
        )
    if decliners > advancers * 1.2 and (vnindex_change_pct or 0) < 0:
        return (
            "Thận trọng",
            "Số mã giảm đang chiếm ưu thế, thị trường thiên về trạng thái phòng thủ và chọn lọc.",
        )
    return (
        "Trung tính",
        "Độ rộng thị trường chưa tạo ra ưu thế đủ rõ, phù hợp với cách tiếp cận quan sát và chọn lọc cơ hội.",
    )


def _build_industry_leaders(df: pd.DataFrame, positive: bool, limit_industries: int = 4) -> list[dict]:
    if df.empty:
        return []

    work = df.dropna(subset=["industry", "symbol", "change_pct"]).copy()
    if work.empty:
        return []

    grouped = (
        work.groupby("industry", dropna=True)
        .agg(
            count=("symbol", "count"),
            avg_change_pct=("change_pct", "mean"),
        )
        .reset_index()
    )

    grouped = grouped[grouped["count"] >= 3]
    if grouped.empty:
        return []

    grouped = grouped.sort_values(
        by=["avg_change_pct", "count"],
        ascending=[not positive, False],
    ).head(limit_industries)

    out: list[dict] = []

    for _, row in grouped.iterrows():
        industry = _safe_text(row.get("industry"))
        if not industry:
            continue

        subset = work[work["industry"] == industry].copy()
        subset = subset.sort_values(
            by=["change_pct", "symbol"],
            ascending=[not positive, True],
        )

        symbols = []
        for _, srow in subset.head(4).iterrows():
            symbols.append(
                {
                    "symbol": _safe_text(srow.get("symbol")),
                    "change_pct": _safe_float(srow.get("change_pct")),
                }
            )

        out.append(
            {
                "industry": industry,
                "count": _safe_int(row.get("count")),
                "avg_change_pct": _safe_float(row.get("avg_change_pct")),
                "symbols": symbols,
            }
        )

    return out


def main() -> None:
    ins = Insights()

    screener_df = ins.screener().filter()
    screener_norm = _normalize_screener_df(screener_df)

    advancers = 0
    decliners = 0
    unchanged = 0

    if not screener_norm.empty:
        advancers = int((screener_norm["change_pct"] > 0).sum())
        decliners = int((screener_norm["change_pct"] < 0).sum())
        unchanged = int(
            screener_norm["change_pct"].isna().sum() +
            (screener_norm["change_pct"] == 0).sum()
        )

    indices: list[dict] = []
    for symbol in INDEX_SYMBOLS:
        try:
            df = ins.ranking().gainer(index=symbol, limit=1)
            # Chi dung de co 1 touchpoint provider neu can; khong dung cho chi so
            _ = df
        except Exception:
            pass

    # Tam thoi dung quote index snapshot logic nhe hon:
    # neu sau nay provider co API index insight ro hon, se doi sang nguon do.
    # O day chi can payload hop le cho market insight.
    for symbol in INDEX_SYMBOLS:
        indices.append(
            {
                "symbol": symbol,
                "name": symbol,
                "last_price": None,
                "change": None,
                "change_pct": None,
            }
        )

    vnindex_change_pct = None
    market_label, market_summary = _label_from_market(
        advancers=advancers,
        decliners=decliners,
        vnindex_change_pct=vnindex_change_pct,
    )

    payload = {
        "market_view": {
            "label": market_label,
            "summary": market_summary,
        },
        "indices": indices,
        "breadth": {
            "advancers": advancers,
            "decliners": decliners,
            "unchanged": unchanged,
        },
        "top_industries": _build_industry_leaders(screener_norm, positive=True, limit_industries=4),
        "weak_industries": _build_industry_leaders(screener_norm, positive=False, limit_industries=4),
        "source": "insights",
    }

    redis_set_json(CACHE_KEY, payload, ex=180)
    print(
        {
            "sync": "industry_insight",
            "breadth": payload["breadth"],
            "top_industries": len(payload["top_industries"]),
            "weak_industries": len(payload["weak_industries"]),
        }
    )


if __name__ == "__main__":
    main()