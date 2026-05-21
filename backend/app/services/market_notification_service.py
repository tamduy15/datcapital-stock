from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.db.postgres_sync import get_postgres_connection
from app.services.market_insight_service import get_market_insight_payload
from app.services.notification_service import create_notification


VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

INDEX_SYMBOLS = {"VNINDEX", "VN30", "HNX", "UPCOM"}

INDEX_THRESHOLDS = [
    (2.0, "2_0", "rất mạnh"),
    (1.2, "1_2", "mạnh"),
    (0.8, "0_8", "đáng chú ý"),
]

BREADTH_NEGATIVE_RATIO = 0.65
BREADTH_SEVERE_NEGATIVE_RATIO = 0.75
BREADTH_POSITIVE_RATIO = 0.60

MONEY_FLOW_NEGATIVE_RATIO = 0.65
MONEY_FLOW_POSITIVE_RATIO = 0.60

INDUSTRY_STRONG_CHANGE = 1.5
INDUSTRY_WEAK_CHANGE = -1.5
MAX_INDUSTRY_ALERTS_PER_SIDE = 2


def _today_key() -> str:
    return datetime.now(VN_TZ).strftime("%Y-%m-%d")


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int:
    try:
        return int(value or 0)
    except Exception:
        return 0


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _format_pct(value: float | None) -> str:
    if value is None:
        return "--"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"


def _format_billion(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:,.0f}".replace(",", ".") + " tỷ"


def _list_notification_recipients() -> list[str]:
    """
    Notification thị trường là global alert.
    Ưu tiên gửi cho toàn bộ users nếu có bảng users.
    Nếu bảng users/schema chưa khớp, fallback gửi cho user có watchlist.
    """
    queries = [
        """
        SELECT id::text AS user_id
        FROM users
        ORDER BY id
        """,
        """
        SELECT DISTINCT user_id::text AS user_id
        FROM watchlist_lists
        ORDER BY user_id
        """,
    ]

    for sql in queries:
        try:
            with get_postgres_connection() as con:
                with con.cursor() as cur:
                    cur.execute(sql)
                    rows = cur.fetchall()

            user_ids = [
                str(row["user_id"]).strip()
                for row in rows
                if row and row.get("user_id")
            ]

            if user_ids:
                return sorted(set(user_ids))
        except Exception:
            continue

    return []


