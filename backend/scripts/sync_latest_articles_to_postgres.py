from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Any

import pandas as pd
from vnstock_news import BatchCrawler

from app.db.repos.article_cache_repo import upsert_article_rows


SITES = [
    {
        "site_name": "cafef",
        "source": "cafef",
    },
    {
        "site_name": "vietstock",
        "source": "vietstock",
    },
]
VN_TZ = timezone(timedelta(hours=7))
# Chỉ giữ nhóm tin phù hợp Datcap: thị trường, tài chính, doanh nghiệp, vĩ mô.
ALLOWED_CATEGORY_KEYWORDS = [
    "chứng khoán",
    "tài chính",
    "ngân hàng",
    "bất động sản",
    "doanh nghiệp",
    "kinh tế",
    "đầu tư",
    "thị trường",
]

BLOCKED_CATEGORY_KEYWORDS = [
    "đời sống",
    "xã hội",
    "giải trí",
    "pháp luật",
    "thể thao",
    "công nghệ",
    "kinh tế số",
]


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    text = " ".join(str(value).split()).strip()
    return text or None


def _parse_datetime(value: Any) -> datetime | None:
    if value is None:
        return None

    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()

    if isinstance(value, datetime):
        # vnstock_news trả publish_time naive theo giờ Việt Nam.
        if value.tzinfo is None:
            value = value.replace(tzinfo=VN_TZ)
        return value.astimezone(timezone.utc)

    text = _safe_text(value)
    if not text:
        return None

    try:
        parsed = pd.to_datetime(text, errors="coerce")
        if pd.isna(parsed):
            return None

        if hasattr(parsed, "to_pydatetime"):
            parsed = parsed.to_pydatetime()

        # Chuẩn: string naive từ vnstock_news là giờ Việt Nam.
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=VN_TZ)

        return parsed.astimezone(timezone.utc)
    except Exception:
        return None

def _category_allowed(category: str | None) -> bool:
    text = (_safe_text(category) or "").lower()

    if not text:
        # Cho phép None vì có nguồn không phân loại rõ.
        return True

    if any(keyword in text for keyword in BLOCKED_CATEGORY_KEYWORDS):
        return False

    return any(keyword in text for keyword in ALLOWED_CATEGORY_KEYWORDS)


def _normalize_article(row: dict[str, Any], source: str) -> dict | None:
    url = _safe_text(row.get("url"))
    title = _safe_text(row.get("title"))

    if not url or not title:
        return None

    category = _safe_text(row.get("category"))

    if not _category_allowed(category):
        return None

    summary = _safe_text(row.get("short_description"))

    # Không lấy content làm summary vì content rất dài.
    if summary and len(summary) > 420:
        summary = summary[:417].rstrip() + "..."

    published_at = _parse_datetime(row.get("publish_time"))

    return {
        "id": url,
        "title": title,
        "summary": summary,
        "source": source,
        "category": category,
        "url": url,
        "image_url": _safe_text(row.get("image_url")),
        "published_at": published_at,
    }


def fetch_site(site_name: str, source: str, limit: int) -> list[dict]:
    try:
        crawler = BatchCrawler(site_name=site_name, request_delay=1.0)
    except TypeError:
        crawler = BatchCrawler(site_name=site_name)

    df = crawler.fetch_articles(limit=limit)

    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []

    rows = df.to_dict("records")

    articles: list[dict] = []
    seen_urls: set[str] = set()

    for row in rows:
        item = _normalize_article(row, source=source)
        if not item:
            continue

        url = item["url"]
        if url in seen_urls:
            continue

        seen_urls.add(url)
        articles.append(item)

    return articles


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--per-source", type=int, default=30)
    args = parser.parse_args()

    all_rows: list[dict] = []

    for site in SITES:
        site_name = site["site_name"]
        source = site["source"]

        try:
            rows = fetch_site(site_name=site_name, source=source, limit=args.per_source)
            all_rows.extend(rows)
            print(f"[news sync] {site_name}: {len(rows)} rows")
        except Exception as exc:
            print(f"[news sync] failed {site_name}: {exc}")

    imported = await upsert_article_rows(all_rows)

    print(f"Built rows: {len(all_rows)}")
    print(f"Imported rows: {imported}")


if __name__ == "__main__":
    asyncio.run(main())