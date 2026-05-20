from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def add_column_if_missing(cur, table: str, column: str, ddl_type: str) -> None:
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

    if cur.fetchone():
        print({"stage": "column_exists", "table": table, "column": column})
        return

    cur.execute(f"ALTER TABLE public.{table} ADD COLUMN {column} {ddl_type}")
    print({"stage": "column_added", "table": table, "column": column, "type": ddl_type})


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            # company_master hiện đã có symbol/company_name/industry/sector/exchange/source/updated_at.
            # Bổ sung các cột metadata từ Reference.equity.list_by_exchange().
            add_column_if_missing(cur, "company_master", "company_short_name", "text")
            add_column_if_missing(cur, "company_master", "security_type", "text")
            add_column_if_missing(cur, "company_master", "sid", "numeric")
            add_column_if_missing(cur, "company_master", "product_grp_id", "text")
            add_column_if_missing(cur, "company_master", "icb_code2", "text")
            add_column_if_missing(cur, "company_master", "icb_code", "text")
            add_column_if_missing(cur, "company_master", "listing_status", "text")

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

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.company_events_cache (
                    symbol text PRIMARY KEY,
                    events jsonb NOT NULL DEFAULT '[]'::jsonb,
                    source text,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.company_news_cache (
                    symbol text PRIMARY KEY,
                    news jsonb NOT NULL DEFAULT '[]'::jsonb,
                    source text,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.company_shareholders_cache (
                    symbol text PRIMARY KEY,
                    shareholders jsonb NOT NULL DEFAULT '[]'::jsonb,
                    source text,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.company_officers_cache (
                    symbol text PRIMARY KEY,
                    officers jsonb NOT NULL DEFAULT '[]'::jsonb,
                    source text,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS public.company_subsidiaries_cache (
                    symbol text PRIMARY KEY,
                    subsidiaries jsonb NOT NULL DEFAULT '[]'::jsonb,
                    source text,
                    updated_at timestamptz NOT NULL DEFAULT now()
                )
                """
            )

            cur.execute("CREATE INDEX IF NOT EXISTS idx_company_master_exchange ON public.company_master(exchange)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_company_master_industry ON public.company_master(industry)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_company_master_sector ON public.company_master(sector)")

        con.commit()

    print({"ok": True, "stage": "static_company_schema_ready"})


if __name__ == "__main__":
    main()
