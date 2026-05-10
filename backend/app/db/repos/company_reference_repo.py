from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def upsert_company_reference_rows(rows: list[tuple]) -> None:
    if not rows:
        return

    payload = []
    for row in rows:
        if len(row) != 5:
            raise ValueError(f"company reference row length mismatch: expected 5, got {len(row)}")

        symbol = str(row[0] or "").strip().upper()
        if not symbol:
            continue

        payload.append(
            {
                "symbol": symbol,
                "company_name": row[1],
                "exchange": str(row[2]).strip().upper() if row[2] else None,
                "industry": row[3],
                "sector": row[4],
            }
        )

    if not payload:
        return

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for item in payload:
                cur.execute(
                    """
                    INSERT INTO company_master (
                        symbol,
                        company_name,
                        exchange,
                        industry,
                        sector,
                        updated_at
                    )
                    VALUES (
                        %(symbol)s,
                        %(company_name)s,
                        %(exchange)s,
                        %(industry)s,
                        %(sector)s,
                        now()
                    )
                    ON CONFLICT (symbol) DO UPDATE SET
                        company_name = COALESCE(EXCLUDED.company_name, company_master.company_name),
                        exchange = COALESCE(EXCLUDED.exchange, company_master.exchange),
                        industry = COALESCE(EXCLUDED.industry, company_master.industry),
                        sector = COALESCE(EXCLUDED.sector, company_master.sector),
                        updated_at = now()
                    """,
                    item,
                )

        con.commit()