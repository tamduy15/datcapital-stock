from __future__ import annotations

from datetime import datetime

from app.db.duckdb import get_duckdb_connection
from vnstock_pipeline.stream.utils.market_hours import trading_hours


def _fmt_dt(value) -> str:
    if value is None:
        return "None"
    try:
        return value.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(value)


def _seconds_ago(value) -> float | None:
    if value is None:
        return None
    try:
        return (datetime.now() - value).total_seconds()
    except Exception:
        return None


def _market_status() -> dict:
    try:
        return trading_hours(market="HOSE", enable_log=False)
    except Exception:
        return {
            "is_trading_hour": False,
            "trading_session": "unknown",
            "data_status": "unknown",
            "market": "HOSE",
            "time": _fmt_dt(datetime.now()),
        }


def _is_live_session(market_info: dict) -> bool:
    if not market_info:
        return False
    return bool(market_info.get("is_trading_hour"))


def _status_from_age(
    age_seconds: float | None,
    warn_after: int,
    fail_after: int,
    live_session: bool,
) -> str:
    if age_seconds is None:
        return "FAIL" if live_session else "IDLE"

    if live_session:
        if age_seconds > fail_after:
            return "FAIL"
        if age_seconds > warn_after:
            return "WARN"
        return "OK"

    # Ngoài phiên: không fail chỉ vì dữ liệu không còn realtime
    if age_seconds <= fail_after:
        return "OK"
    return "IDLE"


