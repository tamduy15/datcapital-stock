from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


EXCHANGE_TO_INDEX = {
    "HOSE": ("VNINDEX", "VNINDEX"),
    "HNX": ("HNX", "HNX"),
    "UPCOM": ("UPCOM", "UPCOM"),
}


def main() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for exchange, (symbol, name) in EXCHANGE_TO_INDEX.items():
                cur.execute("""
                    SELECT
                        COUNT(*) AS total,
                        SUM(CASE WHEN change_pct > 0 THEN 1 ELSE 0 END) AS advancers,
                        SUM(CASE WHEN change_pct < 0 THEN 1 ELSE 0 END) AS decliners,
                        SUM(CASE WHEN change_pct = 0 THEN 1 ELSE 0 END) AS unchanged,
                        SUM(volume) AS volume,
                        SUM(value) AS value,
                        AVG(change_pct) AS avg_change_pct,
                        MAX(snapshot_time) AS snapshot_time
                    FROM market_quote_latest
                    WHERE exchange=%s
                """, (exchange,))
                row = dict(cur.fetchone())

                cur.execute("""
                    INSERT INTO market_index_latest(
                        symbol, name,
                        last_price, reference_price, open, high, low,
                        change_value, change_pct,
                        volume, value,
                        advancers, decliners, unchanged,
                        ceiling, floor,
                        source, is_live, snapshot_time, updated_at
                    )
                    VALUES (
                        %s, %s,
                        NULL, NULL, NULL, NULL, NULL,
                        NULL, %s,
                        %s, %s,
                        %s, %s, %s,
                        NULL, NULL,
                        'derived_from_market_quote_breadth', false, %s, now()
                    )
                    ON CONFLICT (symbol)
                    DO UPDATE SET
                        name=EXCLUDED.name,
                        change_pct=EXCLUDED.change_pct,
                        volume=EXCLUDED.volume,
                        value=EXCLUDED.value,
                        advancers=EXCLUDED.advancers,
                        decliners=EXCLUDED.decliners,
                        unchanged=EXCLUDED.unchanged,
                        source=EXCLUDED.source,
                        is_live=EXCLUDED.is_live,
                        snapshot_time=EXCLUDED.snapshot_time,
                        updated_at=now()
                """, (
                    symbol,
                    name,
                    row.get("avg_change_pct"),
                    row.get("volume"),
                    row.get("value"),
                    row.get("advancers"),
                    row.get("decliners"),
                    row.get("unchanged"),
                    row.get("snapshot_time"),
                ))

            # VN30 bắt buộc có card, nhưng không fake dữ liệu giá.
            cur.execute("""
                INSERT INTO market_index_latest(
                    symbol, name, source, is_live, updated_at
                )
                VALUES ('VN30', 'VN30', 'missing_real_index_source', false, now())
                ON CONFLICT (symbol)
                DO UPDATE SET
                    name=EXCLUDED.name,
                    source=EXCLUDED.source,
                    is_live=EXCLUDED.is_live,
                    updated_at=now()
            """)

        con.commit()

    print({"ok": True, "stage": "market_index_seeded_from_breadth"})


if __name__ == "__main__":
    main()
