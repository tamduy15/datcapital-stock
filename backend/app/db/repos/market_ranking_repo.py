from __future__ import annotations

from app.db.duckdb import get_duckdb_connection


def replace_market_ranking_rows(market_index: str, rows: list[tuple]) -> None:
    with get_duckdb_connection() as con:
        con.execute(
            "DELETE FROM market_ranking_snapshot_latest WHERE market_index = ?",
            [market_index],
        )

        if rows:
            con.executemany(
                """
                INSERT INTO market_ranking_snapshot_latest (
                  rank_type, market_index, symbol, exchange, price, change, change_pct,
                  value, avg_volume_20d, volume_spike_20d_pct, last_updated, snapshot_time
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        con.commit()