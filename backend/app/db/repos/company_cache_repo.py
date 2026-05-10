from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.postgres_sync import get_postgres_connection


def _symbol(symbol: str) -> str:
    return str(symbol or "").strip().upper()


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


def _parse_dt(value: Any):
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text = _safe_text(value)
    if not text:
        return None

    for candidate in [
        text,
        text.replace("Z", "+00:00"),
        text.replace(" ", "T"),
        text.replace(" ", "T").replace("Z", "+00:00"),
    ]:
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            pass

    return None


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def get_company_profile_cache(symbol: str) -> dict | None:
    clean_symbol = _symbol(symbol)

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COALESCE(cp.symbol, cm.symbol) AS symbol,
                    COALESCE(cp.company_name, cm.company_name) AS company_name,
                    COALESCE(cp.industry, cm.industry) AS industry,
                    COALESCE(cp.sector, cm.sector) AS sector,
                    COALESCE(cp.exchange, cm.exchange) AS exchange,
                    cp.description,
                    cp.history,
                    cp.charter_capital,
                    cp.issued_share,
                    cp.source,
                    cp.updated_at
                FROM company_master cm
                LEFT JOIN company_profile_cache cp
                  ON UPPER(cp.symbol) = UPPER(cm.symbol)
                WHERE UPPER(cm.symbol) = %(symbol)s

                UNION ALL

                SELECT
                    cp.symbol,
                    cp.company_name,
                    cp.industry,
                    cp.sector,
                    cp.exchange,
                    cp.description,
                    cp.history,
                    cp.charter_capital,
                    cp.issued_share,
                    cp.source,
                    cp.updated_at
                FROM company_profile_cache cp
                WHERE UPPER(cp.symbol) = %(symbol)s
                  AND NOT EXISTS (
                    SELECT 1
                    FROM company_master cm
                    WHERE UPPER(cm.symbol) = %(symbol)s
                  )
                LIMIT 1
                """,
                {"symbol": clean_symbol},
            )
            row = cur.fetchone()

    if not row:
        return None

    return {
        "symbol": row.get("symbol"),
        "company_name": row.get("company_name"),
        "industry": row.get("industry"),
        "sector": row.get("sector"),
        "exchange": row.get("exchange"),
        "description": row.get("description"),
        "history": row.get("history"),
        "charter_capital": row.get("charter_capital"),
        "issued_share": row.get("issued_share"),
        "source": row.get("source"),
        "updated_at": row.get("updated_at"),
    }


def upsert_company_profile_cache(
    *,
    symbol: str,
    company_name: str | None,
    industry: str | None,
    sector: str | None,
    exchange: str | None,
    description: str | None,
    history: str | None,
    charter_capital: float | None,
    issued_share: float | None,
    source: str = "vnstock",
) -> None:
    clean_symbol = _symbol(symbol)

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                INSERT INTO company_profile_cache (
                    symbol,
                    company_name,
                    industry,
                    sector,
                    exchange,
                    description,
                    history,
                    charter_capital,
                    issued_share,
                    source,
                    updated_at
                )
                VALUES (
                    %(symbol)s,
                    %(company_name)s,
                    %(industry)s,
                    %(sector)s,
                    %(exchange)s,
                    %(description)s,
                    %(history)s,
                    %(charter_capital)s,
                    %(issued_share)s,
                    %(source)s,
                    now()
                )
                ON CONFLICT (symbol) DO UPDATE SET
                    company_name = EXCLUDED.company_name,
                    industry = EXCLUDED.industry,
                    sector = EXCLUDED.sector,
                    exchange = EXCLUDED.exchange,
                    description = EXCLUDED.description,
                    history = EXCLUDED.history,
                    charter_capital = EXCLUDED.charter_capital,
                    issued_share = EXCLUDED.issued_share,
                    source = EXCLUDED.source,
                    updated_at = now()
                """,
                {
                    "symbol": clean_symbol,
                    "company_name": _safe_text(company_name),
                    "industry": _safe_text(industry),
                    "sector": _safe_text(sector),
                    "exchange": _safe_text(exchange),
                    "description": _safe_text(description),
                    "history": _safe_text(history),
                    "charter_capital": _safe_float(charter_capital),
                    "issued_share": _safe_float(issued_share),
                    "source": _safe_text(source) or "vnstock",
                },
            )
        con.commit()


