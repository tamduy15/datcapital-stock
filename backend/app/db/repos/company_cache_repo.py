from __future__ import annotations

from app.db.duckdb import get_duckdb_connection


def get_company_profile_cache(symbol: str) -> dict | None:
    with get_duckdb_connection() as con:
        row = con.execute(
            """
            SELECT
              symbol, company_name, industry, sector, exchange,
              description, history, charter_capital, issued_share,
              source, updated_at
            FROM company_profile_cache
            WHERE symbol = ?
            """,
            [symbol.upper()],
        ).fetchone()

    if not row:
        return None

    return {
        "symbol": row[0],
        "company_name": row[1],
        "industry": row[2],
        "sector": row[3],
        "exchange": row[4],
        "description": row[5],
        "history": row[6],
        "charter_capital": row[7],
        "issued_share": row[8],
        "source": row[9],
        "updated_at": row[10],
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
    with get_duckdb_connection() as con:
        con.execute(
            """
            INSERT OR REPLACE INTO company_profile_cache (
              symbol, company_name, industry, sector, exchange,
              description, history, charter_capital, issued_share,
              source, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, current_timestamp)
            """,
            [
                symbol.upper(),
                company_name,
                industry,
                sector,
                exchange,
                description,
                history,
                charter_capital,
                issued_share,
                source,
            ],
        )
        con.commit()


def get_company_news_cache(symbol: str, limit: int = 8) -> list[dict]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT
              title, summary, published_at, source, url, image_url, subtitle
            FROM company_news_cache
            WHERE symbol = ?
            ORDER BY published_at DESC NULLS LAST, fetched_at DESC
            LIMIT ?
            """,
            [symbol.upper(), limit],
        ).fetchall()

    return [
        {
            "title": row[0],
            "summary": row[1],
            "published_at": row[2].isoformat() if row[2] else None,
            "source": row[3],
            "url": row[4],
            "image_url": row[5],
            "subtitle": row[6],
        }
        for row in rows
    ]


def replace_company_news_cache(symbol: str, items: list[dict]) -> None:
    symbol = symbol.upper()

    rows = []
    for item in items:
        url = item.get("url")

        if url is not None:
            url = str(url).strip()

        # company_news_cache has PRIMARY KEY(symbol, url), so url must not be NULL.
        # Some Vnstock news rows may not include a source URL. We skip those rows
        # for cache storage instead of crashing the whole stock detail API.
        if not url:
            continue

        rows.append(
            [
                symbol,
                item.get("title"),
                item.get("summary"),
                item.get("published_at"),
                item.get("source"),
                url,
                item.get("image_url"),
                item.get("subtitle"),
            ]
        )

    with get_duckdb_connection() as con:
        con.execute("DELETE FROM company_news_cache WHERE symbol = ?", [symbol])

        if rows:
            con.executemany(
                """
                INSERT OR REPLACE INTO company_news_cache (
                  symbol, title, summary, published_at, source, url,
                  image_url, subtitle, fetched_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, current_timestamp)
                """,
                rows,
            )

        con.commit()


def get_company_events_cache(symbol: str, limit: int = 8) -> list[dict]:
    with get_duckdb_connection() as con:
        rows = con.execute(
            """
            SELECT
              title, summary, published_at, issue_date, record_date,
              exright_date, source, url, event_code, ratio, value
            FROM company_events_cache
            WHERE symbol = ?
            ORDER BY published_at DESC NULLS LAST, fetched_at DESC
            LIMIT ?
            """,
            [symbol.upper(), limit],
        ).fetchall()

    def _iso(v):
        return v.isoformat() if v else None

    return [
        {
            "title": row[0],
            "summary": row[1],
            "published_at": _iso(row[2]),
            "issue_date": _iso(row[3]),
            "record_date": _iso(row[4]),
            "exright_date": _iso(row[5]),
            "source": row[6],
            "url": row[7],
            "event_code": row[8],
            "ratio": row[9],
            "value": row[10],
        }
        for row in rows
    ]


def replace_company_events_cache(symbol: str, items: list[dict]) -> None:
    symbol = symbol.upper()

    rows = []
    for item in items:
        title = item.get("title")

        if title is not None:
            title = str(title).strip()

        # company_events_cache has title as a required field.
        # Some Vnstock corporate event rows may be incomplete.
        # Skip invalid rows instead of crashing the whole stock detail API.
        if not title:
            continue

        rows.append(
            [
                symbol,
                title,
                item.get("summary"),
                item.get("published_at"),
                item.get("issue_date"),
                item.get("record_date"),
                item.get("exright_date"),
                item.get("source"),
                item.get("url"),
                item.get("event_code"),
                item.get("ratio"),
                item.get("value"),
            ]
        )

    with get_duckdb_connection() as con:
        con.execute("DELETE FROM company_events_cache WHERE symbol = ?", [symbol])

        if rows:
            con.executemany(
                """
                INSERT OR REPLACE INTO company_events_cache (
                  symbol, title, summary, published_at, issue_date, record_date,
                  exright_date, source, url, event_code, ratio, value, fetched_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, current_timestamp)
                """,
                rows,
            )

        con.commit()