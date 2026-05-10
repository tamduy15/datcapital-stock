from __future__ import annotations

import json
from typing import Any

from app.db.repos.market_notification_state_repo import (
    get_market_notification_state,
    upsert_market_notification_state,
)
from app.db.repos.user_repo import list_users
from app.services.dashboard_market_cache_service import get_dashboard_indices_from_cache
from app.services.market_insight_service import get_market_insight_payload
from app.services.notification_service import create_notification


STATE_KEY = "market_notification_state_v1"


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _load_state() -> dict:
    raw = get_market_notification_state(STATE_KEY)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    upsert_market_notification_state(STATE_KEY, json.dumps(state, ensure_ascii=False))


def _active_user_ids() -> list[str]:
    users = list_users()
    return [str(u["id"]) for u in users if u and bool(u.get("is_active"))]


def _broadcast(
    *,
    type: str,
    title: str,
    message: str,
    href: str | None = "/dashboard",
    level: str = "info",
    meta: dict | None = None,
) -> int:
    count = 0
    for user_id in _active_user_ids():
        create_notification(
            user_id=user_id,
            type=type,
            title=title,
            message=message,
            href=href,
            level=level,
            created_by="system",
            meta=meta,
        )
        count += 1
    return count


def _index_bucket(change_pct: float | None) -> str | None:
    if change_pct is None:
        return None
    if change_pct >= 1.5:
        return "strong_up"
    if change_pct <= -1.5:
        return "strong_down"
    if change_pct >= 0.8:
        return "up"
    if change_pct <= -0.8:
        return "down"
    return "neutral"


def _breadth_bucket(advancers: int, decliners: int) -> str:
    diff = advancers - decliners
    if diff >= 150:
        return "very_positive"
    if diff >= 50:
        return "positive"
    if diff <= -150:
        return "very_negative"
    if diff <= -50:
        return "negative"
    return "neutral"


def _build_index_state(indices: list[dict]) -> dict:
    result: dict[str, dict] = {}
    for item in indices:
        symbol = str(item.get("symbol") or "").strip().upper()
        if not symbol:
            continue
        result[symbol] = {
            "change_pct": _safe_float(item.get("change_pct")),
            "last_price": _safe_float(item.get("last_price")),
            "bucket": _index_bucket(_safe_float(item.get("change_pct"))),
        }
    return result


