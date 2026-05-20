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


def get_recent_articles_from_cache(limit: int = 6) -> dict:
    with get_duckdb_connection() as con:
        df = con.execute(
            """
            SELECT
              title,
              summary,
              source,
              published_at,
              url,
              category,
              COALESCE(image_url_final, image_url_raw, image_url) AS image_url
            FROM news_article_cache
            ORDER BY published_at_ts DESC NULLS LAST, fetched_at DESC
            LIMIT ?
            """,
            [limit],
        ).df()

    if df.empty:
        return {"articles": []}

    articles = []
    for _, row in df.iterrows():
        articles.append(
            {
                "title": _safe_text(row.get("title")),
                "summary": _safe_text(row.get("summary")),
                "source": _safe_text(row.get("source")),
                "published_at": _safe_text(row.get("published_at")),
                "url": _safe_text(row.get("url")),
                "category": _safe_text(row.get("category")),
                "image_url": _safe_text(row.get("image_url")),
            }
        )

    return {"articles": articles}