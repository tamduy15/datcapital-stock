from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


TABLES = ["company_master", "screener_snapshot_latest"]


def has_table(cur, table: str) -> bool:
    cur.execute(
        """
        SELECT EXISTS (
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema='public'
              AND table_name=%s
        ) AS exists
        """,
        (table,),
    )
    row = cur.fetchone()
    return bool(row and row["exists"])


def get_columns(cur, table: str) -> list[str]:
    cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema='public'
          AND table_name=%s
        ORDER BY ordinal_position
        """,
        (table,),
    )
    return [row["column_name"] for row in cur.fetchall()]


def audit_table(cur, table: str, columns: list[str]) -> None:
    print("\n" + "=" * 90)
    print(f"TABLE: {table}")
    print("=" * 90)

    if not has_table(cur, table):
        print({"exists": False})
        return

    existing_cols = get_columns(cur, table)
    print({"exists": True, "columns": existing_cols})

    select_parts = ["COUNT(*) AS rows"]

    for col in columns:
        if col in existing_cols:
            select_parts.append(f"COUNT({col}) AS {col}_non_null")
            select_parts.append(
                f"SUM(CASE WHEN {col} IS NULL OR TRIM(CAST({col} AS TEXT))='' THEN 1 ELSE 0 END) AS {col}_missing"
            )

    cur.execute(f"SELECT {', '.join(select_parts)} FROM public.{table}")
    print(dict(cur.fetchone()))

    if "exchange" in existing_cols:
        print("\n-- exchange distribution")
        cur.execute(
            f"""
            SELECT exchange, COUNT(*) AS count
            FROM public.{table}
            GROUP BY exchange
            ORDER BY count DESC
            LIMIT 30
            """
        )
        for row in cur.fetchall():
            print(dict(row))

    if "industry" in existing_cols:
        print("\n-- top industries")
        cur.execute(
            f"""
            SELECT industry, COUNT(*) AS count
            FROM public.{table}
            WHERE industry IS NOT NULL AND TRIM(industry) <> ''
            GROUP BY industry
            ORDER BY count DESC
            LIMIT 30
            """
        )
        for row in cur.fetchall():
            print(dict(row))

    if "symbol" in existing_cols:
        print("\n-- sample rows")
        sample_cols = [c for c in ["symbol", "company_name", "exchange", "industry", "icb_name", "sector", "updated_at"] if c in existing_cols]
        cur.execute(
            f"""
            SELECT {', '.join(sample_cols)}
            FROM public.{table}
            ORDER BY symbol
            LIMIT 20
            """
        )
        for row in cur.fetchall():
            print(dict(row))


def audit_join(cur) -> None:
    print("\n" + "=" * 90)
    print("JOIN AUDIT: screener_snapshot_latest + company_master")
    print("=" * 90)

    if not has_table(cur, "screener_snapshot_latest") or not has_table(cur, "company_master"):
        print({"ok": False, "reason": "missing_table"})
        return

    cur.execute(
        """
        SELECT
            COUNT(*) AS rows,
            COUNT(COALESCE(s.company_name, cm.company_name)) AS company_name_non_null,
            COUNT(COALESCE(s.exchange, cm.exchange)) AS exchange_non_null,
            COUNT(COALESCE(s.industry, cm.industry)) AS industry_non_null,
            SUM(CASE WHEN COALESCE(s.exchange, cm.exchange) IS NULL THEN 1 ELSE 0 END) AS missing_exchange,
            SUM(CASE WHEN COALESCE(s.industry, cm.industry) IS NULL THEN 1 ELSE 0 END) AS missing_industry,
            SUM(CASE WHEN COALESCE(s.company_name, cm.company_name) IS NULL THEN 1 ELSE 0 END) AS missing_company_name
        FROM public.screener_snapshot_latest s
        LEFT JOIN public.company_master cm
          ON UPPER(cm.symbol)=UPPER(s.symbol)
        WHERE UPPER(s.mode)='MID'
          AND UPPER(s.timeframe)='D'
        """
    )
    print(dict(cur.fetchone()))

    print("\n-- joined exchange distribution")
    cur.execute(
        """
        SELECT COALESCE(s.exchange, cm.exchange) AS exchange, COUNT(*) AS count
        FROM public.screener_snapshot_latest s
        LEFT JOIN public.company_master cm
          ON UPPER(cm.symbol)=UPPER(s.symbol)
        WHERE UPPER(s.mode)='MID'
          AND UPPER(s.timeframe)='D'
        GROUP BY COALESCE(s.exchange, cm.exchange)
        ORDER BY count DESC
        """
    )
    for row in cur.fetchall():
        print(dict(row))

    print("\n-- missing metadata sample")
    cur.execute(
        """
        SELECT
            s.symbol,
            s.company_name AS s_company_name,
            cm.company_name AS cm_company_name,
            s.exchange AS s_exchange,
            cm.exchange AS cm_exchange,
            s.industry AS s_industry,
            cm.industry AS cm_industry
        FROM public.screener_snapshot_latest s
        LEFT JOIN public.company_master cm
          ON UPPER(cm.symbol)=UPPER(s.symbol)
        WHERE UPPER(s.mode)='MID'
          AND UPPER(s.timeframe)='D'
          AND (
                COALESCE(s.company_name, cm.company_name) IS NULL
             OR COALESCE(s.exchange, cm.exchange) IS NULL
             OR COALESCE(s.industry, cm.industry) IS NULL
          )
        ORDER BY s.symbol
        LIMIT 50
        """
    )
    for row in cur.fetchall():
        print(dict(row))


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            audit_table(cur, "company_master", ["symbol", "company_name", "exchange", "industry"])
            audit_table(cur, "screener_snapshot_latest", ["symbol", "company_name", "exchange", "industry", "price", "reference_price", "change_pct", "volume"])
            audit_join(cur)


if __name__ == "__main__":
    main()
