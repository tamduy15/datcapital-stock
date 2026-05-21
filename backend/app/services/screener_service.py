from __future__ import annotations

import math
from typing import Any

from app.db.postgres_sync import get_postgres_connection
from app.db.repos.live_quote_repo import get_many_live_quotes
from app.services.realtime_signal_view_service import (
    apply_realtime_signal_view_to_item,
    get_many_realtime_signal_views,
)

try:
    from app.utils.exchange import normalize_exchange as _project_normalize_exchange
except Exception:  # pragma: no cover
    _project_normalize_exchange = None


DEFAULT_PAGE = 1
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
REALTIME_MAX_SYMBOLS = 80

# Screener public chỉ dùng một trục hệ thống.
# Không expose mode/timeframe ra UI hoặc response.
SCREENER_INTERNAL_MODE = "mid"
SCREENER_INTERNAL_TIMEFRAME = "D"

EXCHANGE_DISPLAY_ORDER = ["HOSE", "HNX", "UPCOM"]
EXCHANGE_ALIASES: dict[str, set[str]] = {
    "HOSE": {"HOSE", "HSX", "STO"},
    "HNX": {"HNX"},
    "UPCOM": {"UPCOM", "UPC"},
}


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    if not math.isfinite(number):
        return None

    return number


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default

    try:
        return int(value)
    except Exception:
        return default


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "t", "on"}

    return bool(value)


def _normalize_upper(value: Any) -> str | None:
    text = _safe_text(value)
    return text.upper() if text else None


def _normalize_mode(value: str | None) -> str:
    return SCREENER_INTERNAL_MODE


def _normalize_timeframe(value: str | None) -> str:
    return SCREENER_INTERNAL_TIMEFRAME


def _normalize_page(value: int | None) -> int:
    page = _safe_int(value, DEFAULT_PAGE)
    return max(page, 1)


def _normalize_page_size(value: int | None) -> int:
    page_size = _safe_int(value, DEFAULT_PAGE_SIZE)
    page_size = max(page_size, 10)
    return min(page_size, MAX_PAGE_SIZE)


def _normalize_exchange_for_display(value: Any) -> str | None:
    """
    Chuẩn hóa sàn để frontend chỉ thấy HOSE/HNX/UPCOM.
    Dữ liệu DB có thể đang lưu HOSE/HSX/STO hoặc UPCOM/UPC.
    """
    text = _normalize_upper(value)
    if not text:
        return None

    if _project_normalize_exchange is not None:
        try:
            project_value = _project_normalize_exchange(text)
            if project_value:
                text = str(project_value).strip().upper()
        except Exception:
            pass

    if text in {"HOSE", "HSX", "STO"}:
        return "HOSE"

    if text == "HNX":
        return "HNX"

    if text in {"UPCOM", "UPC"}:
        return "UPCOM"

    return text


def _exchange_filter_values(value: str | None) -> list[str]:
    display = _normalize_exchange_for_display(value)
    if not display:
        return []

    aliases = EXCHANGE_ALIASES.get(display, {display})
    return sorted({item.upper() for item in aliases if item})


def _signal_time_window_sql(lookback: int) -> str:
    """
    UI gọi là số phiên, backend tạm quy đổi rộng hơn theo calendar days
    vì chưa dùng trading calendar riêng. Ví dụ 5 phiên ~ 10 ngày calendar.
    """
    sessions = max(_safe_int(lookback, 20), 1)
    calendar_days = max(sessions * 2, sessions + 3)
    return f"(CURRENT_DATE - INTERVAL '{calendar_days} days')"


def _quote_value(quote: dict, *keys: str) -> Any:
    for key in keys:
        if key in quote and quote.get(key) is not None:
            return quote.get(key)
    return None


def _signal_value(signal_payload: dict, *keys: str) -> Any:
    for key in keys:
        if key in signal_payload and signal_payload.get(key) is not None:
            return signal_payload.get(key)
    return None


