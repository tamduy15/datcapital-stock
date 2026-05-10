from __future__ import annotations

from email.utils import parsedate_to_datetime

from app.db.repos.news_article_repo import upsert_news_articles
from app.services.vnstock.news_feed_service import get_recent_articles


def _parse_published_at(value: str | None):
    if not value:
        return None

    try:
        return parsedate_to_datetime(value)
    except Exception:
        return None


def main():
    payload = get_recent_articles(limit=100)
    articles = payload.get("articles", [])

    rows: list[tuple] = []
    for item in articles:
        url = item.get("url")
        title = item.get("title")
        if not url or not title:
            continue

        published_at = item.get("published_at")
        published_at_ts = _parse_published_at(published_at)
        image_url = item.get("image_url")

        rows.append(
            (
                url,
                title,
                item.get("summary"),
                item.get("source"),
                published_at,
                published_at_ts,
                item.get("category"),
                image_url,   # image_url
                image_url,   # image_url_raw
                image_url,   # image_url_final, ban đầu giống raw
            )
        )

    upsert_news_articles(rows)
    print(f"Done. cached_articles={len(rows)}")


if __name__ == "__main__":
    main()