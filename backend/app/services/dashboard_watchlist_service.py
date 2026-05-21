from __future__ import annotations
from app.utils.exchange import normalize_exchange
from typing import Any

from app.db.postgres_sync import get_postgres_connection
from app.db.repos.live_quote_repo import get_many_live_quotes
from app.services.realtime_signal_view_service import (
    apply_realtime_signal_view_to_item,
    get_many_realtime_signal_views,
)
from app.db.repos.watchlist_postgres_repo import (
    list_symbols_for_watchlist_list,
    list_watchlist_symbols,
)


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}

    return bool(value)


def _normalize_signal(value: Any) -> str:
    signal = str(value or "").strip().upper()

    if signal in {"BUY", "MUA"}:
        return "Mua"

    if signal in {"SELL", "BAN", "BÁN"}:
        return "Bán"

    if signal in {"WATCH", "THEO DOI", "THEO DÕI"}:
        return "Theo dõi"

    if signal in {"HOLD", "NAM GIU", "NẮM GIỮ"}:
        return "Nắm giữ"

    return "Nắm giữ"

def _normalize_signal_status(value: Any, *, holding: bool = False) -> str:
    signal = str(value or "").strip().upper()

    if signal in {"BUY", "MUA"}:
        return "MUA"

    if signal in {"SELL", "BAN", "BÁN"}:
        return "BÁN"

    if signal in {"WATCH", "THEO DOI", "THEO DÕI"}:
        return "THEO DÕI"

    if signal in {"HOLD", "NAM GIU", "NẮM GIỮ"}:
        return "NẮM GIỮ"

    return "NẮM GIỮ" if holding else "THEO DÕI"