def _status_signal_from_payload(
    signal_payload: dict,
    fallback_signal: str | None,
) -> str:
    status = _normalize_upper(
        _signal_value(
            signal_payload,
            "system_signal_status",
            "signal_status",
            "status",
        )
    )

    signal = (
        _normalize_upper(_signal_value(signal_payload, "signal"))
        or _normalize_upper(fallback_signal)
    )

    signal_code = _normalize_upper(
        _signal_value(
            signal_payload,
            "event_signal_code",
            "latest_signal_code",
            "signal_code",
            "last_signal_code",
        )
    )

    signal_side = _normalize_upper(
        _signal_value(
            signal_payload,
            "event_signal_side",
            "signal_side",
            "side",
        )
    )

    holding = _safe_bool(signal_payload.get("holding"))

    if status in {"MUA", "BUY"}:
        return "MUA"

    if status in {"BÁN", "BAN", "SELL"}:
        return "BÁN"

    if status in {"NẮM GIỮ", "NAM GIU", "HOLD"}:
        return "NẮM GIỮ"

    if status in {"THEO DÕI", "THEO DOI", "WATCH"}:
        return "THEO DÕI"

    if signal in {"MUA", "BUY"} or signal_side == "BUY":
        return "MUA"

    if signal in {"BÁN", "BAN", "SELL"} or signal_side == "SELL":
        return "BÁN"

    if signal in {"NẮM GIỮ", "NAM GIU", "HOLD"}:
        return "NẮM GIỮ"

    if signal in {"THEO DÕI", "THEO DOI", "WATCH"}:
        return "THEO DÕI"

    if signal_code:
        if signal_code.startswith("BUY"):
            return "NẮM GIỮ" if holding else "MUA"
        if signal_code.startswith("SELL"):
            return "THEO DÕI"

    return "NẮM GIỮ" if holding else "THEO DÕI"

def _normalize_screener_status(item: dict) -> str:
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
        return "buy"

    if status in {"BÁN", "BAN", "SELL"} or side == "SELL":
        return "sell"

    if status in {"THEO DÕI", "THEO DOI", "WATCH"}:
        return "watch"

    return "hold"


def _build_summary_from_items(items: list[dict], failed: int = 0) -> dict[str, int]:
    summary = {
        "total": len(items),
        "buy": 0,
        "hold": 0,
        "watch": 0,
        "sell": 0,
        "failed": failed,
    }

    for item in items:
        key = _normalize_screener_status(item)
        summary[key] += 1

    return summary
    
def _change_pct_sql() -> str:
    return """
    COALESCE(
        s.change_pct,
        CASE
            WHEN s.price IS NOT NULL
             AND s.reference_price IS NOT NULL
             AND s.reference_price <> 0
            THEN ((s.price - s.reference_price) / s.reference_price) * 100.0
            ELSE NULL
        END
    )
    """


def _change_value_sql() -> str:
    return """
    COALESCE(
        s.change_value,
        CASE
            WHEN s.price IS NOT NULL
             AND s.reference_price IS NOT NULL
            THEN s.price - s.reference_price
            ELSE NULL
        END
    )
    """


