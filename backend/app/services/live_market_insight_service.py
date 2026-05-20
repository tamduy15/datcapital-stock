from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.db.repos.company_master_repo import get_many_company_master, list_company_master_symbols
from app.db.repos.live_quote_repo import get_many_live_quotes, get_live_index


INDEX_SYMBOLS = [
    ("VNINDEX", "VNINDEX", ["VNINDEX"]),
    ("VN30", "VN30", ["VN30", "VN30INDEX"]),
    ("HNX", "HNX", ["HNXINDEX", "HNX"]),
    ("UPCOM", "UPCOM", ["UPCOMINDEX", "UPCOM"]),
]


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None

    try:
        return int(float(value))
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _pick(payload: dict, *keys: str):
    for key in keys:
        value = payload.get(key)
        if value is not None:
            return value

    return None


def _classify_change(change_pct: float | None) -> str:
    if change_pct is None:
        return "unchanged"

    if change_pct > 0:
        return "up"

    if change_pct < 0:
        return "down"

    return "unchanged"


def _build_indices() -> list[dict]:
    index_specs = [
        ("VNINDEX", "VNINDEX"),
        ("VN30", "VN30"),
        ("HNX", "HNX"),
        ("UPCOM", "UPCOM"),
    ]

    rows: list[dict] = []

    for redis_symbol, display_symbol in index_specs:
        quote = get_live_index(redis_symbol) or {}

        if not quote:
            continue

        last_price = _safe_float(
            _pick(quote, "last_price", "price", "close_price", "close")
        )

        if last_price is None:
            continue

        change_value = _safe_float(
            _pick(quote, "change", "change_value")
        )

        change_pct = _safe_float(
            _pick(quote, "change_pct", "changePercent", "percent_change")
        )

        rows.append(
            {
                "symbol": display_symbol,
                "name": _safe_text(quote.get("name")) or display_symbol,
                "last_price": last_price,
                "change": change_value,
                "change_pct": change_pct,
                "open": _safe_float(_pick(quote, "open", "open_price")),
                "high": _safe_float(_pick(quote, "high", "high_price")),
                "low": _safe_float(_pick(quote, "low", "low_price")),
                "reference_price": _safe_float(quote.get("reference_price")),
                "volume": _safe_int(_pick(quote, "volume", "last_volume", "total_volume")),
                "snapshot_time": _safe_text(_pick(quote, "snapshot_time", "updated_at")),
            }
        )

    order = {
        "VNINDEX": 0,
        "VN30": 1,
        "HNX": 2,
        "UPCOM": 3,
    }

    return sorted(rows, key=lambda item: order.get(item.get("symbol") or "", 999))

    
async def get_live_market_insight_payload(limit_symbols: int | None = None) -> dict:
    indices = _build_indices()

    symbols = await list_company_master_symbols(limit=limit_symbols)
    if not symbols:
        return {
            "market_view": {
                "label": "Trung tính",
                "summary": "Chưa có dữ liệu mã cổ phiếu.",
            },
            "indices": indices,
            "breadth": {
                "advancers": 0,
                "decliners": 0,
                "unchanged": 0,
                "total": 0,
            },
            "top_industries": [],
            "weak_industries": [],
        }

    company_map = await get_many_company_master(symbols)
    quote_map = get_many_live_quotes(symbols)

    advancers = 0
    decliners = 0
    unchanged = 0

    industry_stats: dict[str, dict] = defaultdict(
        lambda: {
            "industry": None,
            "total": 0,
            "advancers": 0,
            "decliners": 0,
            "unchanged": 0,
            "avg_change_pct": 0.0,
            "sum_change_pct": 0.0,
            "symbols": [],
        }
    )

    usable_total = 0

    for symbol in symbols:
        quote = quote_map.get(symbol) or {}

        price = _safe_float(_pick(quote, "price", "last_price"))
        change_pct = _safe_float(
            _pick(quote, "change_pct", "changePercent", "percent_change")
        )

        if price is None or price <= 0:
            continue

        if change_pct is None:
            continue

        # Bỏ dữ liệu lỗi/phi thực tế.
        if abs(change_pct) > 25:
            continue

        usable_total += 1

        direction = _classify_change(change_pct)
        if direction == "up":
            advancers += 1
        elif direction == "down":
            decliners += 1
        else:
            unchanged += 1

        company = company_map.get(symbol) or {}
        industry = (
            _safe_text(company.get("industry"))
            or _safe_text(company.get("sector"))
            or "Chưa phân ngành"
        )

        stat = industry_stats[industry]
        stat["industry"] = industry
        stat["total"] += 1
        stat["sum_change_pct"] += change_pct
        stat["symbols"].append(
            {
                "symbol": symbol,
                "change_pct": round(change_pct, 2),
                "price": price,
            }
        )

        if direction == "up":
            stat["advancers"] += 1
        elif direction == "down":
            stat["decliners"] += 1
        else:
            stat["unchanged"] += 1

    industries = []

    for stat in industry_stats.values():
        if stat["total"] <= 0:
            continue

        avg = stat["sum_change_pct"] / stat["total"]
        stat["avg_change_pct"] = round(avg, 2)
        stat["up_ratio"] = round(stat["advancers"] / stat["total"] * 100, 2)
        stat["down_ratio"] = round(stat["decliners"] / stat["total"] * 100, 2)

        stat["symbols"] = sorted(
            stat["symbols"],
            key=lambda item: item.get("change_pct") or 0,
            reverse=True,
        )[:5]

        industries.append(dict(stat))

    top_industries = sorted(
        industries,
        key=lambda item: (item["avg_change_pct"], item["up_ratio"], item["total"]),
        reverse=True,
    )[:5]

    weak_industries = sorted(
        industries,
        key=lambda item: (item["avg_change_pct"], -item["down_ratio"], -item["total"]),
    )[:5]

    if usable_total == 0:
        label = "Trung tính"
        summary = "Chưa có đủ dữ liệu realtime để đánh giá độ rộng thị trường."
    else:
        up_ratio = advancers / usable_total * 100
        down_ratio = decliners / usable_total * 100

        if up_ratio >= 60:
            label = "Tích cực"
            summary = f"Độ rộng thị trường nghiêng tích cực với {advancers}/{usable_total} mã tăng."
        elif down_ratio >= 60:
            label = "Thận trọng"
            summary = f"Độ rộng thị trường yếu khi {decliners}/{usable_total} mã giảm."
        else:
            label = "Trung tính"
            summary = f"Thị trường phân hóa với {advancers} mã tăng, {decliners} mã giảm."

    return {
        "market_view": {
            "label": label,
            "summary": summary,
        },
        "indices": indices,
        "breadth": {
            "advancers": advancers,
            "decliners": decliners,
            "unchanged": unchanged,
            "total": usable_total,
        },
        "top_industries": top_industries,
        "weak_industries": weak_industries,
    }