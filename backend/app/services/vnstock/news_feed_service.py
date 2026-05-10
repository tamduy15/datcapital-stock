from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

import pandas as pd
from vnstock_news import Crawler


CANDIDATE_NEWS_SITES = [
    "vietstock",
    "nguoiquansat",
]


def _safe_str(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return str(value).strip()
    except Exception:
        return None


def _parse_published_at(value: str | None):
    if not value:
        return None
    try:
        return parsedate_to_datetime(value)
    except Exception:
        return None


def _build_summary(article: dict) -> str | None:
    short_description = _safe_str(article.get("short_description"))
    if short_description:
        return short_description

    description = _safe_str(article.get("description"))
    if description:
        return description

    content = _safe_str(article.get("content"))
    if content:
        compact = " ".join(content.split())
        return compact[:280] + "..." if len(compact) > 280 else compact

    return None


def _normalize_articles(articles: list[dict], source_name: str) -> list[dict]:
    results: list[dict] = []

    for article in articles:
        published_at = _safe_str(article.get("publish_time"))
        published_at_ts = _parse_published_at(published_at)

        results.append(
            {
                "title": _safe_str(article.get("title")),
                "summary": _build_summary(article),
                "source": _safe_str(article.get("source")) or source_name,
                "published_at": published_at,
                "published_at_ts": published_at_ts,
                "url": _safe_str(article.get("url")),
                "category": _safe_str(article.get("category")),
                "image_url": _safe_str(article.get("image_url")),
            }
        )

    return results


def _fetch_from_site(site_name: str, per_site: int) -> list[dict]:
    try:
        crawler = Crawler(site_name=site_name)
        rss_urls = getattr(crawler, "rss_urls", None)

        if not rss_urls:
            print(f"[news_feed_service] site={site_name} has no rss_urls")
            return []

        articles = crawler.get_articles_from_feed(limit_per_feed=per_site)
        if not articles:
            print(f"[news_feed_service] site={site_name} returned 0 articles")
            return []

        normalized = _normalize_articles(articles, source_name=site_name)
        print(f"[news_feed_service] site={site_name} ok articles={len(normalized)}")
        return normalized
    except Exception as exc:
        print(f"[news_feed_service] site={site_name} failed: {exc}")
        return []


def get_recent_articles(limit: int = 6) -> dict:
    per_site = max(3, limit)
    merged: list[dict] = []

    for site_name in CANDIDATE_NEWS_SITES:
        merged.extend(_fetch_from_site(site_name, per_site))

    merged = [
        item for item in merged
        if item.get("title") and item.get("url")
    ]

    seen = set()
    deduped = []
    for item in merged:
        url = item["url"]
        if url in seen:
            continue
        seen.add(url)
        deduped.append(item)

    deduped.sort(
        key=lambda x: x.get("published_at_ts") or datetime.min,
        reverse=True,
    )

    for item in deduped:
        item.pop("published_at_ts", None)

    return {
        "articles": deduped[:limit]
    }