from app.db.duckdb import get_duckdb_connection
import pprint

with get_duckdb_connection() as con:
    print("QUOTE MWG")
    pprint.pp(
        con.execute(
            """
            SELECT symbol, last_price, change_pct, volume, snapshot_time
            FROM quote_snapshot_latest
            WHERE symbol = 'MWG'
            ORDER BY snapshot_time DESC
            LIMIT 5
            """
        ).fetchall()
    )

    print("\nSCREENER MWG")
    pprint.pp(
        con.execute(
            """
            SELECT symbol, mode, timeframe, price, change_pct, volume, last_signal_time, snapshot_time
            FROM screener_snapshot_latest
            WHERE symbol = 'MWG'
            ORDER BY snapshot_time DESC
            LIMIT 10
            """
        ).fetchall()
    )

    print("\nSIGNAL MWG")
    pprint.pp(
        con.execute(
            """
            SELECT symbol, timeframe, mode, last_signal_label, last_signal_time, snapshot_time
            FROM signal_snapshot_latest
            WHERE symbol = 'MWG'
            ORDER BY snapshot_time DESC
            LIMIT 10
            """
        ).fetchall()
    )