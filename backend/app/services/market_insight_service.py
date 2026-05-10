from __future__ import annotations

from typing import Any

from app.core.redis_client import redis_get_json
from app.db.postgres_sync import get_postgres_connection
from app.db.repos.live_quote_repo import get_many_live_quotes


INSIGHT_CACHE_KEY = "dc:insights:market_insight"


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int:
    if value is None:
        return 0

    try:
        return int(float(value))
    except Exception:
        return 0


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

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

    return sorted(out, key=lambda x: order_map.get(x.get("symbol") or "", 999))


def _load_indices_from_redis() -> list[dict]:
    candidates = [
        ("VNINDEX", "VNINDEX"),
        ("VN30", "VN30"),
        ("HNXINDEX", "HNX"),
        ("UPCOMINDEX", "UPCOM"),
    ]

    quote_map = get_many_live_quotes([item[0] for item in candidates])

    indices: list[dict] = []

    for source_symbol, display_symbol in candidates:
        quote = quote_map.get(source_symbol) or {}

        if not quote:
            continue

        indices.append(
            {
                "symbol": display_symbol,
                "name": display_symbol,
                "last_price": _safe_float(
                    quote.get("last_price")
                    or quote.get("price")
                    or quote.get("close_price")
                ),
                "change": _safe_float(
                    quote.get("change")
                    or quote.get("change_value")
                ),
                "change_pct": _safe_float(quote.get("change_pct")),
            }
        )

    return _normalize_indices(indices)


def _load_screener_rows() -> list[dict]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    symbol,
                    industry,
                    exchange,
                    price,
                    change_value,
                    change_pct,
                    volume
                FROM screener_snapshot_latest
                WHERE UPPER(mode) = 'MID'
                  AND UPPER(timeframe) = 'D'
                  AND symbol IS NOT NULL
                  AND TRIM(symbol) <> ''
                """
            )
            rows = cur.fetchall()

    return [dict(row) for row in rows]


def _apply_quote_overlay(rows: list[dict]) -> list[dict]:
    symbols = [
        str(row.get("symbol") or "").strip().upper()
        for row in rows
        if row.get("symbol")
    ]

    quote_map = get_many_live_quotes(symbols)

    out: list[dict] = []

    for row in rows:
        symbol = str(row.get("symbol") or "").strip().upper()
        quote = quote_map.get(symbol) or {}

        change_pct = _safe_float(quote.get("change_pct"))
        if change_pct is None:
            change_pct = _safe_float(row.get("change_pct"))

        price = _safe_float(quote.get("price") or quote.get("last_price"))
        if price is None:
            price = _safe_float(row.get("price"))

        volume = _safe_float(quote.get("volume") or quote.get("last_volume"))
        if volume is None:
            volume = _safe_float(row.get("volume"))

        out.append(
            {
                "symbol": symbol,
                "industry": _safe_text(row.get("industry")),
                "exchange": _safe_text(row.get("exchange")) or _safe_text(quote.get("exchange")),
                "price": price,
                "change_value": _safe_float(quote.get("change_value") or quote.get("change")),
                "change_pct": change_pct,
                "volume": volume,
            }
        )

    return out


def _build_breadth(rows: list[dict]) -> dict:
    advancers = 0
    decliners = 0
    unchanged = 0

    for row in rows:
        change_pct = _safe_float(row.get("change_pct"))

        if change_pct is None or change_pct == 0:
            unchanged += 1
        elif change_pct > 0:
            advancers += 1
        else:
            decliners += 1

    return {
        "advancers": advancers,
        "decliners": decliners,
        "unchanged": unchanged,
    }


def _build_market_view(breadth: dict, indices: list[dict]) -> dict:
    advancers = _safe_int(breadth.get("advancers"))
    decliners = _safe_int(breadth.get("decliners"))

    vnindex_change_pct = None
    for item in indices:
        if item.get("symbol") == "VNINDEX":
            vnindex_change_pct = _safe_float(item.get("change_pct"))
            break

    if advancers > decliners * 1.2 and (vnindex_change_pct or 0) > 0:
        return {
            "label": "Tích cực",
            "summary": "Độ rộng thị trường nghiêng rõ về phía tăng, dòng tiền lan tỏa tương đối tốt.",
        }

    if decliners > advancers * 1.2 and (vnindex_change_pct or 0) < 0:
        return {
            "label": "Thận trọng",
            "summary": "Số mã giảm đang chiếm ưu thế, thị trường thiên về trạng thái phòng thủ và chọn lọc.",
        }

    return {
        "label": "Trung tính",
        "summary": "Độ rộng thị trường chưa tạo ra ưu thế đủ rõ, phù hợp với cách tiếp cận quan sát và chọn lọc cơ hội.",
    }


def _build_industries(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    grouped: dict[str, list[dict]] = {}

    for row in rows:
        industry = _safe_text(row.get("industry"))
        symbol = _safe_text(row.get("symbol"))
        change_pct = _safe_float(row.get("change_pct"))

        if not industry or not symbol or change_pct is None:
            continue

        grouped.setdefault(industry, []).append(
            {
                "symbol": symbol,
                "change_pct": change_pct,
            }
        )

    industry_rows: list[dict] = []

    for industry, symbols in grouped.items():
        if len(symbols) < 3:
            continue

        avg_change_pct = sum(item["change_pct"] for item in symbols) / len(symbols)

        industry_rows.append(
            {
                "industry": industry,
                "count": len(symbols),
                "avg_change_pct": avg_change_pct,
                "symbols": symbols,
            }
        )

    top_industries: list[dict] = []
    weak_industries: list[dict] = []

    for row in sorted(
        industry_rows,
        key=lambda item: (item["avg_change_pct"], item["count"]),
        reverse=True,
    )[:4]:
        symbols = sorted(
            row["symbols"],
            key=lambda item: (item["change_pct"], item["symbol"]),
            reverse=True,
        )[:4]

        top_industries.append(
            {
                "industry": row["industry"],
                "count": row["count"],
                "avg_change_pct": row["avg_change_pct"],
                "symbols": symbols,
            }
        )

    for row in sorted(
        industry_rows,
        key=lambda item: (item["avg_change_pct"], -item["count"]),
    )[:4]:
        symbols = sorted(
            row["symbols"],
            key=lambda item: (item["change_pct"], item["symbol"]),
        )[:4]

        weak_industries.append(
            {
                "industry": row["industry"],
                "count": row["count"],
                "avg_change_pct": row["avg_change_pct"],
                "symbols": symbols,
            }
        )

    return top_industries, weak_industries


def _build_fallback_from_postgres() -> dict:
    indices = _load_indices_from_redis()

    rows = _apply_quote_overlay(_load_screener_rows())

    breadth = _build_breadth(rows)
    market_view = _build_market_view(breadth, indices)
    top_industries, weak_industries = _build_industries(rows)

    return {
        "market_view": market_view,
        "indices": indices,
        "breadth": breadth,
        "top_industries": top_industries,
        "weak_industries": weak_industries,
        "source": "postgres+redis",
    }


def get_market_insight_payload() -> dict:
    cached = redis_get_json(INSIGHT_CACHE_KEY)

    if isinstance(cached, dict) and cached:
        return {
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

    return _build_fallback_from_postgres()