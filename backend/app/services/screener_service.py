from __future__ import annotations

from typing import Any

from app.db.postgres_sync import get_postgres_connection
from app.db.repos.live_quote_repo import get_many_live_quotes
from app.db.repos.live_signal_repo import get_many_live_signals


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "t"}

    return bool(value)


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default

    try:
        return int(value)
    except Exception:
        return default


def _normalize_upper(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None
    return text.upper()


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


def _status_signal_from_payload(signal_payload: dict, fallback_signal: str | None) -> str:
    signal = _normalize_upper(_signal_value(signal_payload, "signal")) or _normalize_upper(fallback_signal)
    signal_code = _normalize_upper(_signal_value(signal_payload, "signal_code", "last_signal_code"))
    signal_side = _normalize_upper(_signal_value(signal_payload, "signal_side", "side"))
    holding = _safe_bool(signal_payload.get("holding"))

    if holding:
        return "HOLD"

    if signal in {"BUY", "HOLD", "SELL"}:
        return signal

    if signal_side in {"BUY", "SELL"}:
        return signal_side

    if signal_code:
        if signal_code.startswith("BUY"):
            return "BUY"
        if signal_code.startswith("SELL"):
            return "SELL"

    return "HOLD"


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
        where_parts.append("UPPER(COALESCE(s.signal_code, '')) = UPPER(%(signal_code)s)")
        params["signal_code"] = signal_code

    if exchange:
        where_parts.append("UPPER(COALESCE(s.exchange, cm.exchange, '')) = UPPER(%(exchange)s)")
        params["exchange"] = exchange

    if industry:
        where_parts.append("UPPER(COALESCE(s.industry, cm.industry, '')) = UPPER(%(industry)s)")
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
        side = system_side.upper()

        if side == "BUY":
            if lookback <= 1:
                where_parts.append("s.has_buy_today = TRUE")
            elif lookback <= 5:
                where_parts.append("s.has_buy_5 = TRUE")
            elif lookback <= 10:
                where_parts.append("s.has_buy_10 = TRUE")
            elif lookback <= 20:
                where_parts.append("s.has_buy_20 = TRUE")
            else:
                where_parts.append("s.has_buy_60 = TRUE")

        elif side == "SELL":
            if lookback <= 1:
                where_parts.append("s.has_sell_today = TRUE")
            elif lookback <= 5:
                where_parts.append("s.has_sell_5 = TRUE")
            elif lookback <= 10:
                where_parts.append("s.has_sell_10 = TRUE")
            elif lookback <= 20:
                where_parts.append("s.has_sell_20 = TRUE")
            else:
                where_parts.append("s.has_sell_60 = TRUE")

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
        elif volume_rule == "spike":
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
    if sort_by == "symbol_asc":
        return "ORDER BY s.symbol ASC"

    if sort_by == "price_desc":
        return "ORDER BY COALESCE(s.price, 0) DESC, s.symbol ASC"

    if sort_by == "change_pct_desc":
        return "ORDER BY COALESCE(s.change_pct, 0) DESC, s.symbol ASC"

    if sort_by == "volume_desc":
        return "ORDER BY COALESCE(s.volume, 0) DESC NULLS LAST, s.symbol ASC"

    return """
    ORDER BY
        s.last_signal_time DESC NULLS LAST,
        COALESCE(s.volume, 0) DESC NULLS LAST,
        s.symbol ASC
    """


def _load_meta_values(column: str) -> list[str]:
    if column not in {"industry", "exchange", "mode", "timeframe"}:
        return []

    sql = f"""
        SELECT DISTINCT {column} AS value
        FROM screener_snapshot_latest
        WHERE {column} IS NOT NULL
          AND TRIM({column}) <> ''
        ORDER BY {column} ASC
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()

    return [str(row["value"]) for row in rows if row.get("value")]


def get_screener_meta() -> dict:
    return {
        "industries": _load_meta_values("industry"),
        "exchanges": _load_meta_values("exchange"),
        "available_modes": _load_meta_values("mode") or ["mid"],
        "available_timeframes": _load_meta_values("timeframe") or ["D"],
    }


def _load_snapshot_rows(
    *,
    mode: str,
    timeframe: str,
    where_sql: str,
    params: dict[str, Any],
    order_sql: str,
) -> list[dict]:
    sql = f"""
        SELECT
            s.symbol,
            COALESCE(s.company_name, cm.company_name) AS company_name,
            COALESCE(s.industry, cm.industry) AS industry,
            COALESCE(s.exchange, cm.exchange) AS exchange,

            s.price,
            s.change_value,
            s.change_pct,
            s.volume,

            s.signal,
            s.signal_code,
            s.signal_side,
            s.action,
            s.entry_price,
            s.target1,
            s.target2,
            s.target3,
            s.stop_loss,
            s.holding,
            s.last_signal_label,
            s.last_signal_time,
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
        FROM screener_snapshot_latest s
        LEFT JOIN company_master cm
          ON UPPER(cm.symbol) = UPPER(s.symbol)
        WHERE {where_sql}
          AND UPPER(s.mode) = UPPER(%(mode)s)
          AND UPPER(s.timeframe) = UPPER(%(timeframe)s)
        {order_sql}
    """

    final_params = dict(params)
    final_params["mode"] = mode
    final_params["timeframe"] = timeframe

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
        FROM screener_snapshot_latest s
        LEFT JOIN company_master cm
          ON UPPER(cm.symbol) = UPPER(s.symbol)
        WHERE {where_sql}
          AND UPPER(s.mode) = UPPER(%(mode)s)
          AND UPPER(s.timeframe) = UPPER(%(timeframe)s)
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
    signal_map = get_many_live_signals(symbols, mode=mode, timeframe=timeframe)

    items: list[dict] = []

    for row in rows:
        symbol = str(row.get("symbol") or "").upper().strip()
        quote = quote_map.get(symbol) or {}
        signal_payload = signal_map.get(symbol) or {}

        price = _safe_float(_quote_value(quote, "price", "last_price"))
        if price is None:
            price = _safe_float(row.get("price"))

        change_value = _safe_float(_quote_value(quote, "change_value", "change"))
        if change_value is None:
            change_value = _safe_float(row.get("change_value"))

        change_pct = _safe_float(_quote_value(quote, "change_pct", "changePercent"))
        if change_pct is None:
            change_pct = _safe_float(row.get("change_pct"))

        last_volume = _safe_float(_quote_value(quote, "volume", "last_volume"))
        if last_volume is None:
            last_volume = _safe_float(row.get("volume"))

        signal = _status_signal_from_payload(signal_payload, fallback_signal=_safe_text(row.get("signal")))

        signal_code = _safe_text(
            _signal_value(signal_payload, "signal_code", "last_signal_code")
        ) or _safe_text(row.get("signal_code"))

        signal_side = _safe_text(
            _signal_value(signal_payload, "signal_side", "side")
        ) or _safe_text(row.get("signal_side"))

        action = (
            _safe_text(_signal_value(signal_payload, "action"))
            or _safe_text(row.get("action"))
            or signal_side
        )

        entry_price = _safe_float(_signal_value(signal_payload, "entry_price"))
        if entry_price is None:
            entry_price = _safe_float(row.get("entry_price"))

        target1 = _safe_float(_signal_value(signal_payload, "target1", "target"))
        if target1 is None:
            target1 = _safe_float(row.get("target1"))

        target2 = _safe_float(_signal_value(signal_payload, "target2"))
        if target2 is None:
            target2 = _safe_float(row.get("target2"))

        target3 = _safe_float(_signal_value(signal_payload, "target3"))
        if target3 is None:
            target3 = _safe_float(row.get("target3"))

        stop_loss = _safe_float(_signal_value(signal_payload, "stop_loss", "stoploss"))
        if stop_loss is None:
            stop_loss = _safe_float(row.get("stop_loss"))

        holding = (
            _safe_bool(signal_payload.get("holding"))
            if signal_payload
            else _safe_bool(row.get("holding"))
        )

        last_signal_time = (
            _safe_text(_signal_value(signal_payload, "updated_at", "snapshot_time", "last_signal_time"))
            or _safe_text(row.get("last_signal_time"))
        )

        snapshot_time = (
            _safe_text(_quote_value(quote, "snapshot_time", "updated_at"))
            or _safe_text(row.get("snapshot_time"))
        )

        items.append(
            {
                "symbol": symbol,
                "company_name": _safe_text(row.get("company_name")),
                "industry": _safe_text(row.get("industry")),
                "exchange": _safe_text(row.get("exchange")) or _safe_text(_quote_value(quote, "exchange")),

                "price": price,
                "change_value": change_value,
                "change_pct": change_pct,
                "reference_price": _safe_float(_quote_value(quote, "reference_price")),
                "signal": signal,
                "signal_code": signal_code,
                "action": action,
                "entry_price": entry_price,
                "target1": target1,
                "target2": target2,
                "target3": target3,
                "stop_loss": stop_loss,
                "holding": holding,
                "last_signal_label": signal_code or _safe_text(row.get("last_signal_label")),
                "last_signal_time": last_signal_time,
                "last_volume": last_volume,
                "snapshot_time": snapshot_time,
            }
        )

    return items


def get_screener_payload(
    *,
    mode: str = "mid",
    timeframe: str = "D",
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

    rows = _load_snapshot_rows(
        mode=mode,
        timeframe=timeframe,
        where_sql=where_sql,
        params=params,
        order_sql=order_sql,
    )

    summary = _load_summary(
        mode=mode,
        timeframe=timeframe,
        where_sql=where_sql,
        params=params,
    )

    items = _apply_realtime_overlay(
        rows=rows,
        mode=mode,
        timeframe=timeframe,
    )

    return {
        "summary": summary,
        "items": items,
        "errors": [],
        "filters": {
            "mode": mode,
            "timeframe": timeframe,
            "signal": signal,
            "signal_code": signal_code,
            "exchange": exchange,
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
            "default_sort": "last_signal_time_then_volume_desc",
        },
    }