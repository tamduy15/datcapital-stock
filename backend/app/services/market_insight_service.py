from __future__ import annotations

from typing import Any

import pandas as pd

from app.core.redis_client import redis_get_json
from app.db.duckdb import get_duckdb_connection


INSIGHT_CACHE_KEY = "dc:insights:market_insight"


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int:
    try:
        if value is None:
            return 0
        if pd.isna(value):
            return 0
        return int(value)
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


def _label_from_change(change_pct: float | None) -> str:
    if change_pct is None:
        return "Trung tính"
    if change_pct >= 1.0:
        return "Tích cực"
    if change_pct <= -0.5:
        return "Thận trọng"
    return "Trung tính"


def _summary_from_change(symbol: str, change_pct: float | None) -> str:
    if change_pct is None:
        return f"{symbol} hiện chưa có đủ dữ liệu để đánh giá."
    if change_pct >= 1.0:
        return f"{symbol} đang vận động tích cực, lực tăng hiện chiếm ưu thế."
    if change_pct <= -0.5:
        return f"{symbol} đang chịu áp lực điều chỉnh, cần ưu tiên quan sát thận trọng."
    return f"{symbol} đang dao động trung tính, thị trường chưa cho tín hiệu quá mạnh theo một phía."


def _normalize_indices(indices: list[dict]) -> list[dict]:
    out: list[dict] = []

    for item in indices or []:
        symbol = _safe_text(item.get("symbol")) or "--"
        change_pct = _safe_float(item.get("change_pct"))

        out.append(
            {
                "symbol": symbol,
                "name": _safe_text(item.get("name")),
                "last_price": _safe_float(item.get("last_price")),
                "change": _safe_float(item.get("change")),
                "change_pct": change_pct,
                "label": _label_from_change(change_pct),
                "summary": _summary_from_change(symbol, change_pct),
            }
        )

    order_map = {
        "VNINDEX": 0,
        "VN30": 1,
        "HNX": 2,
        "UPCOM": 3,
    }
    out = sorted(out, key=lambda x: order_map.get(x.get("symbol") or "", 999))
    return out