def get_company_news_cache(symbol: str, limit: int = 8) -> list[dict]:
    clean_symbol = _symbol(symbol)
    safe_limit = max(1, int(limit or 8))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    title,
                    summary,
                    published_at,
                    source,
                    url,
                    image_url,
                    subtitle
                FROM company_news_cache
                WHERE UPPER(symbol) = %(symbol)s
                ORDER BY published_at DESC NULLS LAST, fetched_at DESC
                LIMIT %(limit)s
                """,
                {"symbol": clean_symbol, "limit": safe_limit},
            )
            rows = cur.fetchall()

    return [
        {
            "title": row.get("title"),
            "summary": row.get("summary"),
            "published_at": _iso(row.get("published_at")),
            "source": row.get("source"),
            "url": row.get("url"),
            "image_url": row.get("image_url"),
            "subtitle": row.get("subtitle"),
        }
        for row in rows
    ]


def replace_company_news_cache(symbol: str, items: list[dict]) -> None:
    clean_symbol = _symbol(symbol)

    rows = []
    for item in items:
        url = _safe_text(item.get("url"))
        if not url:
            continue

        rows.append(
            {
                "symbol": clean_symbol,
                "title": _safe_text(item.get("title")),
                "summary": _safe_text(item.get("summary")),
                "published_at": _parse_dt(item.get("published_at")),
                "source": _safe_text(item.get("source")),
                "url": url,
                "image_url": _safe_text(item.get("image_url")),
                "subtitle": _safe_text(item.get("subtitle")),
            }
        )

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                "DELETE FROM company_news_cache WHERE UPPER(symbol) = %(symbol)s",
                {"symbol": clean_symbol},
            )

            for row in rows:
                cur.execute(
                    """
                    INSERT INTO company_news_cache (
                        symbol,
                        title,
                        summary,
                        published_at,
                        source,
                        url,
                        image_url,
                        subtitle,
                        fetched_at
                    )
                    VALUES (
                        %(symbol)s,
                        %(title)s,
                        %(summary)s,
                        %(published_at)s,
                        %(source)s,
                        %(url)s,
                        %(image_url)s,
                        %(subtitle)s,
                        now()
                    )
                    ON CONFLICT (symbol, url) DO UPDATE SET
                        title = EXCLUDED.title,
                        summary = EXCLUDED.summary,
                        published_at = EXCLUDED.published_at,
                        source = EXCLUDED.source,
                        image_url = EXCLUDED.image_url,
                        subtitle = EXCLUDED.subtitle,
                        fetched_at = now()
                    """,
                    row,
                )

        con.commit()


def get_company_events_cache(symbol: str, limit: int = 8) -> list[dict]:
    clean_symbol = _symbol(symbol)
    safe_limit = max(1, int(limit or 8))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    title,
                    summary,
                    published_at,
                    issue_date,
                    record_date,
                    exright_date,
                    source,
                    url,
                    event_code,
                    ratio,
                    value
                FROM company_events_cache
                WHERE UPPER(symbol) = %(symbol)s
                ORDER BY published_at DESC NULLS LAST, fetched_at DESC
                LIMIT %(limit)s
                """,
                {"symbol": clean_symbol, "limit": safe_limit},
            )
            rows = cur.fetchall()

    return [
        {
            "title": row.get("title"),
            "summary": row.get("summary"),
            "published_at": _iso(row.get("published_at")),
            "issue_date": _iso(row.get("issue_date")),
            "record_date": _iso(row.get("record_date")),
            "exright_date": _iso(row.get("exright_date")),
            "source": row.get("source"),
            "url": row.get("url"),
            "event_code": row.get("event_code"),
            "ratio": row.get("ratio"),
            "value": row.get("value"),
        }
        for row in rows
    ]


def replace_company_events_cache(symbol: str, items: list[dict]) -> None:
    clean_symbol = _symbol(symbol)

    rows = []
    for item in items:
        title = _safe_text(item.get("title"))
        if not title:
            continue

        rows.append(
            {
                "symbol": clean_symbol,
                "title": title,
                "summary": _safe_text(item.get("summary")),
                "published_at": _parse_dt(item.get("published_at")),
                "issue_date": _parse_dt(item.get("issue_date")),
                "record_date": _parse_dt(item.get("record_date")),
                "exright_date": _parse_dt(item.get("exright_date")),
                "source": _safe_text(item.get("source")),
                "url": _safe_text(item.get("url")),
                "event_code": _safe_text(item.get("event_code")),
                "ratio": _safe_text(item.get("ratio")),
                "value": _safe_text(item.get("value")),
            }
        )

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                "DELETE FROM company_events_cache WHERE UPPER(symbol) = %(symbol)s",
                {"symbol": clean_symbol},
            )

            for row in rows:
                cur.execute(
                    """
                    INSERT INTO company_events_cache (
                        symbol,
                        title,
                        summary,
                        published_at,
                        issue_date,
                        record_date,
                        exright_date,
                        source,
                        url,
                        event_code,
                        ratio,
                        value,
                        fetched_at
                    )
                    VALUES (
                        %(symbol)s,
                        %(title)s,
                        %(summary)s,
                        %(published_at)s,
                        %(issue_date)s,
                        %(record_date)s,
                        %(exright_date)s,
                        %(source)s,
                        %(url)s,
                        %(event_code)s,
                        %(ratio)s,
                        %(value)s,
                        now()
                    )
                    ON CONFLICT (symbol, title) DO UPDATE SET
                        summary = EXCLUDED.summary,
                        published_at = EXCLUDED.published_at,
                        issue_date = EXCLUDED.issue_date,
                        record_date = EXCLUDED.record_date,
                        exright_date = EXCLUDED.exright_date,
                        source = EXCLUDED.source,
                        url = EXCLUDED.url,
                        event_code = EXCLUDED.event_code,
                        ratio = EXCLUDED.ratio,
                        value = EXCLUDED.value,
                        fetched_at = now()
                    """,
                    row,
                )

        con.commit()