def _pick_number(payload: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = _safe_float(payload.get(key))
        if value is not None:
            return value

    return None


def _pick_text(payload: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = _safe_text(payload.get(key))
        if value:
            return value

    return None


def _load_base_rows_from_postgres(
    symbols: list[str],
    *,
    mode: str = "mid",
    timeframe: str = "D",
) -> dict[str, dict[str, Any]]:
    """
    Base dữ liệu từ PostgreSQL.

    Nền:
      - screener_snapshot_latest: giá nền, ngành, sàn, signal, entry/target/stoploss.
      - company_master: fallback tên doanh nghiệp/ngành.

    Không đọc DuckDB trong request để tránh crash/segfault.
    """
    cleaned = [str(x or "").strip().upper() for x in symbols if str(x or "").strip()]
    if not cleaned:
        return {}

    placeholders = ", ".join(["%s"] * len(cleaned))

    sql = f"""
        SELECT
            s.symbol,

            COALESCE(s.company_name, cm.company_name) AS company_name,
            COALESCE(s.industry, cm.industry) AS industry,
            COALESCE(s.exchange, cm.exchange) AS exchange,

            s.price,
            s.reference_price,
            s.change_value,
            s.change_pct,
            s.volume,
            s.snapshot_time,

            s.signal,
            s.signal_code,
            s.signal_side,
            s.action,
            s.entry_price,
            s.target1 AS target,
            s.target1,
            s.target2,
            s.target3,
            s.target4,
            s.stop_loss AS stoploss,
            s.stop_loss,
            s.holding,
            s.last_signal_label,
            s.last_signal_time,
            s.signal_snapshot_time

        FROM screener_snapshot_latest s
        LEFT JOIN company_master cm
          ON UPPER(cm.symbol) = UPPER(s.symbol)
        WHERE UPPER(s.symbol) IN ({placeholders})
          AND UPPER(s.mode) = %s
          AND UPPER(s.timeframe) = %s
    """

    params = [*cleaned, mode.upper(), timeframe.upper()]

    out: dict[str, dict[str, Any]] = {}

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, params)
            columns = [desc[0] for desc in cur.description]

            rows: list[dict[str, Any]] = []
            for raw_row in cur.fetchall():
                if isinstance(raw_row, dict):
                    rows.append(dict(raw_row))
                else:
                    rows.append(dict(zip(columns, raw_row)))

    for row in rows:
        symbol = str(row.get("symbol") or "").strip().upper()
        if not symbol or symbol == "SYMBOL":
            continue

        out[symbol] = row

    return out


def _apply_quote_overlay(
    item: dict[str, Any],
    quote: dict[str, Any] | None,
) -> dict[str, Any]:
    """
    DNSE/Vnstock quote overlay chỉ được thay field giao dịch.
    Không thay company_name / industry / signal / action.
    """
    if not quote:
        item["quote_is_live"] = False
        return item

    price = _pick_number(quote, "last_price", "price", "close_price")
    reference_price = _pick_number(quote, "reference_price")
    change_value = _pick_number(quote, "change_value", "change")
    change_pct = _pick_number(quote, "change_pct")
    volume = _pick_number(quote, "volume", "total_volume", "last_volume")

    if change_value is None and price is not None and reference_price not in (None, 0):
        change_value = price - reference_price

    if change_pct is None and change_value is not None and reference_price not in (None, 0):
        change_pct = change_value / reference_price * 100.0

    source = _pick_text(quote, "source", "source_orderbook", "source_trade")
    quote_is_live = bool(quote.get("quote_is_live")) or str(source or "").startswith("dnse_")

    if price is not None:
        item["price"] = price
    if reference_price is not None:
        item["reference_price"] = reference_price
    if change_value is not None:
        item["change_value"] = change_value
    if change_pct is not None:
        item["change_pct"] = change_pct
    if volume is not None:
        item["volume"] = volume

    quote_exchange = normalize_exchange(quote.get("exchange"))
    if quote_exchange and not item.get("exchange"):
        item["exchange"] = quote_exchange

    item["quote_is_live"] = quote_is_live
    item["quote_source"] = source or item.get("quote_source")
    item["realtime_snapshot_time"] = _pick_text(quote, "snapshot_time", "updated_at")
    item["snapshot_time"] = item.get("realtime_snapshot_time") or item.get("snapshot_time")

    return item


def _apply_signal_overlay(
    item: dict[str, Any],
    signal_view: dict[str, Any] | None,
) -> dict[str, Any]:
    """
    Overlay signal realtime đã chuẩn hóa.

    Quy ước:
    - signal / system_signal_label: trạng thái hiện tại
      Mua / Bán / Nắm giữ / Theo dõi

    - signal_code / latest_signal_code: tín hiệu gần nhất
      BUY 1 / BUY 2 / SELL 1...

    - action / recommendation: khuyến nghị hiển thị
    """
    if not signal_view:
        return item

    next_item = apply_realtime_signal_view_to_item(item, signal_view)

    # Field tương thích UI watchlist hiện tại.
    next_item["signal"] = (
        signal_view.get("system_signal_label")
        or signal_view.get("signal")
        or next_item.get("signal")
    )
    next_item["signal_status"] = (
        signal_view.get("system_signal_status")
        or signal_view.get("signal_status")
        or next_item.get("signal_status")
    )

    # Card tín hiệu gần nhất.
    next_item["signal_code"] = (
        signal_view.get("latest_signal_code")
        or signal_view.get("signal_code")
        or next_item.get("signal_code")
    )

    # side chỉ phản ánh event hôm nay BUY/SELL.
    next_item["signal_side"] = (
        signal_view.get("event_signal_side")
        or signal_view.get("signal_side")
    )

    # Khuyến nghị.
    next_item["recommendation"] = (
        signal_view.get("recommendation")
        or signal_view.get("action")
        or next_item.get("recommendation")
    )
    next_item["action"] = next_item.get("recommendation") or next_item.get("action")

    # Các field rõ nghĩa cho frontend mới.
    next_item["system_signal"] = signal_view.get("system_signal")
    next_item["system_signal_label"] = signal_view.get("system_signal_label")
    next_item["system_signal_status"] = signal_view.get("system_signal_status")

    next_item["event_signal_code"] = signal_view.get("event_signal_code")
    next_item["event_signal_side"] = signal_view.get("event_signal_side")
    next_item["event_signal_date"] = signal_view.get("event_signal_date")

    next_item["latest_signal_code"] = signal_view.get("latest_signal_code")
    next_item["latest_signal_side"] = signal_view.get("latest_signal_side")
    next_item["latest_signal_time"] = signal_view.get("latest_signal_time")

    # Watchlist UI hiện đang dùng target/stoploss dạng alias.
    if signal_view.get("target1") is not None:
        next_item["target"] = signal_view.get("target1")

    if signal_view.get("stop_loss") is not None:
        next_item["stoploss"] = signal_view.get("stop_loss")

    next_item["signal_is_live"] = bool(signal_view.get("signal_is_live"))
    next_item["signal_is_fallback"] = bool(signal_view.get("signal_is_fallback"))
    next_item["signal_source"] = signal_view.get("source")
    next_item["last_signal_label"] = (
        signal_view.get("latest_signal_code")
        or signal_view.get("signal_code")
        or next_item.get("last_signal_label")
    )
    next_item["last_signal_time"] = (
        signal_view.get("latest_signal_time")
        or signal_view.get("last_signal_time")
        or next_item.get("last_signal_time")
    )
    next_item["signal_snapshot_time"] = (
        signal_view.get("signal_snapshot_time")
        or signal_view.get("updated_at")
        or next_item.get("signal_snapshot_time")
    )

    return next_item


def _build_base_item(symbol: str, base: dict[str, Any] | None) -> dict[str, Any]:
    base = base or {}
    holding = _safe_bool(base.get("holding"))
    base_signal = _normalize_signal(base.get("signal"))
    base_signal_status = _normalize_signal_status(base.get("signal"), holding=holding)
    return {
        "symbol": symbol,

        # Nền doanh nghiệp từ DB/Vnstock.
        "company_name": _safe_text(base.get("company_name")),
        "industry": _safe_text(base.get("industry")),
        "exchange": normalize_exchange(base.get("exchange")),

        # Giá nền từ screener_snapshot_latest.
        "price": _safe_float(base.get("price")),
        "reference_price": _safe_float(base.get("reference_price")),
        "change_value": _safe_float(base.get("change_value")),
        "change_pct": _safe_float(base.get("change_pct")),
        "volume": _safe_float(base.get("volume")),

        # Signal nền từ Datcap snapshot.
        "signal": base_signal,
        "signal_status": base_signal_status,
        "system_signal": base_signal_status,
        "system_signal_label": base_signal,
        "system_signal_status": base_signal_status,

        "signal_code": _safe_text(base.get("signal_code")),
        "signal_side": _safe_text(base.get("signal_side")),
        "action": _safe_text(base.get("action")) or "Tiếp tục theo dõi",
        "entry_price": _safe_float(base.get("entry_price")),
        "target": _safe_float(base.get("target") or base.get("target1")),
        "target1": _safe_float(base.get("target1")),
        "target2": _safe_float(base.get("target2")),
        "target3": _safe_float(base.get("target3")),
        "target4": _safe_float(base.get("target4")),
        "stoploss": _safe_float(base.get("stoploss") or base.get("stop_loss")),
        "stop_loss": _safe_float(base.get("stop_loss") or base.get("stoploss")),
        "holding": holding,

        "snapshot_time": _safe_text(base.get("snapshot_time")),
        "last_signal_label": _safe_text(base.get("last_signal_label")),
        "last_signal_time": _safe_text(base.get("last_signal_time")),
        "signal_snapshot_time": _safe_text(base.get("signal_snapshot_time")),
        "signal_source": "screener_snapshot_latest",
        "signal_is_live": False,
        "signal_is_fallback": True,
        
        "quote_is_live": False,
        "quote_source": "postgres_screener_snapshot",


    }


def _build_summary(items: list[dict[str, Any]], failed: int = 0) -> dict[str, int]:
    buy = 0
    hold = 0
    sell = 0
    watch = 0

    for item in items:
        status = str(
            item.get("system_signal_status")
            or item.get("signal_status")
            or item.get("realtime_signal_status")
            or item.get("signal")
            or ""
        ).strip().upper()

        side = str(
            item.get("event_signal_side")
            or item.get("signal_side")
            or item.get("realtime_signal_side")
            or ""
        ).strip().upper()

        if status in {"MUA", "BUY"} or side == "BUY":
            buy += 1
        elif status in {"BÁN", "BAN", "SELL"} or side == "SELL":
            sell += 1
        elif status in {"THEO DÕI", "THEO DOI", "WATCH"}:
            watch += 1
        else:
            hold += 1

    return {
        "total": len(items),
        "buy": buy,
        "hold": hold,
        "sell": sell,
        "watch": watch,
        "failed": failed,
    }

async def get_dashboard_watchlist(
    user_id: str,
    mode: str = "mid",
    timeframe: str = "D",
    list_id: str | None = None,
) -> dict:
    """
    CHUẨN HOÁ WATCHLIST:

    Base:
      PostgreSQL watchlist + screener_snapshot_latest + company_master.

    Overlay:
      dc:quote:* chỉ update price/change/change_pct/volume/snapshot_time.
      dc:signal:* chỉ update signal/action/entry/target/stoploss.

    Không đọc DuckDB trong request.
    Không để DNSE replace company_name/industry/signal nền.
    """
    if list_id:
        symbols = await list_symbols_for_watchlist_list(user_id, list_id)
    else:
        symbols = await list_watchlist_symbols(user_id)

    if not symbols:
        return {
            "user_id": user_id,
            "list_id": list_id,
            "source": "postgres_base_redis_overlay",
            "mode": mode,
            "timeframe": timeframe,
            "summary": {
                "total": 0,
                "buy": 0,
                "hold": 0,
                "watch": 0,
                "sell": 0,
                "failed": 0,
            },
            "items": [],
            "errors": [],
        }

    clean_symbols = []
    seen = set()

    for raw in symbols:
        symbol = str(raw or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        clean_symbols.append(symbol)

    base_map = _load_base_rows_from_postgres(
        clean_symbols,
        mode=mode,
        timeframe=timeframe,
    )

    quote_map = get_many_live_quotes(clean_symbols)
    signal_map = get_many_realtime_signal_views(clean_symbols)

    items: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for symbol in clean_symbols:
        try:
            item = _build_base_item(symbol, base_map.get(symbol))

            item = _apply_quote_overlay(item, quote_map.get(symbol))
            item = _apply_signal_overlay(item, signal_map.get(symbol))

            # Không để UI rỗng hoàn toàn nếu mã chưa có trong screener/company.
            item["company_name"] = item.get("company_name") or symbol
            item["industry"] = item.get("industry")
            item["exchange"] = item.get("exchange")

            items.append(item)
        except Exception as exc:
            errors.append({"symbol": symbol, "error": str(exc)})

    return {
        "user_id": user_id,
        "list_id": list_id,
        "source": "postgres_base_redis_overlay",
        "mode": mode,
        "timeframe": timeframe,
        "summary": _build_summary(items, failed=len(errors)),
        "items": items,
        "errors": errors,
    }
