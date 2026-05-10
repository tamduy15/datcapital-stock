from __future__ import annotations

import asyncio
from typing import Any

from app.db.repos.article_cache_repo import upsert_article_rows
from app.services.dashboard_news_cache_service import get_recent_articles_from_cache


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


async def main() -> None:
    payload = get_recent_articles_from_cache(limit=100)

    articles = payload.get("articles") if isinstance(payload, dict) else payload

    if not isinstance(articles, list):
        print("Invalid articles payload:", payload)
        return

    rows = []

    for item in articles:
        if not isinstance(item, dict):
            continue

        title = _safe_text(item.get("title"))
        if not title:
            continue

        rows.append(
            {
                "id": _safe_text(item.get("id")),
                "title": title,
                "summary": _safe_text(item.get("summary")),
                "source": _safe_text(item.get("source")),
                "url": _safe_text(item.get("url")),
                "image_url": _safe_text(item.get("image_url")),
                "published_at": _safe_text(item.get("published_at")),
            }
        )

    imported = await upsert_article_rows(rows)

    print(f"Rows from old cache service: {len(rows)}")
    print(f"Rows imported to PostgreSQL: {imported}")


if __name__ == "__main__":
    asyncio.run(main())
