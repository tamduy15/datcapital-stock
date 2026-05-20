from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


CACHE_TABLES = [
    ("company_profile_cache", None),
    ("company_events_cache", "events"),
    ("company_news_cache", "news"),
    ("company_shareholders_cache", "shareholders"),
    ("company_officers_cache", "officers"),
    ("company_subsidiaries_cache", "subsidiaries"),
]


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


def ensure_tables_and_columns(cur) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS public.company_profile_cache (
            symbol text,
            company_name text,
            industry text,
            sector text,
            exchange text,
            description text,
            history text,
            charter_capital double precision,
            issued_share double precision,
            source text,
            updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )

    profile_columns = [
        ("symbol", "text"),
        ("company_name", "text"),
        ("industry", "text"),
        ("sector", "text"),
        ("exchange", "text"),
        ("description", "text"),
        ("history", "text"),
        ("charter_capital", "double precision"),
        ("issued_share", "double precision"),
        ("name", "text"),
        ("profile", "text"),
        ("listing_date", "timestamptz"),
        ("raw", "jsonb"),
        ("source", "text"),
        ("updated_at", "timestamptz NOT NULL DEFAULT now()"),
    ]

    for column, ddl_type in profile_columns:
        add_column_if_missing(cur, "company_profile_cache", column, ddl_type)

    json_tables = [
        ("company_events_cache", "events"),
        ("company_news_cache", "news"),
        ("company_shareholders_cache", "shareholders"),
        ("company_officers_cache", "officers"),
        ("company_subsidiaries_cache", "subsidiaries"),
    ]

    for table, payload_col in json_tables:
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS public.{table} (
                symbol text,
                {payload_col} jsonb NOT NULL DEFAULT '[]'::jsonb,
                source text,
                updated_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )

        add_column_if_missing(cur, table, "symbol", "text")
        add_column_if_missing(cur, table, payload_col, "jsonb NOT NULL DEFAULT '[]'::jsonb")
        add_column_if_missing(cur, table, "source", "text")
        add_column_if_missing(cur, table, "updated_at", "timestamptz NOT NULL DEFAULT now()")

        cur.execute(f"UPDATE public.{table} SET {payload_col}='[]'::jsonb WHERE {payload_col} IS NULL")


def cleanup_bad_symbols(cur, table: str) -> None:
    cur.execute(
        f"""
        DELETE FROM public.{table}
        WHERE symbol IS NULL
           OR TRIM(symbol) = ''
           OR UPPER(TRIM(symbol)) IN ('NAN', 'NONE', 'NULL', 'SYMBOL')
        """
    )
    print({"stage": "bad_symbol_deleted", "table": table, "rows": cur.rowcount})


def deduplicate_symbol(cur, table: str) -> None:
    """
    Giữ lại dòng mới nhất theo updated_at/ctid cho mỗi symbol.
    """
    cur.execute(
        f"""
        DELETE FROM public.{table} a
        USING public.{table} b
        WHERE UPPER(TRIM(a.symbol)) = UPPER(TRIM(b.symbol))
          AND a.ctid < b.ctid
        """
    )
    print({"stage": "duplicates_deleted", "table": table, "rows": cur.rowcount})


def normalize_symbol_values(cur, table: str) -> None:
    cur.execute(
        f"""
        UPDATE public.{table}
        SET symbol = UPPER(TRIM(symbol))
        WHERE symbol IS NOT NULL
          AND symbol <> UPPER(TRIM(symbol))
        """
    )
    print({"stage": "symbols_normalized", "table": table, "rows": cur.rowcount})


def ensure_unique_symbol(cur, table: str) -> None:
    index_name = f"ux_{table}_symbol"

    cur.execute(
        f"""
        CREATE UNIQUE INDEX IF NOT EXISTS {index_name}
        ON public.{table} (UPPER(TRIM(symbol)))
        """
    )
    print({"stage": "unique_index_ready", "table": table, "index": index_name})


def audit(cur, table: str) -> None:
    cur.execute(f"SELECT COUNT(*) AS rows, COUNT(symbol) AS symbol_rows FROM public.{table}")
    row = dict(cur.fetchone())

    cur.execute(
        f"""
        SELECT UPPER(TRIM(symbol)) AS symbol, COUNT(*) AS count
        FROM public.{table}
        WHERE symbol IS NOT NULL
        GROUP BY UPPER(TRIM(symbol))
        HAVING COUNT(*) > 1
        ORDER BY count DESC
        LIMIT 10
        """
    )
    duplicates = [dict(x) for x in cur.fetchall()]

    print({"stage": "audit", "table": table, **row, "duplicate_sample": duplicates})


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            ensure_tables_and_columns(cur)

            for table, _payload_col in CACHE_TABLES:
                cleanup_bad_symbols(cur, table)
                normalize_symbol_values(cur, table)
                deduplicate_symbol(cur, table)
                ensure_unique_symbol(cur, table)
                audit(cur, table)

        con.commit()

    print({"ok": True, "stage": "company_detail_cache_constraints_ready"})


if __name__ == "__main__":
    main()