def _print_section(title: str):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def main():
    now = datetime.now()
    market_info = _market_status()
    live_session = _is_live_session(market_info)

    with get_duckdb_connection() as con:
        quote_row = con.execute(
            """
            SELECT symbol, last_price, change_pct, volume, snapshot_time
            FROM quote_snapshot_latest
            ORDER BY snapshot_time DESC
            LIMIT 1
            """
        ).fetchone()

        quote_count_row = con.execute(
            """
            SELECT COUNT(*)
            FROM quote_snapshot_latest
            """
        ).fetchone()

        signal_row = con.execute(
            """
            SELECT symbol, timeframe, mode, last_signal_label, last_signal_time, snapshot_time
            FROM signal_snapshot_latest
            ORDER BY snapshot_time DESC
            LIMIT 1
            """
        ).fetchone()

        signal_count_row = con.execute(
            """
            SELECT COUNT(*)
            FROM signal_snapshot_latest
            """
        ).fetchone()

        screener_row = con.execute(
            """
            SELECT symbol, mode, timeframe, price, change_pct, volume, last_signal_time, snapshot_time
            FROM screener_snapshot_latest
            ORDER BY snapshot_time DESC
            LIMIT 1
            """
        ).fetchone()

        screener_count_row = con.execute(
            """
            SELECT COUNT(*)
            FROM screener_snapshot_latest
            """
        ).fetchone()

        index_row = con.execute(
            """
            SELECT symbol, last_price, change_pct, volume, snapshot_time
            FROM market_index_snapshot_latest
            ORDER BY snapshot_time DESC
            LIMIT 1
            """
        ).fetchone()

        index_count_row = con.execute(
            """
            SELECT COUNT(*)
            FROM market_index_snapshot_latest
            """
        ).fetchone()

        mwg_quote_row = con.execute(
            """
            SELECT symbol, last_price, change_pct, volume, snapshot_time
            FROM quote_snapshot_latest
            WHERE symbol = 'MWG'
            ORDER BY snapshot_time DESC
            LIMIT 1
            """
        ).fetchone()

        mwg_signal_row = con.execute(
            """
            SELECT symbol, timeframe, mode, last_signal_label, last_signal_time, snapshot_time
            FROM signal_snapshot_latest
            WHERE symbol = 'MWG'
            ORDER BY snapshot_time DESC
            LIMIT 1
            """
        ).fetchone()

    quote_age = _seconds_ago(quote_row[4] if quote_row else None)
    signal_age = _seconds_ago(signal_row[5] if signal_row else None)
    screener_age = _seconds_ago(screener_row[7] if screener_row else None)
    index_age = _seconds_ago(index_row[4] if index_row else None)

    quote_status = _status_from_age(quote_age, warn_after=60, fail_after=300, live_session=live_session)
    signal_status = _status_from_age(signal_age, warn_after=180, fail_after=900, live_session=live_session)
    screener_status = _status_from_age(screener_age, warn_after=120, fail_after=600, live_session=live_session)
    index_status = _status_from_age(index_age, warn_after=120, fail_after=600, live_session=live_session)

    overall = "OK"
    statuses = {quote_status, signal_status, screener_status, index_status}

    if live_session:
        if "FAIL" in statuses:
            overall = "FAIL"
        elif "WARN" in statuses:
            overall = "WARN"
    else:
        if statuses == {"IDLE"}:
            overall = "IDLE"
        elif "FAIL" in statuses:
            overall = "WARN"
        elif "IDLE" in statuses:
            overall = "IDLE"

    print(f"CHECK TIME : {_fmt_dt(now)}")
    print(f"OVERALL    : {overall}")

    _print_section("MARKET SESSION")
    print(f"Market        : {market_info.get('market')}")
    print(f"Session       : {market_info.get('trading_session')}")
    print(f"Is live       : {market_info.get('is_trading_hour')}")
    print(f"Data status   : {market_info.get('data_status')}")
    print(f"Market time   : {market_info.get('time')}")

    _print_section("LATEST QUOTE SNAPSHOT")
    print(f"Status     : {quote_status}")
    print(f"Total rows : {quote_count_row[0] if quote_count_row else 0}")
    if quote_row:
        print(f"Symbol     : {quote_row[0]}")
        print(f"Last price : {quote_row[1]}")
        print(f"Change %   : {quote_row[2]}")
        print(f"Volume     : {quote_row[3]}")
        print(f"Snapshot   : {_fmt_dt(quote_row[4])}")
        print(f"Age (sec)  : {round(quote_age, 1) if quote_age is not None else 'None'}")
    else:
        print("No data")

    _print_section("LATEST SIGNAL SNAPSHOT")
    print(f"Status     : {signal_status}")
    print(f"Total rows : {signal_count_row[0] if signal_count_row else 0}")
    if signal_row:
        print(f"Symbol     : {signal_row[0]}")
        print(f"Timeframe  : {signal_row[1]}")
        print(f"Mode       : {signal_row[2]}")
        print(f"Signal     : {signal_row[3]}")
        print(f"Signal time: {_fmt_dt(signal_row[4])}")
        print(f"Snapshot   : {_fmt_dt(signal_row[5])}")
        print(f"Age (sec)  : {round(signal_age, 1) if signal_age is not None else 'None'}")
    else:
        print("No data")

    _print_section("LATEST SCREENER SNAPSHOT")
    print(f"Status     : {screener_status}")
    print(f"Total rows : {screener_count_row[0] if screener_count_row else 0}")
    if screener_row:
        print(f"Symbol     : {screener_row[0]}")
        print(f"Mode       : {screener_row[1]}")
        print(f"Timeframe  : {screener_row[2]}")
        print(f"Price      : {screener_row[3]}")
        print(f"Change %   : {screener_row[4]}")
        print(f"Volume     : {screener_row[5]}")
        print(f"Last signal: {_fmt_dt(screener_row[6])}")
        print(f"Snapshot   : {_fmt_dt(screener_row[7])}")
        print(f"Age (sec)  : {round(screener_age, 1) if screener_age is not None else 'None'}")
    else:
        print("No data")

    _print_section("LATEST MARKET INDEX SNAPSHOT")
    print(f"Status     : {index_status}")
    print(f"Total rows : {index_count_row[0] if index_count_row else 0}")
    if index_row:
        print(f"Symbol     : {index_row[0]}")
        print(f"Last price : {index_row[1]}")
        print(f"Change %   : {index_row[2]}")
        print(f"Volume     : {index_row[3]}")
        print(f"Snapshot   : {_fmt_dt(index_row[4])}")
        print(f"Age (sec)  : {round(index_age, 1) if index_age is not None else 'None'}")
    else:
        print("No data")

    _print_section("MWG CHECK")
    if mwg_quote_row:
        print(
            f"QUOTE      : {mwg_quote_row[0]} | price={mwg_quote_row[1]} | "
            f"change_pct={mwg_quote_row[2]} | volume={mwg_quote_row[3]} | "
            f"snapshot={_fmt_dt(mwg_quote_row[4])}"
        )
    else:
        print("QUOTE      : No MWG quote data")

    if mwg_signal_row:
        print(
            f"SIGNAL     : {mwg_signal_row[0]} | tf={mwg_signal_row[1]} | mode={mwg_signal_row[2]} | "
            f"label={mwg_signal_row[3]} | signal_time={_fmt_dt(mwg_signal_row[4])} | "
            f"snapshot={_fmt_dt(mwg_signal_row[5])}"
        )
    else:
        print("SIGNAL     : No MWG signal data")

    _print_section("HEALTH SUMMARY")
    print(
        {
            "overall": overall,
            "live_session": live_session,
            "market_session": market_info.get("trading_session"),
            "quote_status": quote_status,
            "signal_status": signal_status,
            "screener_status": screener_status,
            "index_status": index_status,
            "quote_age_sec": round(quote_age, 1) if quote_age is not None else None,
            "signal_age_sec": round(signal_age, 1) if signal_age is not None else None,
            "screener_age_sec": round(screener_age, 1) if screener_age is not None else None,
            "index_age_sec": round(index_age, 1) if index_age is not None else None,
        }
    )


if __name__ == "__main__":
    main()