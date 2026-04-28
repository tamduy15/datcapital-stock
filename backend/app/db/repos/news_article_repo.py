from __future__ import annotations

from app.db.duckdb import get_duckdb_connection


def upsert_news_articles(rows: list[tuple]) -> None:
    with get_duckdb_connection() as con:
        if rows:
            con.executemany(
                """
                INSERT OR REPLACE INTO news_article_cache (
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
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, current_timestamp)
                """,
                rows,
            )

        con.commit()


def update_news_article_image(url: str, image_url_final: str | None) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            """
            UPDATE news_article_cache
            SET image_url_final = ?
            WHERE url = ?
            """,
            [image_url_final, url],
        )
        con.commit()