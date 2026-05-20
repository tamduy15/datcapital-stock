from __future__ import annotations

import asyncio
import re

from sqlalchemy import text

from app.db.postgres import AsyncSessionLocal


def is_bad_summary(summary: str | None, title: str | None = None) -> bool:
    if not summary:
        return False

    value = re.sub(r"\s+", " ", str(summary)).strip()
    title_value = re.sub(r"\s+", " ", str(title or "")).strip()

    if not value:
        return False

    if title_value and value == title_value:
        return True

    if len(value) > 500:
        return True

    if re.match(r"^20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}", value):
        return True

    if len(re.findall(r"20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}", value)) >= 1:
        return True

    if len(re.findall(r"\(\d{1,2}/\d{1,2}/20\d{2}\s+\d{1,2}:\d{2}\)", value)) >= 1:
        return True

    if "Đọc toàn bộ" in value:
        return True

    return False


async def main() -> None:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("""
                SELECT id, title, summary
                FROM article_cache
                WHERE summary IS NOT NULL
            """)
        )

        rows = result.mappings().all()
        updated = 0

        for row in rows:
            if not is_bad_summary(row["summary"], row["title"]):
                continue

            await session.execute(
                text("""
                    UPDATE article_cache
                    SET summary = NULL,
                        updated_at = now()
                    WHERE id = :id
                """),
                {"id": row["id"]},
            )
            updated += 1

        await session.commit()

    print({"updated": updated})


if __name__ == "__main__":
    asyncio.run(main())