def _build_fallback_from_duckdb() -> dict:
    with get_duckdb_connection() as con:
        indices_df = con.execute(
            """
            WITH ranked AS (
              SELECT
                symbol,
                name,
                last_price,
                change,
                change_pct,
                CASE
                  WHEN UPPER(symbol) IN ('VNINDEX') THEN 'VNINDEX'
                  WHEN UPPER(symbol) IN ('VN30', 'VN30INDEX') THEN 'VN30'
                  WHEN UPPER(symbol) IN ('HNX', 'HNXINDEX') THEN 'HNX'
                  WHEN UPPER(symbol) IN ('UPCOM', 'UPCOMINDEX') THEN 'UPCOM'
                  ELSE NULL
                END AS normalized_symbol
              FROM market_index_snapshot_latest
            )
            SELECT
              normalized_symbol AS symbol,
              any_value(name) AS name,
              any_value(last_price) AS last_price,
              any_value(change) AS change,
              any_value(change_pct) AS change_pct
            FROM ranked
            WHERE normalized_symbol IS NOT NULL
            GROUP BY normalized_symbol
            """
        ).df()

        breadth_df = con.execute(
            """
            SELECT
              SUM(CASE WHEN COALESCE(q.change_pct, s.change_pct) > 0 THEN 1 ELSE 0 END) AS advancers,
              SUM(CASE WHEN COALESCE(q.change_pct, s.change_pct) < 0 THEN 1 ELSE 0 END) AS decliners,
              SUM(CASE WHEN COALESCE(q.change_pct, s.change_pct) = 0 OR COALESCE(q.change_pct, s.change_pct) IS NULL THEN 1 ELSE 0 END) AS unchanged
            FROM screener_snapshot_latest s
            LEFT JOIN quote_snapshot_latest q
              ON UPPER(q.symbol) = UPPER(s.symbol)
            WHERE UPPER(s.mode) = 'MID'
              AND UPPER(s.timeframe) = 'D'
            """
        ).df()

        screener_df = con.execute(
            """
            SELECT
              s.symbol,
              s.industry,
              COALESCE(q.change_pct, s.change_pct) AS change_pct
            FROM screener_snapshot_latest s
            LEFT JOIN quote_snapshot_latest q
              ON UPPER(q.symbol) = UPPER(s.symbol)
            WHERE UPPER(s.mode) = 'MID'
              AND UPPER(s.timeframe) = 'D'
              AND s.symbol IS NOT NULL
              AND s.industry IS NOT NULL
              AND COALESCE(q.change_pct, s.change_pct) IS NOT NULL
            """
        ).df()

    advancers = _safe_int(breadth_df.iloc[0]["advancers"]) if not breadth_df.empty else 0
    decliners = _safe_int(breadth_df.iloc[0]["decliners"]) if not breadth_df.empty else 0
    unchanged = _safe_int(breadth_df.iloc[0]["unchanged"]) if not breadth_df.empty else 0

    vnindex_change_pct = None
    if not indices_df.empty:
        vn = indices_df[indices_df["symbol"] == "VNINDEX"]
        if not vn.empty:
            vnindex_change_pct = _safe_float(vn.iloc[0]["change_pct"])

    if advancers > decliners * 1.2 and (vnindex_change_pct or 0) > 0:
        market_label = "Tích cực"
        market_summary = "Độ rộng thị trường nghiêng rõ về phía tăng, dòng tiền lan tỏa tương đối tốt."
    elif decliners > advancers * 1.2 and (vnindex_change_pct or 0) < 0:
        market_label = "Thận trọng"
        market_summary = "Số mã giảm đang chiếm ưu thế, thị trường thiên về trạng thái phòng thủ và chọn lọc."
    else:
        market_label = "Trung tính"
        market_summary = "Độ rộng thị trường chưa tạo ra ưu thế đủ rõ, phù hợp với cách tiếp cận quan sát và chọn lọc cơ hội."

    top_industries: list[dict] = []
    weak_industries: list[dict] = []

    if not screener_df.empty:
        grouped = (
            screener_df.dropna(subset=["industry", "symbol", "change_pct"])
            .groupby("industry", dropna=True)
            .agg(
                count=("symbol", "count"),
                avg_change_pct=("change_pct", "mean"),
            )
            .reset_index()
        )
        grouped = grouped[grouped["count"] >= 3]

        if not grouped.empty:
            pos_df = grouped.sort_values(by=["avg_change_pct", "count"], ascending=[False, False]).head(4)
            neg_df = grouped.sort_values(by=["avg_change_pct", "count"], ascending=[True, False]).head(4)

            for _, row in pos_df.iterrows():
                industry = _safe_text(row.get("industry"))
                if not industry:
                    continue
                subset = screener_df[screener_df["industry"] == industry].sort_values(
                    by=["change_pct", "symbol"], ascending=[False, True]
                )
                top_industries.append(
                    {
                        "industry": industry,
                        "count": _safe_int(row.get("count")),
                        "avg_change_pct": _safe_float(row.get("avg_change_pct")),
                        "symbols": [
                            {
                                "symbol": _safe_text(srow.get("symbol")),
                                "change_pct": _safe_float(srow.get("change_pct")),
                            }
                            for _, srow in subset.head(4).iterrows()
                        ],
                    }
                )

            for _, row in neg_df.iterrows():
                industry = _safe_text(row.get("industry"))
                if not industry:
                    continue
                subset = screener_df[screener_df["industry"] == industry].sort_values(
                    by=["change_pct", "symbol"], ascending=[True, True]
                )
                weak_industries.append(
                    {
                        "industry": industry,
                        "count": _safe_int(row.get("count")),
                        "avg_change_pct": _safe_float(row.get("avg_change_pct")),
                        "symbols": [
                            {
                                "symbol": _safe_text(srow.get("symbol")),
                                "change_pct": _safe_float(srow.get("change_pct")),
                            }
                            for _, srow in subset.head(4).iterrows()
                        ],
                    }
                )

    indices = []
    if not indices_df.empty:
        for _, row in indices_df.iterrows():
            indices.append(
                {
                    "symbol": _safe_text(row.get("symbol")),
                    "name": _safe_text(row.get("name")),
                    "last_price": _safe_float(row.get("last_price")),
                    "change": _safe_float(row.get("change")),
                    "change_pct": _safe_float(row.get("change_pct")),
                }
            )

    return {
        "market_view": {
            "label": market_label,
            "summary": market_summary,
        },
        "indices": _normalize_indices(indices),
        "breadth": {
            "advancers": advancers,
            "decliners": decliners,
            "unchanged": unchanged,
        },
        "top_industries": top_industries,
        "weak_industries": weak_industries,
        "source": "duckdb",
    }


def get_market_insight_payload() -> dict:
    cached = redis_get_json(INSIGHT_CACHE_KEY)
    if isinstance(cached, dict) and cached:
        result = {
            "market_view": cached.get("market_view") or {
                "label": "Trung tính",
                "summary": "Đang cập nhật dữ liệu thị trường.",
            },
            "indices": _normalize_indices(cached.get("indices") or []),
            "breadth": cached.get("breadth") or {
                "advancers": 0,
                "decliners": 0,
                "unchanged": 0,
            },
            "top_industries": cached.get("top_industries") or [],
            "weak_industries": cached.get("weak_industries") or [],
            "source": "insights+redis",
        }
        return result

    return _build_fallback_from_duckdb()