def _notification_exists_for_user(
    *,
    user_id: str,
    notification_type: str,
    fingerprint: str,
) -> bool:
    """
    Chống spam bằng fingerprint trong meta_json.
    Không dùng cột symbol vì bảng notifications hiện không có cột này.
    """
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM notifications
                WHERE user_id = %(user_id)s
                  AND type = %(type)s
                  AND meta_json ILIKE %(needle)s
                LIMIT 1
                """,
                {
                    "user_id": user_id,
                    "type": notification_type,
                    "needle": f"%{fingerprint}%",
                },
            )
            row = cur.fetchone()

    return row is not None


def _send_global_alert(alert: dict[str, Any], recipients: list[str]) -> int:
    created = 0

    notification_type = str(alert["type"])
    fingerprint = str(alert["meta"]["fingerprint"])

    for user_id in recipients:
        if _notification_exists_for_user(
            user_id=user_id,
            notification_type=notification_type,
            fingerprint=fingerprint,
        ):
            continue

        create_notification(
            user_id=user_id,
            type=notification_type,
            title=str(alert["title"]),
            message=str(alert["message"]),
            href=alert.get("href"),
            level=str(alert.get("level") or "info"),
            created_by="system",
            meta=alert.get("meta") or {},
        )
        created += 1

    return created


def _index_name(symbol: str) -> str:
    mapping = {
        "VNINDEX": "VNINDEX",
        "VN30": "VN30",
        "HNX": "HNX-Index",
        "UPCOM": "UPCOM-Index",
    }
    return mapping.get(symbol.upper(), symbol.upper())


def _build_index_alerts(payload: dict[str, Any], today: str) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []

    for item in payload.get("indices") or []:
        symbol = str(item.get("symbol") or "").upper()
        if symbol not in INDEX_SYMBOLS:
            continue

        change_pct = _safe_float(item.get("change_pct"))
        last_price = _safe_float(item.get("last_price") or item.get("price"))

        if change_pct is None:
            continue

        abs_change = abs(change_pct)

        matched_threshold = None
        for threshold, threshold_key, label in INDEX_THRESHOLDS:
            if abs_change >= threshold:
                matched_threshold = (threshold, threshold_key, label)
                break

        if not matched_threshold:
            continue

        _, threshold_key, label = matched_threshold
        direction = "RISE" if change_pct > 0 else "DROP"
        direction_text = "tăng" if change_pct > 0 else "giảm"

        level = "success" if change_pct > 0 else "danger"
        if abs_change < 1.2:
            level = "info" if change_pct > 0 else "warning"

        fingerprint = f"MARKET|{today}|{symbol}|INDEX_{direction}_{threshold_key}"

        alerts.append(
            {
                "type": "market_index",
                "title": f"{_index_name(symbol)} {direction_text} {label}",
                "message": (
                    f"{_index_name(symbol)} đang {direction_text} {_format_pct(change_pct)}"
                    + (f", hiện ở {last_price:.2f} điểm." if last_price is not None else ".")
                ),
                "href": "/dashboard",
                "level": level,
                "meta": {
                    "fingerprint": fingerprint,
                    "event": f"index_{direction.lower()}",
                    "symbol": symbol,
                    "change_pct": change_pct,
                    "last_price": last_price,
                    "threshold": threshold_key,
                    "date": today,
                },
            }
        )

    return alerts


def _build_breadth_alerts(payload: dict[str, Any], today: str) -> list[dict[str, Any]]:
    breadth = payload.get("breadth") or {}

    advancers = _safe_int(breadth.get("advancers"))
    decliners = _safe_int(breadth.get("decliners"))
    unchanged = _safe_int(breadth.get("unchanged"))

    total = advancers + decliners + unchanged
    if total <= 0:
        total = _safe_int(breadth.get("total"))

    if total <= 0:
        return []

    adv_ratio = advancers / total
    dec_ratio = decliners / total

    by_exchange = payload.get("by_exchange") or []
    exchange_lines: list[str] = []

    for item in by_exchange:
        exchange = _safe_text(item.get("exchange"))
        if exchange not in {"HOSE", "HNX", "UPCOM"}:
            continue

        exchange_lines.append(
            f"{exchange}: {_safe_int(item.get('advancers'))} tăng / "
            f"{_safe_int(item.get('decliners'))} giảm / "
            f"{_safe_int(item.get('unchanged'))} đứng giá"
        )

    exchange_text = "\n".join(exchange_lines[:3])

    alerts: list[dict[str, Any]] = []

    if dec_ratio >= BREADTH_NEGATIVE_RATIO:
        severe = dec_ratio >= BREADTH_SEVERE_NEGATIVE_RATIO
        key = "75" if severe else "65"

        fingerprint = f"MARKET|{today}|BREADTH_NEGATIVE_{key}"

        message = (
            f"Độ rộng thị trường tiêu cực: {decliners}/{total} mã đang giảm "
            f"({dec_ratio * 100:.1f}%)."
        )
        if exchange_text:
            message += "\n" + exchange_text

        alerts.append(
            {
                "type": "market_breadth",
                "title": "Độ rộng thị trường rất xấu" if severe else "Độ rộng thị trường tiêu cực",
                "message": message,
                "href": "/dashboard",
                "level": "danger" if severe else "warning",
                "meta": {
                    "fingerprint": fingerprint,
                    "event": "breadth_negative",
                    "advancers": advancers,
                    "decliners": decliners,
                    "unchanged": unchanged,
                    "total": total,
                    "decliner_ratio": dec_ratio,
                    "date": today,
                },
            }
        )

    if adv_ratio >= BREADTH_POSITIVE_RATIO:
        fingerprint = f"MARKET|{today}|BREADTH_POSITIVE_60"

        message = (
            f"Độ rộng thị trường cải thiện: {advancers}/{total} mã đang tăng "
            f"({adv_ratio * 100:.1f}%)."
        )
        if exchange_text:
            message += "\n" + exchange_text

        alerts.append(
            {
                "type": "market_breadth",
                "title": "Độ rộng thị trường tích cực",
                "message": message,
                "href": "/dashboard",
                "level": "success",
                "meta": {
                    "fingerprint": fingerprint,
                    "event": "breadth_positive",
                    "advancers": advancers,
                    "decliners": decliners,
                    "unchanged": unchanged,
                    "total": total,
                    "advancer_ratio": adv_ratio,
                    "date": today,
                },
            }
        )

    return alerts


def _symbol_preview(symbols: list[dict[str, Any]], limit: int = 4) -> str:
    parts: list[str] = []

    for item in symbols[:limit]:
        symbol = _safe_text(item.get("symbol"))
        change_pct = _safe_float(item.get("change_pct"))
        if not symbol:
            continue
        parts.append(f"{symbol} {_format_pct(change_pct)}")

    return ", ".join(parts)


def _build_industry_alerts(payload: dict[str, Any], today: str) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []

    top_items = payload.get("top_industries") or []
    weak_items = payload.get("weak_industries") or []

    for item in top_items[:MAX_INDUSTRY_ALERTS_PER_SIDE]:
        industry = _safe_text(item.get("industry"))
        change_pct = _safe_float(
            item.get("value_weighted_change_pct")
            if item.get("value_weighted_change_pct") is not None
            else item.get("avg_change_pct")
        )
        positive_symbols = _safe_int(item.get("positive_symbols"))
        total_value = _safe_float(item.get("total_value"))

        if not industry or change_pct is None:
            continue

        if change_pct < INDUSTRY_STRONG_CHANGE or positive_symbols < 2:
            continue

        preview = _symbol_preview(item.get("symbols") or [])
        fingerprint = f"MARKET|{today}|INDUSTRY_STRONG|{industry}"

        alerts.append(
            {
                "type": "market_industry",
                "title": f"Nhóm {industry} dẫn dắt thị trường",
                "message": (
                    f"Nhóm {industry} tăng {_format_pct(change_pct)} theo trọng số dòng tiền."
                    + (f"\nMã nổi bật: {preview}." if preview else "")
                ),
                "href": "/dashboard",
                "level": "success",
                "meta": {
                    "fingerprint": fingerprint,
                    "event": "industry_strong",
                    "industry": industry,
                    "change_pct": change_pct,
                    "positive_symbols": positive_symbols,
                    "total_value": total_value,
                    "date": today,
                },
            }
        )

    for item in weak_items[:MAX_INDUSTRY_ALERTS_PER_SIDE]:
        industry = _safe_text(item.get("industry"))
        change_pct = _safe_float(
            item.get("value_weighted_change_pct")
            if item.get("value_weighted_change_pct") is not None
            else item.get("avg_change_pct")
        )
        negative_symbols = _safe_int(item.get("negative_symbols"))
        total_value = _safe_float(item.get("total_value"))

        if not industry or change_pct is None:
            continue

        if change_pct > INDUSTRY_WEAK_CHANGE or negative_symbols < 3:
            continue

        preview = _symbol_preview(item.get("symbols") or [])
        fingerprint = f"MARKET|{today}|INDUSTRY_WEAK|{industry}"

        alerts.append(
            {
                "type": "market_industry",
                "title": f"Nhóm {industry} suy yếu",
                "message": (
                    f"Nhóm {industry} giảm {_format_pct(change_pct)} theo trọng số dòng tiền."
                    + (f"\nMã chịu áp lực: {preview}." if preview else "")
                ),
                "href": "/dashboard",
                "level": "warning",
                "meta": {
                    "fingerprint": fingerprint,
                    "event": "industry_weak",
                    "industry": industry,
                    "change_pct": change_pct,
                    "negative_symbols": negative_symbols,
                    "total_value": total_value,
                    "date": today,
                },
            }
        )

    return alerts


def _build_money_flow_alerts(payload: dict[str, Any], today: str) -> list[dict[str, Any]]:
    flow = payload.get("money_flow") or {}

    up_value = _safe_float(flow.get("up_value")) or 0.0
    down_value = _safe_float(flow.get("down_value")) or 0.0
    flat_value = _safe_float(flow.get("flat_value")) or 0.0

    total = up_value + down_value + flat_value
    if total <= 0:
        return []

    up_ratio = up_value / total
    down_ratio = down_value / total

    alerts: list[dict[str, Any]] = []

    if down_ratio >= MONEY_FLOW_NEGATIVE_RATIO:
        fingerprint = f"MARKET|{today}|MONEY_FLOW_NEGATIVE_65"

        alerts.append(
            {
                "type": "market_money_flow",
                "title": "Dòng tiền nghiêng về nhóm giảm",
                "message": (
                    f"Giá trị giao dịch ở nhóm giảm chiếm {down_ratio * 100:.1f}% "
                    f"tổng dòng tiền theo dữ liệu hiện tại."
                ),
                "href": "/dashboard",
                "level": "warning",
                "meta": {
                    "fingerprint": fingerprint,
                    "event": "money_flow_negative",
                    "up_value": up_value,
                    "down_value": down_value,
                    "flat_value": flat_value,
                    "down_ratio": down_ratio,
                    "date": today,
                },
            }
        )

    if up_ratio >= MONEY_FLOW_POSITIVE_RATIO:
        fingerprint = f"MARKET|{today}|MONEY_FLOW_POSITIVE_60"

        alerts.append(
            {
                "type": "market_money_flow",
                "title": "Dòng tiền cải thiện",
                "message": (
                    f"Giá trị giao dịch ở nhóm tăng chiếm {up_ratio * 100:.1f}% "
                    f"tổng dòng tiền theo dữ liệu hiện tại."
                ),
                "href": "/dashboard",
                "level": "success",
                "meta": {
                    "fingerprint": fingerprint,
                    "event": "money_flow_positive",
                    "up_value": up_value,
                    "down_value": down_value,
                    "flat_value": flat_value,
                    "up_ratio": up_ratio,
                    "date": today,
                },
            }
        )

    return alerts


def build_market_notification_alerts(payload: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    if payload is None:
        payload = get_market_insight_payload()

    today = _today_key()

    alerts: list[dict[str, Any]] = []
    alerts.extend(_build_index_alerts(payload, today))
    alerts.extend(_build_breadth_alerts(payload, today))
    alerts.extend(_build_industry_alerts(payload, today))
    alerts.extend(_build_money_flow_alerts(payload, today))

    return alerts


def process_market_notifications() -> dict[str, Any]:
    recipients = _list_notification_recipients()
    payload = get_market_insight_payload()
    alerts = build_market_notification_alerts(payload)

    created = 0
    details: list[dict[str, Any]] = []

    for alert in alerts:
        created_for_alert = _send_global_alert(alert, recipients)
        created += created_for_alert
        details.append(
            {
                "type": alert.get("type"),
                "title": alert.get("title"),
                "level": alert.get("level"),
                "fingerprint": (alert.get("meta") or {}).get("fingerprint"),
                "created": created_for_alert,
            }
        )

    return {
        "ok": True,
        "recipients": len(recipients),
        "alerts": len(alerts),
        "created": created,
        "details": details,
    }