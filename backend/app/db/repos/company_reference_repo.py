from __future__ import annotations

from app.db.duckdb import get_duckdb_connection


def upsert_company_reference_rows(rows: list[tuple]) -> None:
    if not rows:
        return

    with get_duckdb_connection() as con:
        con.executemany(
            """
            INSERT OR REPLACE INTO company_reference_cache (
              symbol, company_name, exchange, industry, sector, updated_at
            )
            VALUES (?, ?, ?, ?, ?, current_timestamp)
            """,
            rows,
        )
        con.commit()