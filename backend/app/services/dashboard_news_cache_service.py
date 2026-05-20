from __future__ import annotations

import asyncio
import math
from typing import Any

from app.db.repos.article_cache_repo import get_recent_articles


def _is_nullish(value: Any) -> bool:
    if value is None:
        return True

    try:
        return bool(math.isnan(value))
    except Exception:
        return False


def _safe_text(value: Any) -> str | None:
    if _is_nullish(value):
        return None

    text = str(value).strip()
    return text or None


def _normalize_article(row: dict) -> dict:
    return {
        "title": _safe_text(row.get("title")),
        "summary": _safe_text(row.get("summary")),
        "source": _safe_text(row.get("source")),
        "published_at": _safe_text(row.get("published_at")),
        "url": _safe_text(row.get("url")),
        "category": _safe_text(row.get("category")),
        "image_url": _safe_text(
            row.get("image_url")
            or row.get("image_url_final")
            or row.get("image_url_raw")
        ),
    }


def get_recent_articles_from_cache(limit: int = 6) -> dict:
    safe_limit = max(1, min(int(limit or 6), 100))

    try:
        payload = asyncio.run(get_recent_articles(limit=safe_limit))
    except RuntimeError:
        # Fallback cho trường hợp function bị gọi trong event loop đang chạy.
        loop = asyncio.new_event_loop()
        try:
            payload = loop.run_until_complete(get_recent_articles(limit=safe_limit))
        finally:
            loop.close()

    articles = payload.get("articles") if isinstance(payload, dict) else []

    return {
        "articles": [
            _normalize_article(row)
            for row in articles or []
            if isinstance(row, dict)
        ]
    }