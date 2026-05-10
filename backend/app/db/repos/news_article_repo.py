from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.db.postgres_sync import get_postgres_connection


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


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


def upsert_news_articles(rows: list[tuple]) -> None:
    if not rows:
        return

    payload = []

    for row in rows:
        if len(row) != 10:
            raise ValueError(f"news article row length mismatch: expected 10, got {len(row)}")

        url = _safe_text(row[0])
        if not url:
            continue

        payload.append(
            {
                "url": url,
                "title": _safe_text(row[1]),
                "summary": _safe_text(row[2]),
                "source": _safe_text(row[3]),
                "published_at": _safe_text(row[4]),
                "published_at_ts": _parse_dt(row[5]),
                "category": _safe_text(row[6]),
                "image_url": _safe_text(row[7]),
                "image_url_raw": _safe_text(row[8]),
                "image_url_final": _safe_text(row[9]),
            }
        )

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for item in payload:
                cur.execute(
                    """
                    INSERT INTO news_article_cache (
                        url,
                        title,
                        summary,
                        source,
                        published_at,
                        published_at_ts,
                        category,
                        image_url,
                        image_url_raw,
                        image_url_final,
                        fetched_at
                    )
                    VALUES (
                        %(url)s,
                        %(title)s,
                        %(summary)s,
                        %(source)s,
                        %(published_at)s,
                        %(published_at_ts)s,
                        %(category)s,
                        %(image_url)s,
                        %(image_url_raw)s,
                        %(image_url_final)s,
                        now()
                    )
                    ON CONFLICT (url) DO UPDATE SET
                        title = EXCLUDED.title,
                        summary = EXCLUDED.summary,
                        source = EXCLUDED.source,
                        published_at = EXCLUDED.published_at,
                        published_at_ts = EXCLUDED.published_at_ts,
                        category = EXCLUDED.category,
                        image_url = EXCLUDED.image_url,
                        image_url_raw = EXCLUDED.image_url_raw,
                        image_url_final = EXCLUDED.image_url_final,
                        fetched_at = now()
                    """
                    ,
                    item,
                )

        con.commit()


def update_news_article_image(url: str, image_url_final: str | None) -> None:
    clean_url = _safe_text(url)

    if not clean_url:
        return

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                UPDATE news_article_cache
                SET image_url_final = %(image_url_final)s
                WHERE url = %(url)s
                """,
                {
                    "url": clean_url,
                    "image_url_final": _safe_text(image_url_final),
                },
            )

        con.commit()