def _system_signal_condition(side: str, lookback: int) -> str | None:
    clean_side = str(side or "").strip().upper()
    since_sql = _signal_time_window_sql(lookback)

    if clean_side in {"BUY", "BUY_SIDE"}:
        return f"""
        COALESCE(s.last_signal_time, s.signal_snapshot_time) IS NOT NULL
        AND COALESCE(s.last_signal_time, s.signal_snapshot_time) >= {since_sql}
        AND (
            UPPER(COALESCE(s.signal_side, '')) = 'BUY'
            OR UPPER(COALESCE(s.signal_code, '')) LIKE 'BUY%%'
            OR UPPER(COALESCE(s.last_signal_label, '')) LIKE 'BUY%%'
            OR UPPER(COALESCE(s.signal, '')) = 'BUY'
        )
        """

    if clean_side in {"SELL", "SELL_SIDE"}:
        return f"""
        COALESCE(s.last_signal_time, s.signal_snapshot_time) IS NOT NULL
        AND COALESCE(s.last_signal_time, s.signal_snapshot_time) >= {since_sql}
        AND (
            UPPER(COALESCE(s.signal_side, '')) = 'SELL'
            OR UPPER(COALESCE(s.signal_code, '')) LIKE 'SELL%%'
            OR UPPER(COALESCE(s.last_signal_label, '')) LIKE 'SELL%%'
            OR UPPER(COALESCE(s.signal, '')) = 'SELL'
        )
        """

    return None


def _build_where_clause(
    *,
    signal: str | None,
    signal_code: str | None,
    exchange: str | None,
    industry: str | None,
    holding: str | None,
    keyword: str | None,
    lookback: int,
    system_side: str | None,
    price_rule: str | None,
    volume_rule: str | None,
    ma_rule: str | None,
    macd_rule: str | None,
    bb_rule: str | None,
    rsi_rule: str | None,
    psar_rule: str | None,
    ichimoku_rule: str | None,
) -> tuple[str, dict[str, Any]]:
    where_parts = ["1=1"]
    params: dict[str, Any] = {}

    if signal:
        where_parts.append("UPPER(COALESCE(s.signal, 'HOLD')) = UPPER(%(signal)s)")
        params["signal"] = signal

    if signal_code:
        where_parts.append(
            "UPPER(COALESCE(s.signal_code, '')) = UPPER(%(signal_code)s)"
        )
        params["signal_code"] = signal_code

    if exchange:
        aliases = _exchange_filter_values(exchange)
        if aliases:
            where_parts.append(
                "UPPER(COALESCE(s.exchange, cm.exchange, '')) = ANY(%(exchange_aliases)s)"
            )
            params["exchange_aliases"] = aliases

    if industry:
        where_parts.append(
            "UPPER(COALESCE(s.industry, cm.industry, '')) = UPPER(%(industry)s)"
        )
        params["industry"] = industry

    if holding == "true":
        where_parts.append("s.holding = TRUE")
    elif holding == "false":
        where_parts.append("s.holding = FALSE")

    if keyword:
        where_parts.append(
            """
            (
                UPPER(COALESCE(s.symbol, '')) LIKE %(keyword)s
                OR UPPER(COALESCE(s.company_name, cm.company_name, '')) LIKE %(keyword)s
                OR UPPER(COALESCE(s.industry, cm.industry, '')) LIKE %(keyword)s
                OR UPPER(COALESCE(s.exchange, cm.exchange, '')) LIKE %(keyword)s
            )
            """
        )
        params["keyword"] = f"%{keyword.strip().upper()}%"

    if system_side:
        condition = _system_signal_condition(system_side, lookback)
        if condition:
            where_parts.append(condition)

    if price_rule:
        allowed_price_rules = {
            "week_high": "is_week_high",
            "week_low": "is_week_low",
            "month_high": "is_month_high",
            "month_low": "is_month_low",
            "quarter_high": "is_quarter_high",
            "quarter_low": "is_quarter_low",
            "six_month_high": "is_six_month_high",
            "six_month_low": "is_six_month_low",
            "year_high": "is_year_high",
            "year_low": "is_year_low",
            "all_time_high": "is_all_time_high",
            "all_time_low": "is_all_time_low",
        }
        column = allowed_price_rules.get(price_rule)
        if column:
            where_parts.append(f"s.{column} = TRUE")

    if volume_rule:
        if volume_rule in {"lt_100k", "100k_500k", "gte_500k"}:
            where_parts.append("s.avg_volume_bucket = %(volume_rule)s")
            params["volume_rule"] = volume_rule
        elif volume_rule in {"spike", "volume_spike"}:
            where_parts.append("s.is_volume_spike = TRUE")

    if ma_rule:
        allowed_ma_rules = {
            "ma50_cross_up_ma200": "ma50_cross_up_ma200",
            "ma50_above_ma200": "ma50_above_ma200",
            "price_cross_up_ma20": "price_cross_up_ma20",
            "price_above_ma20": "price_above_ma20",
            "price_cross_up_ma50": "price_cross_up_ma50",
            "price_above_ma50": "price_above_ma50",
            "price_cross_up_ma100": "price_cross_up_ma100",
            "price_above_ma100": "price_above_ma100",
            "price_cross_up_ma200": "price_cross_up_ma200",
            "price_above_ma200": "price_above_ma200",
        }
        column = allowed_ma_rules.get(ma_rule)
        if column:
            where_parts.append(f"s.{column} = TRUE")

    if macd_rule:
        allowed_macd_rules = {
            "macd_cross_up_signal": "macd_cross_up_signal",
            "macd_above_signal": "macd_above_signal",
        }
        column = allowed_macd_rules.get(macd_rule)
        if column:
            where_parts.append(f"s.{column} = TRUE")

    if bb_rule:
        allowed_bb_rules = {
            "bb_break_upper": "bb_break_upper",
            "bb_break_lower": "bb_break_lower",
            "bb_touch_upper": "bb_touch_upper",
            "bb_touch_lower": "bb_touch_lower",
        }
        column = allowed_bb_rules.get(bb_rule)
        if column:
            where_parts.append(f"s.{column} = TRUE")

    if rsi_rule:
        allowed_rsi_rules = {
            "rsi_ge_70": "rsi_ge_70",
            "rsi_le_30": "rsi_le_30",
        }
        column = allowed_rsi_rules.get(rsi_rule)
        if column:
            where_parts.append(f"s.{column} = TRUE")

    if psar_rule:
        allowed_psar_rules = {
            "psar_cross_up": "psar_cross_up",
            "price_above_psar": "price_above_psar",
        }
        column = allowed_psar_rules.get(psar_rule)
        if column:
            where_parts.append(f"s.{column} = TRUE")

    if ichimoku_rule:
        allowed_ichimoku_rules = {
            "price_above_ichimoku_cloud": "price_above_ichimoku_cloud",
        }
        column = allowed_ichimoku_rules.get(ichimoku_rule)
        if column:
            where_parts.append(f"s.{column} = TRUE")

    return " AND ".join(where_parts), params


