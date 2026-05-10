from __future__ import annotations

from app.db.postgres_sync import get_postgres_connection


def replace_market_ranking_rows(market_index: str, rows: list[tuple]) -> None:
    clean_index = str(market_index or "").strip().upper()

    payload = []
    for row in rows:
        if len(row) != 12:
            raise ValueError(f"market ranking row length mismatch: expected 12, got {len(row)}")

        payload.append(
            {
                "rank_type": row[0],
                "market_index": row[1],
                "symbol": row[2],
                "exchange": row[3],
                "price": row[4],
                "change": row[5],
                "change_pct": row[6],
                "value": row[7],
                "avg_volume_20d": row[8],
                "volume_spike_20d_pct": row[9],
                "last_updated": row[10],
                "snapshot_time": row[11],
            }
        )

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                DELETE FROM market_ranking_snapshot_latest
                WHERE UPPER(market_index) = %(market_index)s
                """,
                {"market_index": clean_index},
            )

            for item in payload:
                cur.execute(
                    """
                    INSERT INTO market_ranking_snapshot_latest (
                        rank_type,
                        market_index,
                        symbol,
                        exchange,
                        price,
                        change,
                        change_pct,
                        value,
                        avg_volume_20d,
                        volume_spike_20d_pct,
                        last_updated,
                        snapshot_time
                    )
                    VALUES (
                        %(rank_type)s,
                        %(market_index)s,
                        %(symbol)s,
                        %(exchange)s,
                        %(price)s,
                        %(change)s,
                        %(change_pct)s,
                        %(value)s,
                        %(avg_volume_20d)s,
                        %(volume_spike_20d_pct)s,
                        %(last_updated)s,
                        %(snapshot_time)s
                    )
                    """,
                    item,
                )

        con.commit()