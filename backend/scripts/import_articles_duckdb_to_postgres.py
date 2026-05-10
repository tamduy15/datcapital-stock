from __future__ import annotations

import asyncio
from typing import Any

from app.db.duckdb import get_duckdb_connection
from app.db.repos.article_cache_repo import upsert_article_rows


CANDIDATE_TABLES = [
    "article_cache",
    "news_article_cache",
    "company_news_cache",
    "dashboard_news_cache",
    "articles",
]


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _table_exists(con, table_name: str) -> bool:
    row = con.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.tables
        WHERE table_name = ?
        """,
        [table_name],
    ).fetchone()

    return bool(row and row[0])


def _get_columns(con, table_name: str) -> list[str]:
    rows = con.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = ?
        ORDER BY ordinal_position
        """,
        [table_name],
    ).fetchall()

    return [str(row[0]) for row in rows]


def _pick(row: dict[str, Any], names: list[str]) -> Any:
    for name in names:
        if name in row and row.get(name) is not None:
            return row.get(name)
    return None


def load_articles_from_duckdb(limit: int = 500) -> tuple[str | None, list[dict]]:
    with get_duckdb_connection() as con:
        for table_name in CANDIDATE_TABLES:
            if not _table_exists(con, table_name):
                continue

            columns = _get_columns(con, table_name)
            if not columns:
                continue

            print(f"Found table: {table_name}")
            print(f"Columns: {columns}")

            order_col = None
            for candidate in ["published_at", "published_time", "published_date", "created_at", "fetched_at", "updated_at"]:
                if candidate in columns:
                    order_col = candidate
                    break

            sql = f"SELECT * FROM {table_name}"
            if order_col:
                sql += f" ORDER BY {order_col} DESC NULLS LAST"
            sql += f" LIMIT {int(limit)}"

            result = con.execute(sql)
            result_columns = [desc[0] for desc in result.description]
            raw_rows = [dict(zip(result_columns, row)) for row in result.fetchall()]

            articles: list[dict] = []

            for raw in raw_rows:
                title = _safe_text(_pick(raw, ["title", "headline", "name"]))
                if not title:
                    continue

                articles.append(
                    {
                        "id": _safe_text(_pick(raw, ["id", "article_id", "uuid"])),
                        "title": title,
                        "summary": _safe_text(_pick(raw, ["summary", "description", "snippet", "sapo"])),
                        "source": _safe_text(_pick(raw, ["source", "publisher", "site"])),
                        "url": _safe_text(_pick(raw, ["url", "link", "href"])),
                        "image_url": _safe_text(_pick(raw, ["image_url", "thumbnail", "thumbnail_url", "cover_url"])),
                        "published_at": _safe_text(_pick(raw, ["published_at", "published_time", "published_date", "date", "created_at"])),
                    }
                )

            return table_name, articles

    return None, []


async def main() -> None:
    table_name, rows = load_articles_from_duckdb()

    if not table_name:
        print("No candidate article table found")
        return

    imported = await upsert_article_rows(rows)

    print(f"Source table: {table_name}")
    print(f"Rows built: {len(rows)}")
    print(f"Rows imported: {imported}")


if __name__ == "__main__":
    asyncio.run(main())
