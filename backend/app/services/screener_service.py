from __future__ import annotations

from typing import Any

import pandas as pd

from app.db.duckdb import get_duckdb_connection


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


def _safe_bool(value: Any) -> bool:
    if value is None:
        return False
    try:
        if pd.isna(value):
            return False
    except Exception:
        pass
    return bool(value)


def _safe_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
    except Exception:
        pass
    try:
        return int(value)
    except Exception:
        return default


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
) -> tuple[str, list[Any]]:
    where_parts = ["1=1"]
    params: list[Any] = []

    if signal:
      where_parts.append("UPPER(s.signal) = ?")
      params.append(signal.upper())

    if signal_code:
      where_parts.append("UPPER(s.signal_code) = ?")
      params.append(signal_code.upper())

    if exchange:
      where_parts.append("UPPER(s.exchange) = ?")
      params.append(exchange.upper())

    if industry:
      where_parts.append("UPPER(s.industry) = ?")
      params.append(industry.upper())

    if holding == "true":
      where_parts.append("s.holding = TRUE")
    elif holding == "false":
      where_parts.append("s.holding = FALSE")

    if keyword:
      where_parts.append(
          """
          (
            UPPER(COALESCE(s.symbol, '')) LIKE ?
            OR UPPER(COALESCE(s.company_name, '')) LIKE ?
            OR UPPER(COALESCE(s.industry, '')) LIKE ?
          )
          """
      )
      kw = f"%{keyword.strip().upper()}%"
      params.extend([kw, kw, kw])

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
      col = allowed_price_rules.get(price_rule)
      if col:
          where_parts.append(f"s.{col} = TRUE")

    if volume_rule:
      if volume_rule in {"lt_100k", "100k_500k", "gte_500k"}:
          where_parts.append("s.avg_volume_bucket = ?")
          params.append(volume_rule)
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
      col = allowed_ma_rules.get(ma_rule)
      if col:
          where_parts.append(f"s.{col} = TRUE")

    if macd_rule:
      allowed_macd_rules = {
          "macd_cross_up_signal": "macd_cross_up_signal",
          "macd_above_signal": "macd_above_signal",
      }
      col = allowed_macd_rules.get(macd_rule)
      if col:
          where_parts.append(f"s.{col} = TRUE")

    if bb_rule:
      allowed_bb_rules = {
          "bb_break_upper": "bb_break_upper",
          "bb_break_lower": "bb_break_lower",
          "bb_touch_upper": "bb_touch_upper",
          "bb_touch_lower": "bb_touch_lower",
      }
      col = allowed_bb_rules.get(bb_rule)
      if col:
          where_parts.append(f"s.{col} = TRUE")

    if rsi_rule:
      allowed_rsi_rules = {
          "rsi_ge_70": "rsi_ge_70",
          "rsi_le_30": "rsi_le_30",
      }
      col = allowed_rsi_rules.get(rsi_rule)
      if col:
          where_parts.append(f"s.{col} = TRUE")

    if psar_rule:
      allowed_psar_rules = {
          "psar_cross_up": "psar_cross_up",
          "price_above_psar": "price_above_psar",
      }
      col = allowed_psar_rules.get(psar_rule)
      if col:
          where_parts.append(f"s.{col} = TRUE")

    if ichimoku_rule:
      allowed_ichimoku_rules = {
          "price_above_ichimoku_cloud": "price_above_ichimoku_cloud",
      }
      col = allowed_ichimoku_rules.get(ichimoku_rule)
      if col:
          where_parts.append(f"s.{col} = TRUE")

    return " AND ".join(where_parts), params


def _build_order_by(sort_by: str | None) -> str:
    if sort_by == "symbol_asc":
        return "ORDER BY s.symbol ASC"

    if sort_by == "price_desc":
        return "ORDER BY COALESCE(q.last_price, s.price, 0) DESC, s.symbol ASC"

    if sort_by == "change_pct_desc":
        return "ORDER BY COALESCE(q.change_pct, s.change_pct, 0) DESC, s.symbol ASC"

    if sort_by == "volume_desc":
        return "ORDER BY COALESCE(q.volume, s.volume, 0) DESC NULLS LAST, s.symbol ASC"

    return """
    ORDER BY
      s.last_signal_time DESC NULLS LAST,
      COALESCE(q.volume, s.volume, 0) DESC NULLS LAST,
      s.symbol ASC
    """