def process_market_notifications() -> dict:
    prev_state = _load_state()

    indices = get_dashboard_indices_from_cache()
    insight = get_market_insight_payload()

    current_indices = _build_index_state(indices)
    current_market_label = str(
        (insight.get("market_view") or {}).get("label") or ""
    ).strip()
    current_market_summary = str(
        (insight.get("market_view") or {}).get("summary") or ""
    ).strip()

    breadth = insight.get("breadth") or {}
    advancers = int(breadth.get("advancers") or 0)
    decliners = int(breadth.get("decliners") or 0)
    unchanged = int(breadth.get("unchanged") or 0)
    current_breadth_bucket = _breadth_bucket(advancers, decliners)

    top_industries = insight.get("top_industries") or []
    weak_industries = insight.get("weak_industries") or []

    top_industry_name = (
        str(top_industries[0].get("industry")).strip()
        if top_industries and top_industries[0].get("industry")
        else None
    )
    weak_industry_name = (
        str(weak_industries[0].get("industry")).strip()
        if weak_industries and weak_industries[0].get("industry")
        else None
    )

    created = 0

    prev_indices = prev_state.get("indices") or {}

    for symbol, current in current_indices.items():
        prev = prev_indices.get(symbol) or {}

        current_bucket = current.get("bucket")
        prev_bucket = prev.get("bucket")

        if current_bucket and current_bucket != prev_bucket:
            change_pct = current.get("change_pct")
            last_price = current.get("last_price")

            if current_bucket == "strong_up":
                created += _broadcast(
                    type="market_index",
                    title=f"{symbol} tăng mạnh",
                    message=(
                        f"{symbol} đang tăng mạnh {change_pct:.2f}%"
                        + (f", mức hiện tại {last_price:.2f}." if last_price is not None else ".")
                    ),
                    level="success",
                    meta={"symbol": symbol, "change_pct": change_pct, "bucket": current_bucket},
                )
            elif current_bucket == "strong_down":
                created += _broadcast(
                    type="market_index",
                    title=f"{symbol} giảm mạnh",
                    message=(
                        f"{symbol} đang giảm mạnh {change_pct:.2f}%"
                        + (f", mức hiện tại {last_price:.2f}." if last_price is not None else ".")
                    ),
                    level="danger",
                    meta={"symbol": symbol, "change_pct": change_pct, "bucket": current_bucket},
                )

    prev_market_label = prev_state.get("market_label")
    if current_market_label and current_market_label != prev_market_label:
        created += _broadcast(
            type="market_view",
            title=f"Thị trường chuyển sang {current_market_label}",
            message=current_market_summary or f"Thị trường vừa chuyển trạng thái sang {current_market_label}.",
            level=(
                "success" if current_market_label.lower() in {"tích cực", "positive"} else
                "danger" if current_market_label.lower() in {"tiêu cực", "negative"} else
                "info"
            ),
            meta={"market_label": current_market_label},
        )

    prev_breadth_bucket = prev_state.get("breadth_bucket")
    if current_breadth_bucket != prev_breadth_bucket:
        if current_breadth_bucket in {"very_negative", "negative"}:
            created += _broadcast(
                type="market_breadth",
                title="Độ rộng thị trường suy yếu",
                message=(
                    f"Số mã tăng: {advancers}, giảm: {decliners}, đứng giá: {unchanged}. "
                    "Độ rộng thị trường đang xấu đi."
                ),
                level="warning" if current_breadth_bucket == "negative" else "danger",
                meta={
                    "advancers": advancers,
                    "decliners": decliners,
                    "unchanged": unchanged,
                    "breadth_bucket": current_breadth_bucket,
                },
            )
        elif current_breadth_bucket in {"very_positive", "positive"}:
            created += _broadcast(
                type="market_breadth",
                title="Độ rộng thị trường cải thiện",
                message=(
                    f"Số mã tăng: {advancers}, giảm: {decliners}, đứng giá: {unchanged}. "
                    "Độ rộng thị trường đang tích cực hơn."
                ),
                level="success",
                meta={
                    "advancers": advancers,
                    "decliners": decliners,
                    "unchanged": unchanged,
                    "breadth_bucket": current_breadth_bucket,
                },
            )

    prev_top_industry = prev_state.get("top_industry_name")
    if top_industry_name and top_industry_name != prev_top_industry:
        created += _broadcast(
            type="market_sector",
            title=f"Ngành dẫn dắt mới: {top_industry_name}",
            message=f"{top_industry_name} đang là nhóm ngành nổi bật nhất hiện tại.",
            level="success",
            meta={"industry": top_industry_name, "kind": "top"},
        )

    prev_weak_industry = prev_state.get("weak_industry_name")
    if weak_industry_name and weak_industry_name != prev_weak_industry:
        created += _broadcast(
            type="market_sector",
            title=f"Ngành yếu nhất: {weak_industry_name}",
            message=f"{weak_industry_name} đang là nhóm ngành yếu nhất hiện tại.",
            level="warning",
            meta={"industry": weak_industry_name, "kind": "weak"},
        )

    next_state = {
        "indices": current_indices,
        "market_label": current_market_label,
        "breadth_bucket": current_breadth_bucket,
        "top_industry_name": top_industry_name,
        "weak_industry_name": weak_industry_name,
    }
    _save_state(next_state)

    return {
        "ok": True,
        "created": created,
        "market_label": current_market_label,
        "breadth_bucket": current_breadth_bucket,
        "top_industry_name": top_industry_name,
        "weak_industry_name": weak_industry_name,
    }