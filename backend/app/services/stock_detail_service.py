from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse
import re
import traceback

import pandas as pd
from vnstock_data import Fundamental, Listing, Market, Reference

from app.db.repos.company_cache_repo import (
    get_company_profile_cache,
    get_company_news_cache,
    get_company_events_cache,
    upsert_company_profile_cache,
    replace_company_news_cache,
    replace_company_events_cache,
)
from app.db.repos.live_quote_repo import get_live_quote
from app.services.realtime_signal_view_service import get_realtime_signal_view
from app.services.signal_snapshot_service import (
    load_signal_snapshot,
    infer_action_from_snapshot,
)


def _safe_str(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        text = str(value).strip()
        return text or None
    except Exception:
        return None


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return int(float(value))
    except Exception:
        return None

def _first_not_none(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _dict_text(payload: dict | None, *keys: str) -> str | None:
    if not payload:
        return None

    for key in keys:
        value = payload.get(key)
        text = _safe_str(value)
        if text:
            return text

    return None


def _dict_float(payload: dict | None, *keys: str) -> float | None:
    if not payload:
        return None

    for key in keys:
        value = _safe_float(payload.get(key))
        if value is not None:
            return value

    return None


def _dict_bool(payload: dict | None, *keys: str) -> bool | None:
    if not payload:
        return None

    for key in keys:
        value = payload.get(key)
        if value is None:
            continue
        return bool(value)

    return None

def _scale_price(value: Any) -> float | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    return raw / 1000.0


def _first_row(df: pd.DataFrame) -> pd.Series | None:
    if df is None or df.empty:
        return None
    return df.iloc[0]


def _empty_df() -> pd.DataFrame:
    return pd.DataFrame()


def _safe_df_call(fn, label: str) -> pd.DataFrame:
    try:
        result = fn()
        if isinstance(result, pd.DataFrame):
            return result
        return _empty_df()
    except Exception as exc:
        print(f"[stock_detail_service] {label} failed: {exc}")
        traceback.print_exc()
        return _empty_df()


def _pick(row: pd.Series | None, *keys: str):
    if row is None:
        return None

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


def _resolve_display_price(quote_row: pd.Series | None) -> float | None:
    if quote_row is None:
        return None

    candidates = [
        _scale_price(_pick(quote_row, "close_price", "last_price")),
        _scale_price(_pick(quote_row, "reference_price")),
        _scale_price(_pick(quote_row, "open_price")),
        _scale_price(_pick(quote_row, "high_price")),
        _scale_price(_pick(quote_row, "low_price")),
        _scale_price(_pick(quote_row, "ask_price_1")),
        _scale_price(_pick(quote_row, "bid_price_1")),
    ]

    for value in candidates:
        if value is not None and value > 0:
            return value

    return None


def _extract_company_name_from_profile(profile: str | None, symbol: str) -> str | None:
    if not profile:
        return None

    match = re.match(r"^\s*(.+?)\s*\(" + re.escape(symbol) + r"\)", profile)
    if match:
        return match.group(1).strip()

    first_sentence = profile.split(".")[0].strip()
    if 3 <= len(first_sentence) <= 160:
        return first_sentence

    return None


def _format_public_date(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, (int, float)):
        try:
            dt = datetime.fromtimestamp(float(value) / 1000.0, tz=timezone.utc)
            return dt.isoformat()
        except Exception:
            pass

    return _safe_str(value)


def _source_name_from_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        netloc = urlparse(url).netloc.lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        return netloc or None
    except Exception:
        return None


def _get_nearest_target_info(
    current_price: float | None,
    targets: list[float | None],
) -> tuple[str | None, float | None]:
    if current_price is None:
        return None, None

    valid_targets: list[tuple[str, float]] = []
    for idx, value in enumerate(targets, start=1):
      if value is None:
        continue
      valid_targets.append((f"Target {idx}", value))

    if not valid_targets:
        return None, None

    for label, value in valid_targets:
        if current_price < value:
            return label, value

    return valid_targets[-1]


@lru_cache(maxsize=1)
def _load_listing_company_meta() -> dict[str, dict]:
    df = Listing(source="vci").symbols_by_industries()

    meta: dict[str, dict] = {}
    if df is None or df.empty:
        return meta

    for symbol, group in df.groupby("symbol"):
        company_name = None
        for _, row in group.iterrows():
            company_name = _safe_str(row.get("organ_name"))
            if company_name:
                break

        row_level_4 = group[group["icb_level"] == 4]
        row_level_3 = group[group["icb_level"] == 3]
        row_level_2 = group[group["icb_level"] == 2]
        row_level_1 = group[group["icb_level"] == 1]

        industry = None
        if not row_level_4.empty:
            industry = _safe_str(row_level_4.iloc[0].get("icb_name"))
        elif not row_level_3.empty:
            industry = _safe_str(row_level_3.iloc[0].get("icb_name"))

        sector = None
        if not row_level_2.empty:
            sector = _safe_str(row_level_2.iloc[0].get("icb_name"))
        elif not row_level_1.empty:
            sector = _safe_str(row_level_1.iloc[0].get("icb_name"))

        meta[str(symbol).upper()] = {
            "company_name": company_name,
            "industry": industry,
            "sector": sector,
        }

    return meta


def _get_listing_company_meta(symbol: str) -> dict:
    try:
        return _load_listing_company_meta().get(symbol.upper(), {})
    except Exception as exc:
        print(f"[stock_detail_service] listing meta failed for {symbol}: {exc}")
        traceback.print_exc()
        return {}


def get_stock_detail_payload(symbol: str) -> dict:
    symbol = symbol.upper()

    ref = Reference()
    company_ref = ref.company(symbol=symbol)
    fundamental = Fundamental().equity(symbol=symbol)
    market = Market()

    info_df = _safe_df_call(lambda: company_ref.info(), f"{symbol} company.info")
    news_df = _safe_df_call(lambda: company_ref.news(), f"{symbol} company.news")
    events_df = _safe_df_call(lambda: company_ref.events(), f"{symbol} company.events")

    ratio_df = _safe_df_call(lambda: fundamental.ratio(), f"{symbol} fundamental.ratio")
    quote_df = _safe_df_call(lambda: market.equity(symbol).quote(), f"{symbol} market.quote")
    summary_df = _safe_df_call(lambda: market.equity(symbol).summary(), f"{symbol} market.summary")

    info_row = _first_row(info_df)
    ratio_row = _first_row(ratio_df)
    quote_row = _first_row(quote_df)
    summary_row = _first_row(summary_df)

    industry = _safe_str(_pick(info_row, "industry", "icb_name3", "icb_name2", "business_line"))
    sector = _safe_str(_pick(info_row, "sector", "icb_name2", "icb_name1"))
    profile = _safe_str(_pick(info_row, "profile", "company_profile", "description"))
    history = _safe_str(_pick(info_row, "history"))
    charter_capital = _safe_int(_pick(info_row, "charter_capital", "charter_capital_value"))
    issued_share = _safe_int(_pick(info_row, "issued_share", "listed_shares", "shares_outstanding"))
    company_name = _safe_str(_pick(info_row, "company_name", "organ_name", "short_name", "name"))

    if not company_name:
        company_name = _extract_company_name_from_profile(profile, symbol)

    listing_meta = _get_listing_company_meta(symbol)
    if not company_name:
        company_name = listing_meta.get("company_name")
    if not industry:
        industry = listing_meta.get("industry")
    if not sector:
        sector = listing_meta.get("sector")

    profile_cache = get_company_profile_cache(symbol)
    cached_exchange = None
    if profile_cache:
        company_name = company_name or _safe_str(profile_cache.get("company_name"))
        industry = industry or _safe_str(profile_cache.get("industry"))
        sector = sector or _safe_str(profile_cache.get("sector"))
        cached_exchange = _safe_str(profile_cache.get("exchange"))
        profile = profile or _safe_str(profile_cache.get("description"))
        history = history or _safe_str(profile_cache.get("history"))
        charter_capital = (
            charter_capital
            if charter_capital is not None
            else _safe_int(profile_cache.get("charter_capital"))
        )
        issued_share = (
            issued_share
            if issued_share is not None
            else _safe_int(profile_cache.get("issued_share"))
        )

    exchange = _safe_str(_pick(quote_row, "exchange", "listed_exchange")) or cached_exchange
    reference_price = _scale_price(_pick(quote_row, "reference_price"))
    open_price = _scale_price(_pick(quote_row, "open_price"))
    high_price = _scale_price(_pick(quote_row, "high_price"))
    low_price = _scale_price(_pick(quote_row, "low_price"))
    close_price = _resolve_display_price(quote_row)

    live_quote = get_live_quote(symbol) or {}

    live_price = _dict_float(live_quote, "last_price", "price")
    live_reference_price = _dict_float(live_quote, "reference_price", "basic_price")
    live_open_price = _dict_float(live_quote, "open")
    live_high_price = _dict_float(live_quote, "high")
    live_low_price = _dict_float(live_quote, "low")

    if live_price is not None:
        close_price = live_price

    if live_reference_price is not None:
        reference_price = live_reference_price

    if live_open_price is not None:
        open_price = live_open_price

    if live_high_price is not None:
        high_price = live_high_price

    if live_low_price is not None:
        low_price = live_low_price

    quote_source = _dict_text(live_quote, "source", "source_orderbook")
    quote_is_live = bool(live_quote.get("quote_is_live")) or str(
        quote_source or ""
    ).startswith("dnse_")
    quote_snapshot_time = _dict_text(live_quote, "snapshot_time", "updated_at")

    foreign_buy_volume = _safe_int(_pick(quote_row, "foreign_buy_volume"))
    foreign_sell_volume = _safe_int(_pick(quote_row, "foreign_sell_volume"))

    change_value = _dict_float(live_quote, "change_value", "change")
    change_pct = _dict_float(live_quote, "change_pct")

    if change_value is None and close_price is not None and reference_price is not None:
        change_value = close_price - reference_price

    if change_pct is None and change_value is not None and reference_price not in (None, 0):
        change_pct = (change_value / reference_price) * 100.0

    snapshot = load_signal_snapshot(symbol, mode="mid", timeframe="D")
    signal_view = get_realtime_signal_view(symbol)

    fallback_signal_code = _safe_str(
        snapshot.get("signal_code")
        or snapshot.get("last_signal_label")
        or snapshot.get("last_signal_code")
    )

    signal = (
        _dict_text(signal_view, "system_signal_label", "signal", "label")
        or "Nắm giữ"
    )

    signal_status = _dict_text(
        signal_view,
        "system_signal_status",
        "signal_status",
        "status",
    )

    action = (
        _dict_text(signal_view, "recommendation", "action")
        or infer_action_from_snapshot(snapshot)
    )

    snapshot_target1 = _first_not_none(
        _dict_float(signal_view, "target1", "target"),
        _safe_float(snapshot.get("target1")),
    )
    snapshot_target2 = _first_not_none(
        _dict_float(signal_view, "target2"),
        _safe_float(snapshot.get("target2")),
    )
    snapshot_target3 = _first_not_none(
        _dict_float(signal_view, "target3"),
        _safe_float(snapshot.get("target3")),
    )
    snapshot_target4 = _first_not_none(
        _dict_float(signal_view, "target4"),
        _safe_float(snapshot.get("target4")),
    )
    snapshot_stoploss = _first_not_none(
        _dict_float(signal_view, "stop_loss", "stoploss"),
        _safe_float(snapshot.get("stop_loss")),
    )
    snapshot_entry_price = _first_not_none(
        _dict_float(signal_view, "entry_price"),
        _safe_float(snapshot.get("entry_price")),
    )

    runtime_holding = _dict_bool(signal_view, "holding")
    snapshot_holding = (
        runtime_holding
        if runtime_holding is not None
        else bool(snapshot.get("holding") or False)
    )

    snapshot_signal_code = (
        _dict_text(signal_view, "latest_signal_code", "signal_code", "last_signal_code")
        or fallback_signal_code
    )

    snapshot_signal_side = _dict_text(
        signal_view,
        "event_signal_side",
        "signal_side",
        "side",
    )

    snapshot_candle_state = (
        _dict_text(signal_view, "candle_state")
        or _safe_str(snapshot.get("candle_state"))
    )

    snapshot_trailing_stop = _first_not_none(
        _dict_float(signal_view, "trailing_stop"),
        _safe_float(snapshot.get("trailing_stop")),
    )

    signal_source = _dict_text(signal_view, "source")
    signal_is_live = bool(signal_view.get("signal_is_live")) if signal_view else False
    signal_is_fallback = bool(signal_view.get("signal_is_fallback")) if signal_view else True

    event_signal_code = _dict_text(signal_view, "event_signal_code")
    event_signal_side = _dict_text(signal_view, "event_signal_side")
    event_signal_date = _dict_text(signal_view, "event_signal_date")

    latest_signal_code = _dict_text(signal_view, "latest_signal_code", "signal_code")
    latest_signal_side = _dict_text(signal_view, "latest_signal_side")
    latest_signal_time = _dict_text(signal_view, "latest_signal_time", "last_signal_time")

    nearest_target_label, nearest_target_value = _get_nearest_target_info(
        close_price,
        [snapshot_target1, snapshot_target2, snapshot_target3, snapshot_target4],
    )

    summary_pe = _safe_float(_pick(summary_row, "pe"))
    summary_pb = _safe_float(_pick(summary_row, "pb"))
    summary_roe = _safe_float(_pick(summary_row, "roe"))
    market_cap = _safe_float(_pick(summary_row, "market_cap"))
    eps = _safe_float(_pick(summary_row, "eps"))
    bvps = _safe_float(_pick(summary_row, "bvps"))
    high_52w = _scale_price(_pick(summary_row, "high_52w"))
    low_52w = _scale_price(_pick(summary_row, "low_52w"))
    foreign_ownership_pct = _safe_float(_pick(summary_row, "foreign_ownership_pct"))
    beta = _safe_float(_pick(summary_row, "beta"))
    change_1m = _safe_float(_pick(summary_row, "change_1m"))
    change_1y = _safe_float(_pick(summary_row, "change_1y"))

    trailing_eps = _safe_float(_pick(ratio_row, "trailing_eps"))
    book_value_per_share = _safe_float(_pick(ratio_row, "book_value_per_share"))
    ratio_pe = _safe_float(_pick(ratio_row, "pe"))
    ratio_pb = _safe_float(_pick(ratio_row, "pb"))
    ps = _safe_float(_pick(ratio_row, "ps"))
    ratio_beta = _safe_float(_pick(ratio_row, "beta"))
    ev_ebit = _safe_float(_pick(ratio_row, "ev_ebit"))
    ev_ebitda = _safe_float(_pick(ratio_row, "ev_ebitda"))
    ratio_period = _safe_str(_pick(ratio_row, "period"))

    company_news: list[dict] = []
    if news_df is not None and not news_df.empty:
        for _, row in news_df.head(8).iterrows():
            news_url = (
                _safe_str(row.get("news_source_link"))
                or _safe_str(row.get("source_url"))
                or _safe_str(row.get("url"))
            )
            company_news.append(
                {
                    "title": _safe_str(row.get("news_title")) or _safe_str(row.get("title")),
                    "summary": _safe_str(row.get("news_short_content")) or _safe_str(row.get("summary")),
                    "published_at": _format_public_date(row.get("public_date") or row.get("published_at")),
                    "source": _source_name_from_url(news_url) or _safe_str(row.get("source")),
                    "url": news_url,
                    "image_url": _safe_str(row.get("news_image_url")),
                    "subtitle": _safe_str(row.get("news_sub_title")),
                }
            )

    company_events: list[dict] = []
    if events_df is not None and not events_df.empty:
        for _, row in events_df.head(8).iterrows():
            company_events.append(
                {
                    "title": _safe_str(row.get("event_title")) or _safe_str(row.get("event_list_name")),
                    "summary": _safe_str(row.get("event_list_name")) or _safe_str(row.get("summary")),
                    "published_at": _format_public_date(row.get("public_date")),
                    "issue_date": _format_public_date(row.get("issue_date")),
                    "record_date": _format_public_date(row.get("record_date")),
                    "exright_date": _format_public_date(row.get("exright_date")),
                    "source": "Vnstock",
                    "url": _safe_str(row.get("source_url")) or _safe_str(row.get("url")),
                    "event_code": _safe_str(row.get("event_list_code")),
                    "ratio": _safe_float(row.get("ratio")),
                    "value": _safe_float(row.get("value")),
                }
            )

    cached_news = get_company_news_cache(symbol, limit=8)
    cached_events = get_company_events_cache(symbol, limit=8)

    if not company_news and cached_news:
        company_news = cached_news

    if not company_events and cached_events:
        company_events = cached_events

    if company_name or profile or history:
        upsert_company_profile_cache(
            symbol=symbol,
            company_name=company_name,
            industry=industry,
            sector=sector,
            exchange=exchange,
            description=profile,
            history=history,
            charter_capital=charter_capital,
            issued_share=issued_share,
            source="vnstock",
        )

    if company_news:
        replace_company_news_cache(symbol, company_news)

    if company_events:
        replace_company_events_cache(symbol, company_events)

    return {
        "symbol": symbol,
        "header": {
            "symbol": symbol,
            "company_name": company_name,
            "industry": industry,
            "sector": sector,
            "exchange": exchange,
            "price": close_price,
            "change_value": change_value,
            "change_pct": change_pct,
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "reference_price": reference_price,
            "quote_is_live": quote_is_live,
            "quote_source": quote_source,
            "quote_snapshot_time": quote_snapshot_time,
            "foreign_buy_volume": foreign_buy_volume,
            "foreign_sell_volume": foreign_sell_volume,
            "signal": signal,
            "signal_status": signal_status,
            "system_signal": signal_status,
            "system_signal_label": signal,
            "system_signal_status": signal_status,

            "action": action,
            "recommendation": action,

            "target": nearest_target_value,
            "target_label": nearest_target_label or "Target gần",
            "target1": snapshot_target1,
            "target2": snapshot_target2,
            "target3": snapshot_target3,
            "target4": snapshot_target4,
            "stoploss": snapshot_stoploss,
            "stop_loss": snapshot_stoploss,
            "entry_price": snapshot_entry_price,
            "holding": snapshot_holding,

            "signal_code": snapshot_signal_code,
            "signal_side": snapshot_signal_side,

            "latest_signal_code": latest_signal_code,
            "latest_signal_side": latest_signal_side,
            "latest_signal_time": latest_signal_time,

            "event_signal_code": event_signal_code,
            "event_signal_side": event_signal_side,
            "event_signal_date": event_signal_date,

            "candle_state": snapshot_candle_state,
            "trailing_stop": snapshot_trailing_stop,

            "signal_is_live": signal_is_live,
            "signal_is_fallback": signal_is_fallback,
            "signal_source": signal_source,
        },
        "company": {
            "company_name": company_name,
            "industry": industry,
            "sector": sector,
            "exchange": exchange,
            "description": profile,
            "history": history,
            "charter_capital": charter_capital,
            "issued_share": issued_share,
            "ratios": {
                "period": ratio_period,
                "pe": summary_pe if summary_pe is not None else ratio_pe,
                "pb": summary_pb if summary_pb is not None else ratio_pb,
                "roe": summary_roe,
                "market_cap": market_cap,
                "eps": eps if eps is not None else trailing_eps,
                "bvps": bvps if bvps is not None else book_value_per_share,
                "ps": ps,
                "beta": beta if beta is not None else ratio_beta,
                "ev_ebit": ev_ebit,
                "ev_ebitda": ev_ebitda,
                "high_52w": high_52w,
                "low_52w": low_52w,
                "change_1m": change_1m,
                "change_1y": change_1y,
                "foreign_ownership_pct": foreign_ownership_pct,
            },
        },
        "company_news": company_news,
        "company_events": company_events,
    }