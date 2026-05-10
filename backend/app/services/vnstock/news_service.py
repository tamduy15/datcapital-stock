from typing import Any

import pandas as pd
from vnstock_data import Reference


def _safe_str(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return str(value)
    except Exception:
        return None


def _pick(row: pd.Series, candidates: list[str]) -> Any:
    for key in candidates:
        if key in row and row.get(key) is not None and not pd.isna(row.get(key)):
            return row.get(key)
    return None


def _normalize_rows(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty:
        return []

    results: list[dict] = []

    for _, row in df.iterrows():
        results.append(
            {
                "title": _safe_str(
                    _pick(row, ["title", "headline", "event_name", "name"])
                ),
                "summary": _safe_str(
                    _pick(row, ["summary", "description", "content", "event_desc"])
                ),
                "source": _safe_str(
                    _pick(row, ["source", "publisher", "provider"])
                ),
                "published_at": _safe_str(
                    _pick(row, ["published_at", "date", "event_date", "datetime"])
                ),
                "url": _safe_str(
                    _pick(row, ["url", "link"])
                ),
                "symbol": _safe_str(
                    _pick(row, ["symbol", "ticker", "code"])
                ),
                "category": _safe_str(
                    _pick(row, ["category", "event_type", "type"])
                ),
            }
        )

    return results


def get_market_news_events(limit: int = 6) -> dict:
    ref = Reference()

    market_events_df = ref.events.calendar()
    market_special_df = ref.events.market()

    # Vnstock docs bạn upload có company().news/events(), còn market news chung
    # trong tài liệu upload hiện thiên về vnstock_news. Tạm thời homepage sẽ dùng
    # market events làm dữ liệu thật trước, còn market_news để trống hoặc nối sau.
    # Khi cần có thể dùng vnstock_news/pipeline làm nguồn bổ sung.
    market_events = _normalize_rows(market_events_df)[:limit]
    market_special = _normalize_rows(market_special_df)[:limit]

    return {
        "market_news": [],
        "market_events": market_events,
        "market_special_events": market_special,
    }


def get_company_news_events(symbol: str, limit: int = 10) -> dict:
    company_ref = Reference().company(symbol=symbol)

    company_news_df = company_ref.news()
    company_events_df = company_ref.events()

    return {
        "company_news": _normalize_rows(company_news_df)[:limit],
        "company_events": _normalize_rows(company_events_df)[:limit],
    }