def _build_order_by(sort_by: str | None) -> str:
    clean = str(sort_by or "recent_signal").strip().lower()

    if clean == "symbol_asc":
        return "ORDER BY s.symbol ASC"

    if clean == "symbol_desc":
        return "ORDER BY s.symbol DESC"

    if clean == "price_desc":
        return "ORDER BY COALESCE(s.price, 0) DESC, s.symbol ASC"

    if clean == "price_asc":
        return "ORDER BY COALESCE(s.price, 0) ASC, s.symbol ASC"

    if clean in {"change_pct_desc", "top_gainers"}:
        return f"ORDER BY COALESCE({_change_pct_sql()}, 0) DESC, s.symbol ASC"

    if clean in {"change_pct_asc", "top_losers"}:
        return f"ORDER BY COALESCE({_change_pct_sql()}, 0) ASC, s.symbol ASC"

    if clean in {"volume_desc", "top_volume"}:
        return "ORDER BY COALESCE(s.volume, 0) DESC NULLS LAST, s.symbol ASC"

    return """
    ORDER BY
        s.last_signal_time DESC NULLS LAST,
        COALESCE(s.volume, 0) DESC NULLS LAST,
        s.symbol ASC
    """


def _load_meta_values(column: str) -> list[str]:
    if column not in {"industry", "exchange"}:
        return []

    if column == "exchange":
        return EXCHANGE_DISPLAY_ORDER.copy()

    sql = f"""
        SELECT DISTINCT COALESCE(s.{column}, cm.{column}) AS value
        FROM screener_snapshot_latest s
        LEFT JOIN company_master cm
          ON UPPER(cm.symbol) = UPPER(s.symbol)
        WHERE COALESCE(s.{column}, cm.{column}) IS NOT NULL
          AND TRIM(COALESCE(s.{column}, cm.{column})) <> ''
          AND UPPER(s.mode) = UPPER(%(mode)s)
          AND UPPER(s.timeframe) = UPPER(%(timeframe)s)
        ORDER BY value ASC
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                sql,
                {
                    "mode": SCREENER_INTERNAL_MODE,
                    "timeframe": SCREENER_INTERNAL_TIMEFRAME,
                },
            )
            rows = cur.fetchall()

    values = [str(row["value"]) for row in rows if row.get("value")]
    if column == "industry":
        return values

    return values


def get_screener_meta() -> dict:
    return {
        "industries": _load_meta_values("industry"),
        "exchanges": EXCHANGE_DISPLAY_ORDER.copy(),
        "default_page_size": DEFAULT_PAGE_SIZE,
        "max_page_size": MAX_PAGE_SIZE,
        "default_sort": "recent_signal",
        "realtime_max_symbols": REALTIME_MAX_SYMBOLS,
    }


def _base_from_sql(*, where_sql: str) -> str:
    return f"""
        FROM screener_snapshot_latest s
        LEFT JOIN company_master cm
          ON UPPER(cm.symbol) = UPPER(s.symbol)
        WHERE {where_sql}
          AND UPPER(s.mode) = UPPER(%(mode)s)
          AND UPPER(s.timeframe) = UPPER(%(timeframe)s)
          AND UPPER(COALESCE(s.symbol, '')) <> 'SYMBOL'
    """


def _load_snapshot_rows(
    *,
    mode: str,
    timeframe: str,
    where_sql: str,
    params: dict[str, Any],
    order_sql: str,
    limit: int,
    offset: int,
) -> list[dict]:
    sql = f"""
        SELECT
            s.symbol,
            COALESCE(s.company_name, cm.company_name) AS company_name,
            COALESCE(s.industry, cm.industry) AS industry,
            COALESCE(s.exchange, cm.exchange) AS exchange,

            s.price,
            s.reference_price,
            {_change_value_sql()} AS change_value,
            {_change_pct_sql()} AS change_pct,
            s.volume,

            s.signal,
            s.signal_code,
            s.signal_side,
            s.action,
            s.entry_price,
            s.target1,
            s.target2,
            s.target3,
            s.target4,
            s.stop_loss,
            s.holding,
            s.last_signal_label,
            s.last_signal_time,
            s.signal_snapshot_time,
            s.snapshot_time,

            s.has_buy_today,
            s.has_buy_5,
            s.has_buy_10,
            s.has_buy_20,
            s.has_buy_60,
            s.has_sell_today,
            s.has_sell_5,
            s.has_sell_10,
            s.has_sell_20,
            s.has_sell_60
        {_base_from_sql(where_sql=where_sql)}
        {order_sql}
        LIMIT %(limit)s OFFSET %(offset)s
    """

    final_params = dict(params)
    final_params["mode"] = mode
    final_params["timeframe"] = timeframe
    final_params["limit"] = limit
    final_params["offset"] = offset

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, final_params)
            rows = cur.fetchall()

    return [dict(row) for row in rows]


def _load_summary(
    *,
    mode: str,
    timeframe: str,
    where_sql: str,
    params: dict[str, Any],
) -> dict:
    sql = f"""
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN UPPER(COALESCE(s.signal, '')) = 'BUY' THEN 1 ELSE 0 END) AS buy,
            SUM(CASE WHEN UPPER(COALESCE(s.signal, '')) = 'HOLD' THEN 1 ELSE 0 END) AS hold,
            SUM(CASE WHEN UPPER(COALESCE(s.signal, '')) = 'SELL' THEN 1 ELSE 0 END) AS sell
        {_base_from_sql(where_sql=where_sql)}
    """

    final_params = dict(params)
    final_params["mode"] = mode
    final_params["timeframe"] = timeframe

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, final_params)
            row = cur.fetchone()

    return {
        "total": _safe_int(row.get("total") if row else 0),
        "buy": _safe_int(row.get("buy") if row else 0),
        "hold": _safe_int(row.get("hold") if row else 0),
        "sell": _safe_int(row.get("sell") if row else 0),
        "failed": 0,
    }


def _build_pagination(*, page: int, page_size: int, total: int) -> dict:
    total_pages = math.ceil(total / page_size) if page_size > 0 else 0
    has_previous = page > 1 and total_pages > 0

    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_items": total,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": has_previous,
        "has_previous": has_previous,
    }


def _apply_realtime_overlay(
    *,
    rows: list[dict],
    mode: str,
    timeframe: str,
) -> list[dict]:
    symbols = [
        str(row.get("symbol") or "").upper().strip()
        for row in rows
        if row.get("symbol")
    ]

    quote_map = get_many_live_quotes(symbols)
    signal_map = get_many_realtime_signal_views(symbols)

    items: list[dict] = []

    for row in rows:
        symbol = str(row.get("symbol") or "").upper().strip()
        quote = quote_map.get(symbol) or {}
        signal_view = signal_map.get(symbol)

        price = _safe_float(_quote_value(quote, "price", "last_price"))
        if price is None:
            price = _safe_float(row.get("price"))

        reference_price = _safe_float(
            _quote_value(quote, "reference_price", "basic_price", "ref_price")
        )
        if reference_price is None:
            reference_price = _safe_float(row.get("reference_price"))

        change_value = _safe_float(_quote_value(quote, "change_value", "change"))
        if change_value is None:
            change_value = _safe_float(row.get("change_value"))

        if change_value is None and price is not None and reference_price not in (None, 0):
            change_value = price - reference_price

        change_pct = _safe_float(
            _quote_value(quote, "change_pct", "changePercent", "change_percent")
        )
        if change_pct is None:
            change_pct = _safe_float(row.get("change_pct"))

        if change_pct is None and price is not None and reference_price not in (None, 0):
            change_pct = ((price - reference_price) / reference_price) * 100.0

        last_volume = _safe_float(
            _quote_value(quote, "volume", "total_volume", "last_volume")
        )
        if last_volume is None:
            last_volume = _safe_float(row.get("volume"))

        snapshot_time = (
            _safe_text(_quote_value(quote, "snapshot_time", "updated_at"))
            or _safe_text(row.get("snapshot_time"))
        )

        quote_source = (
            _safe_text(_quote_value(quote, "source"))
            or _safe_text(_quote_value(quote, "source_orderbook"))
        )

        quote_is_live = bool(quote.get("quote_is_live")) or str(
            quote_source or ""
        ).startswith("dnse_")

        row_exchange = (
            _safe_text(row.get("exchange"))
            or _safe_text(_quote_value(quote, "exchange"))
        )

        base_item = {
            "symbol": symbol,
            "company_name": _safe_text(row.get("company_name")) or symbol,
            "industry": _safe_text(row.get("industry")),
            "exchange": _normalize_exchange_for_display(row_exchange),

            "price": price,
            "reference_price": reference_price,
            "change_value": change_value,
            "change_pct": change_pct,

            # Snapshot fallback. Realtime overlay sẽ ghi đè nếu có.
            "signal": _safe_text(row.get("signal")),
            "signal_code": _safe_text(row.get("signal_code")),
            "signal_side": _safe_text(row.get("signal_side")),
            "signal_status": _status_signal_from_payload(
                {},
                fallback_signal=_safe_text(row.get("signal")),
            ),
            "action": _safe_text(row.get("action")),

            "entry_price": _safe_float(row.get("entry_price")),
            "target1": _safe_float(row.get("target1")),
            "target2": _safe_float(row.get("target2")),
            "target3": _safe_float(row.get("target3")),
            "target4": _safe_float(row.get("target4")),
            "stop_loss": _safe_float(row.get("stop_loss")),
            "holding": _safe_bool(row.get("holding")),

            "last_signal_label": (
                _safe_text(row.get("signal_code"))
                or _safe_text(row.get("last_signal_label"))
            ),
            "last_signal_time": _safe_text(row.get("last_signal_time")),
            "signal_snapshot_time": _safe_text(row.get("signal_snapshot_time")),

            "last_volume": last_volume,
            "volume": last_volume,
            "snapshot_time": snapshot_time,

            "quote_is_live": quote_is_live,
            "quote_source": quote_source or "postgres_screener_snapshot",

            "signal_is_live": False,
            "signal_is_fallback": True,
            "signal_source": "screener_snapshot_latest",

            "has_buy_today": _safe_bool(row.get("has_buy_today")),
            "has_buy_5": _safe_bool(row.get("has_buy_5")),
            "has_buy_10": _safe_bool(row.get("has_buy_10")),
            "has_buy_20": _safe_bool(row.get("has_buy_20")),
            "has_buy_60": _safe_bool(row.get("has_buy_60")),
            "has_sell_today": _safe_bool(row.get("has_sell_today")),
            "has_sell_5": _safe_bool(row.get("has_sell_5")),
            "has_sell_10": _safe_bool(row.get("has_sell_10")),
            "has_sell_20": _safe_bool(row.get("has_sell_20")),
            "has_sell_60": _safe_bool(row.get("has_sell_60")),
        }

        if signal_view:
            base_item = apply_realtime_signal_view_to_item(base_item, signal_view)

            base_item["signal"] = (
                signal_view.get("system_signal_label")
                or signal_view.get("signal")
                or base_item.get("signal")
            )
            base_item["signal_status"] = (
                signal_view.get("system_signal_status")
                or signal_view.get("signal_status")
                or base_item.get("signal_status")
            )
            base_item["signal_code"] = (
                signal_view.get("latest_signal_code")
                or signal_view.get("signal_code")
                or base_item.get("signal_code")
            )
            base_item["signal_side"] = (
                signal_view.get("event_signal_side")
                or signal_view.get("signal_side")
            )

            base_item["system_signal"] = signal_view.get("system_signal")
            base_item["system_signal_label"] = signal_view.get("system_signal_label")
            base_item["system_signal_status"] = signal_view.get("system_signal_status")

            base_item["event_signal_code"] = signal_view.get("event_signal_code")
            base_item["event_signal_side"] = signal_view.get("event_signal_side")
            base_item["event_signal_date"] = signal_view.get("event_signal_date")

            base_item["latest_signal_code"] = signal_view.get("latest_signal_code")
            base_item["latest_signal_side"] = signal_view.get("latest_signal_side")
            base_item["latest_signal_time"] = signal_view.get("latest_signal_time")

            base_item["recommendation"] = signal_view.get("recommendation")
            base_item["action"] = signal_view.get("recommendation") or signal_view.get("action")

            base_item["last_signal_label"] = (
                signal_view.get("latest_signal_code")
                or signal_view.get("signal_code")
                or base_item.get("last_signal_label")
            )
            base_item["last_signal_time"] = (
                signal_view.get("latest_signal_time")
                or signal_view.get("last_signal_time")
                or base_item.get("last_signal_time")
            )
            base_item["signal_snapshot_time"] = (
                signal_view.get("signal_snapshot_time")
                or signal_view.get("updated_at")
                or base_item.get("signal_snapshot_time")
            )

            base_item["signal_is_live"] = bool(signal_view.get("signal_is_live"))
            base_item["signal_is_fallback"] = bool(signal_view.get("signal_is_fallback"))
            base_item["signal_source"] = signal_view.get("source")

        items.append(base_item)

    return items


def get_screener_payload(
    *,
    mode: str = "mid",
    timeframe: str = "D",
    page: int = DEFAULT_PAGE,
    page_size: int = DEFAULT_PAGE_SIZE,
    signal: str | None = None,
    signal_code: str | None = None,
    exchange: str | None = None,
    industry: str | None = None,
    holding: str | None = None,
    keyword: str | None = None,
    lookback: int = 20,
    system_side: str | None = None,
    price_rule: str | None = None,
    volume_rule: str | None = None,
    ma_rule: str | None = None,
    macd_rule: str | None = None,
    bb_rule: str | None = None,
    rsi_rule: str | None = None,
    psar_rule: str | None = None,
    ichimoku_rule: str | None = None,
    sort_by: str | None = None,
) -> dict:
    clean_mode = _normalize_mode(mode)
    clean_timeframe = _normalize_timeframe(timeframe)
    clean_page = _normalize_page(page)
    clean_page_size = _normalize_page_size(page_size)
    offset = (clean_page - 1) * clean_page_size

    where_sql, params = _build_where_clause(
        signal=signal,
        signal_code=signal_code,
        exchange=exchange,
        industry=industry,
        holding=holding,
        keyword=keyword,
        lookback=lookback,
        system_side=system_side,
        price_rule=price_rule,
        volume_rule=volume_rule,
        ma_rule=ma_rule,
        macd_rule=macd_rule,
        bb_rule=bb_rule,
        rsi_rule=rsi_rule,
        psar_rule=psar_rule,
        ichimoku_rule=ichimoku_rule,
    )

    order_sql = _build_order_by(sort_by)

    summary = _load_summary(
        mode=clean_mode,
        timeframe=clean_timeframe,
        where_sql=where_sql,
        params=params,
    )

    total = _safe_int(summary.get("total"), 0)

    rows = _load_snapshot_rows(
        mode=clean_mode,
        timeframe=clean_timeframe,
        where_sql=where_sql,
        params=params,
        order_sql=order_sql,
        limit=clean_page_size,
        offset=offset,
    )

    items = _apply_realtime_overlay(
        rows=rows,
        mode=clean_mode,
        timeframe=clean_timeframe,
    )

    exchange_filter = _normalize_exchange_for_display(exchange) if exchange else None
    
    display_summary = _build_summary_from_items(items, failed=0)
    display_summary["total"] = total

    return {
        "source": "postgres_base_redis_overlay",
        "summary": display_summary,
        "pagination": _build_pagination(
            page=clean_page,
            page_size=clean_page_size,
            total=total,
        ),
        "items": items,
        "errors": [],
        "filters": {
            "page": clean_page,
            "page_size": clean_page_size,
            "signal": signal,
            "signal_code": signal_code,
            "exchange": exchange_filter,
            "industry": industry,
            "holding": holding,
            "keyword": keyword,
            "lookback": lookback,
            "system_side": system_side,
            "price_rule": price_rule,
            "volume_rule": volume_rule,
            "ma_rule": ma_rule,
            "macd_rule": macd_rule,
            "bb_rule": bb_rule,
            "rsi_rule": rsi_rule,
            "psar_rule": psar_rule,
            "ichimoku_rule": ichimoku_rule,
            "sort_by": sort_by or "recent_signal",
        },
        "meta": {
            "industries": _load_meta_values("industry"),
            "exchanges": EXCHANGE_DISPLAY_ORDER.copy(),
            "default_sort": "recent_signal",
            "default_page_size": DEFAULT_PAGE_SIZE,
            "max_page_size": MAX_PAGE_SIZE,
            "realtime_max_symbols": REALTIME_MAX_SYMBOLS,
        },
    }
