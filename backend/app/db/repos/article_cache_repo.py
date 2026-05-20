from __future__ import annotations

import hashlib
from datetime import datetime, timezone, timedelta
from typing import Any

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal

VN_TZ = timezone(timedelta(hours=7))
def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None

def _clean_article_summary(summary: Any, title: Any = None) -> str | None:
    import re

    text = _safe_text(summary)
    if not text:
        return None

    title_text = _safe_text(title)

    if title_text and text == title_text:
        return None

    # Chặn dữ liệu lỗi từ scraper thủ công cũ.
    if re.match(r"^20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}", text):
        return None

    if len(re.findall(r"20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}", text)) >= 1:
        return None

    if len(re.findall(r"\(\d{1,2}/\d{1,2}/20\d{2}\s+\d{1,2}:\d{2}\)", text)) >= 1:
        return None

    if "Đọc toàn bộ" in text:
        return None

    if len(text) > 500:
        return None

    if len(text) > 320:
        text = text[:317].rstrip() + "..."

    return text


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text_value = _safe_text(value)
    if not text_value:
        return None

    # Chuẩn hóa các format phổ biến:
    # 2026-04-21 13:13:00
    # 2026-04-21T13:13:00
    # 2026-04-21T13:13:00Z
    candidates = [
        text_value,
        text_value.replace("Z", "+00:00"),
        text_value.replace(" ", "T"),
        text_value.replace(" ", "T").replace("Z", "+00:00"),
    ]

    for candidate in candidates:
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            pass

    for fmt in [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
    ]:
        try:
            parsed = datetime.strptime(text_value, fmt)
            return parsed.replace(tzinfo=timezone.utc)
        except Exception:
            pass

    return None


def _article_id(row: dict[str, Any]) -> str:
    raw = (
        _safe_text(row.get("id"))
        or _safe_text(row.get("url"))
        or _safe_text(row.get("title"))
        or ""
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


async def upsert_article_rows(rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0

    imported = 0

    async with AsyncSessionLocal() as session:
        for row in rows:
            title = _safe_text(row.get("title"))
            if not title:
                continue

            article_id = _article_id(row)
            published_at = _parse_datetime(row.get("published_at"))

            await session.execute(
                text(
                    """
                    INSERT INTO article_cache (
                        id,
                        title,
                        summary,
                        source,
                        category,
                        url,
                        image_url,
                        published_at,
                        fetched_at,
                        updated_at
                    )
                    VALUES (
                        :id,
                        :title,
                        :summary,
                        :source,
                        :category,
                        :url,
                        :image_url,
                        :published_at,
                        now(),
                        now()
                    )
                    ON CONFLICT (id) DO UPDATE SET
                        title = EXCLUDED.title,
                        summary = EXCLUDED.summary,
                        source = EXCLUDED.source,
                        category = EXCLUDED.category,
                        url = EXCLUDED.url,
                        image_url = EXCLUDED.image_url,
                        published_at = COALESCE(EXCLUDED.published_at, article_cache.published_at),
                        updated_at = now()
                    """
                ),
                {
                    "id": article_id,
                    "title": title,
                    "summary": _safe_text(row.get("summary")),
                    "source": _safe_text(row.get("source")),
                    "category": _safe_text(row.get("category")),
                    "url": _safe_text(row.get("url")),
                    "image_url": _safe_text(row.get("image_url")),
                    "published_at": published_at,
                },
            )
            imported += 1

        await session.commit()

    return imported


async def get_recent_articles(limit: int = 6) -> dict:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text(
                """
                SELECT
                    id,
                    title,
                    summary,
                    source,
                    url,
                    category,
                    image_url,
                    published_at,
                    fetched_at,
                    updated_at
                FROM article_cache
                ORDER BY published_at DESC NULLS LAST, fetched_at DESC
                LIMIT :limit
                """
            ),
            {"limit": limit},
        )

        rows = result.mappings().all()

    articles = []

    for row in rows:
        articles.append(
            {
                "id": str(row["id"]),
                "title": row["title"],
                "summary": _clean_article_summary(row["summary"], row["title"]),
                "source": row["source"],
                "category": row["category"],
                "url": row["url"],
                "image_url": row["image_url"],
                "published_at": _iso_vietnam(row["published_at"]),
                "fetched_at": _iso_vietnam(row["fetched_at"]),
                "updated_at": _iso_vietnam(row["updated_at"]),
            }
        )

    return {
        "articles": articles,
    }

def _iso_vietnam(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, datetime):
        dt = value
    else:
        dt = _parse_datetime(value)
        if dt is None:
            return None

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    return dt.astimezone(VN_TZ).isoformat()