def get_screener_meta() -> dict:
    with get_duckdb_connection() as con:
        industries_df = con.execute(
            """
            SELECT DISTINCT industry
            FROM screener_snapshot_latest
            WHERE industry IS NOT NULL
              AND TRIM(industry) <> ''
            ORDER BY industry
            """
        ).df()

        exchanges_df = con.execute(
            """
            SELECT DISTINCT exchange
            FROM screener_snapshot_latest
            WHERE exchange IS NOT NULL
              AND TRIM(exchange) <> ''
            ORDER BY exchange
            """
        ).df()

        modes_df = con.execute(
            """
            SELECT DISTINCT mode
            FROM screener_snapshot_latest
            WHERE mode IS NOT NULL
              AND TRIM(mode) <> ''
            ORDER BY mode
            """
        ).df()

        timeframes_df = con.execute(
            """
            SELECT DISTINCT timeframe
            FROM screener_snapshot_latest
            WHERE timeframe IS NOT NULL
              AND TRIM(timeframe) <> ''
            ORDER BY timeframe
            """
        ).df()

    return {
        "industries": [str(x) for x in industries_df["industry"].tolist()],
        "exchanges": [str(x) for x in exchanges_df["exchange"].tolist()],
        "available_modes": [str(x) for x in modes_df["mode"].tolist()],
        "available_timeframes": [str(x) for x in timeframes_df["timeframe"].tolist()],
    }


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

    base_where = f"""
      WHERE {where_sql}
        AND UPPER(s.mode) = ?
        AND UPPER(s.timeframe) = ?
    """
    base_params = list(params) + [mode.upper(), timeframe.upper()]

    query_sql = f"""
      SELECT
        s.symbol,
        s.company_name,
        s.industry,
        s.exchange,
        COALESCE(q.last_price, s.price) AS price,
        COALESCE(q.change, s.change_value) AS change_value,
        COALESCE(q.change_pct, s.change_pct) AS change_pct,
        s.signal,
        s.signal_code,
        COALESCE(s.action, s.signal_side) AS action,
        s.entry_price,
        s.target1,
        s.target2,
        s.target3,
        s.stop_loss,
        s.holding,
        s.last_signal_label,
        s.last_signal_time,
        COALESCE(q.volume, s.volume) AS last_volume,
        COALESCE(q.snapshot_time, s.snapshot_time) AS snapshot_time
      FROM screener_snapshot_latest s
      LEFT JOIN quote_snapshot_latest q
        ON UPPER(q.symbol) = UPPER(s.symbol)
      {base_where}
      {order_sql}
    """

    count_sql = f"""
      SELECT
        COUNT(*) AS total,
        SUM(CASE WHEN s.signal = 'BUY' THEN 1 ELSE 0 END) AS buy,
        SUM(CASE WHEN s.signal = 'HOLD' THEN 1 ELSE 0 END) AS hold,
        SUM(CASE WHEN s.signal = 'SELL' THEN 1 ELSE 0 END) AS sell
      FROM screener_snapshot_latest s
      {base_where}
    """

    with get_duckdb_connection() as con:
        items_df = con.execute(query_sql, base_params).df()
        summary_df = con.execute(count_sql, base_params).df()

    summary_row = summary_df.iloc[0] if not summary_df.empty else None

    items: list[dict] = []
    for _, row in items_df.iterrows():
        items.append(
            {
                "symbol": _safe_text(row.get("symbol")),
                "company_name": _safe_text(row.get("company_name")),
                "industry": _safe_text(row.get("industry")),
                "exchange": _safe_text(row.get("exchange")),
                "price": _safe_float(row.get("price")),
                "change_value": _safe_float(row.get("change_value")),
                "change_pct": _safe_float(row.get("change_pct")),
                "signal": _safe_text(row.get("signal")) or "HOLD",
                "signal_code": _safe_text(row.get("signal_code")),
                "action": _safe_text(row.get("action")),
                "entry_price": _safe_float(row.get("entry_price")),
                "target1": _safe_float(row.get("target1")),
                "target2": _safe_float(row.get("target2")),
                "target3": _safe_float(row.get("target3")),
                "stop_loss": _safe_float(row.get("stop_loss")),
                "holding": _safe_bool(row.get("holding")),
                "last_signal_label": _safe_text(row.get("last_signal_label")),
                "last_signal_time": _safe_text(row.get("last_signal_time")),
                "last_volume": _safe_float(row.get("last_volume")),
                "snapshot_time": _safe_text(row.get("snapshot_time")),
            }
        )

    return {
        "summary": {
            "total": _safe_int(summary_row["total"]) if summary_row is not None else 0,
            "buy": _safe_int(summary_row["buy"]) if summary_row is not None else 0,
            "hold": _safe_int(summary_row["hold"]) if summary_row is not None else 0,
            "sell": _safe_int(summary_row["sell"]) if summary_row is not None else 0,
            "failed": 0,
        },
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
            "industries": [],
            "default_sort": "last_signal_time_then_volume_desc",
        },
    }