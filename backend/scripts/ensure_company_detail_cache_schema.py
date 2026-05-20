from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def table_exists(cur, table: str) -> bool:
    cur.execute(
        """
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema='public'
          AND table_name=%s
        """,
        (table,),
    )
    return cur.fetchone() is not None


def column_exists(cur, table: str, column: str) -> bool:
    cur.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema='public'
          AND table_name=%s
          AND column_name=%s
        """,
        (table, column),
    )
    return cur.fetchone() is not None


def add_column_if_missing(cur, table: str, column: str, ddl_type: str) -> None:
    if column_exists(cur, table, column):
        print({"stage": "column_exists", "table": table, "column": column})
        return

    cur.execute(f"ALTER TABLE public.{table} ADD COLUMN {column} {ddl_type}")
    print({"stage": "column_added", "table": table, "column": column, "type": ddl_type})


def ensure_profile_table(cur) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS public.company_profile_cache (
            symbol text PRIMARY KEY,
            name text,
            sector text,
            profile text,
            listing_date timestamptz NULL,
            issued_share numeric NULL,
            raw jsonb,
            source text,
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    add_column_if_missing(cur, "company_profile_cache", "name", "text")
    add_column_if_missing(cur, "company_profile_cache", "sector", "text")
    add_column_if_missing(cur, "company_profile_cache", "profile", "text")
    add_column_if_missing(cur, "company_profile_cache", "listing_date", "timestamptz NULL")
    add_column_if_missing(cur, "company_profile_cache", "issued_share", "numeric NULL")
    add_column_if_missing(cur, "company_profile_cache", "raw", "jsonb")
    add_column_if_missing(cur, "company_profile_cache", "source", "text")
    add_column_if_missing(cur, "company_profile_cache", "updated_at", "timestamptz NOT NULL DEFAULT now()")


def ensure_json_cache_table(cur, table: str, payload_column: str) -> None:
    cur.execute(
        f"""
        CREATE TABLE IF NOT EXISTS public.{table} (
            symbol text PRIMARY KEY,
            {payload_column} jsonb NOT NULL DEFAULT '[]'::jsonb,
            source text,
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    add_column_if_missing(cur, table, payload_column, "jsonb NOT NULL DEFAULT '[]'::jsonb")
    add_column_if_missing(cur, table, "source", "text")
    add_column_if_missing(cur, table, "updated_at", "timestamptz NOT NULL DEFAULT now()")


def audit_table(cur, table: str) -> None:
    cur.execute(
        """
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema='public'
          AND table_name=%s
        ORDER BY ordinal_position
        """,
        (table,),
    )

    print(f"\n=== {table} columns ===")
    for row in cur.fetchall():
        print(dict(row))


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            ensure_profile_table(cur)
            ensure_json_cache_table(cur, "company_events_cache", "events")
            ensure_json_cache_table(cur, "company_news_cache", "news")
            ensure_json_cache_table(cur, "company_shareholders_cache", "shareholders")
            ensure_json_cache_table(cur, "company_officers_cache", "officers")
            ensure_json_cache_table(cur, "company_subsidiaries_cache", "subsidiaries")

            for table in [
                "company_profile_cache",
                "company_events_cache",
                "company_news_cache",
                "company_shareholders_cache",
                "company_officers_cache",
                "company_subsidiaries_cache",
            ]:
                audit_table(cur, table)

        con.commit()

    print({"ok": True, "stage": "company_detail_cache_schema_ready"})


if __name__ == "__main__":
    main()
