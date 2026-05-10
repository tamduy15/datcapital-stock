from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

from app.db.postgres_sync import get_postgres_connection

try:
    from vnstock_pipeline.stream.utils.market_hours import trading_hours
except Exception:
    trading_hours = None


INDEX_KEYS = ["VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"]


def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parent
    env_path = backend_dir / ".env"

    if env_path.exists():
        load_dotenv(env_path)

    load_dotenv()


def _redis_client():
    _load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _fmt_dt(value: Any) -> str:
    if value is None:
        return "None"

    try:
        return value.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(value)


def _parse_dt(value: Any):
    if value is None:
        return None

    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    text = str(value).strip()
    if not text:
        return None

    for candidate in [
        text,
        text.replace("Z", "+00:00"),
        text.replace(" ", "T"),
        text.replace(" ", "T").replace("Z", "+00:00"),
    ]:
        try:
            parsed = datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except Exception:
            pass

    return None


def _seconds_ago(value: Any) -> float | None:
    parsed = _parse_dt(value)

    if parsed is None:
        return None

    now = datetime.now(timezone.utc)
    return (now - parsed).total_seconds()


def _market_status() -> dict:
    if trading_hours is None:
        return {
            "is_trading_hour": False,
            "trading_session": "unknown",
            "data_status": "unknown",
            "market": "HOSE",
            "time": _fmt_dt(datetime.now()),
        }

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
    return bool(market_info and market_info.get("is_trading_hour"))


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

    if age_seconds <= fail_after:
        return "OK"

    return "IDLE"


def _print_section(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def _redis_json(key: str) -> dict | None:
    raw = _redis_client().get(key)

    if not raw:
        return None

    try:
        payload = json.loads(raw)
        return payload if isinstance(payload, dict) else {"raw": payload}
    except Exception:
        return {"raw": raw}


def _redis_quote_keys_count() -> int:
    client = _redis_client()
    return sum(1 for _ in client.scan_iter("dc:quote:*"))


def _redis_signal_keys_count() -> int:
    client = _redis_client()
    return sum(1 for _ in client.scan_iter("dc:signal:*"))


def _latest_redis_quote() -> dict | None:
    client = _redis_client()

    latest_payload = None
    latest_age = None

    for key in client.scan_iter("dc:quote:*"):
        raw = client.get(key)
        if not raw:
            continue

        try:
            payload = json.loads(raw)
        except Exception:
            continue

        age = _seconds_ago(payload.get("snapshot_time") or payload.get("updated_at"))

        if latest_payload is None:
            latest_payload = payload
            latest_age = age
            continue

        if age is not None and (latest_age is None or age < latest_age):
            latest_payload = payload
            latest_age = age

    return latest_payload


def _latest_index_quote() -> dict | None:
    payloads = []

    for symbol in INDEX_KEYS:
        payload = _redis_json(f"dc:quote:{symbol}")
        if payload:
            payloads.append(payload)

    if not payloads:
        return None

    payloads.sort(
        key=lambda item: _seconds_ago(item.get("snapshot_time") or item.get("updated_at")) or 10**12
    )

    return payloads[0]


def _load_postgres_rows() -> dict:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT
                    symbol,
                    timeframe,
                    mode,
                    last_signal_label,
                    last_signal_time,
                    snapshot_time,
                    updated_at
                FROM signal_snapshot_latest
                ORDER BY updated_at DESC
                LIMIT 1
                """
            )
            signal_row = cur.fetchone()

            cur.execute("SELECT COUNT(*) AS total FROM signal_snapshot_latest")
            signal_count_row = cur.fetchone()

            cur.execute(
                """
                SELECT
                    symbol,
                    mode,
                    timeframe,
                    price,
                    change_pct,
                    volume,
                    last_signal_time,
                    snapshot_time,
                    updated_at
                FROM screener_snapshot_latest
                ORDER BY updated_at DESC
                LIMIT 1
                """
            )
            screener_row = cur.fetchone()

            cur.execute("SELECT COUNT(*) AS total FROM screener_snapshot_latest")
            screener_count_row = cur.fetchone()

            cur.execute(
                """
                SELECT
                    symbol,
                    timeframe,
                    mode,
                    last_signal_label,
                    last_signal_time,
                    snapshot_time,
                    updated_at
                FROM signal_snapshot_latest
                WHERE symbol = 'MWG'
                ORDER BY updated_at DESC
                LIMIT 1
                """
            )
            mwg_signal_row = cur.fetchone()

            cur.execute(
                """
                SELECT
                    symbol,
                    price,
                    change_pct,
                    volume,
                    snapshot_time,
                    updated_at
                FROM screener_snapshot_latest
                WHERE symbol = 'MWG'
                ORDER BY updated_at DESC
                LIMIT 1
                """
            )
            mwg_screener_row = cur.fetchone()

    return {
        "signal_row": dict(signal_row) if signal_row else None,
        "signal_count": int(signal_count_row["total"]) if signal_count_row else 0,
        "screener_row": dict(screener_row) if screener_row else None,
        "screener_count": int(screener_count_row["total"]) if screener_count_row else 0,
        "mwg_signal_row": dict(mwg_signal_row) if mwg_signal_row else None,
        "mwg_screener_row": dict(mwg_screener_row) if mwg_screener_row else None,
    }


def main() -> None:
    now = datetime.now(timezone.utc)
    market_info = _market_status()
    live_session = _is_live_session(market_info)

    pg = _load_postgres_rows()

    quote_count = _redis_quote_keys_count()
    signal_redis_count = _redis_signal_keys_count()

    quote_payload = _latest_redis_quote()
    index_payload = _latest_index_quote()

    signal_row = pg["signal_row"]
    screener_row = pg["screener_row"]

    quote_age = _seconds_ago(
        quote_payload.get("snapshot_time") or quote_payload.get("updated_at")
        if quote_payload
        else None
    )
    index_age = _seconds_ago(
        index_payload.get("snapshot_time") or index_payload.get("updated_at")
        if index_payload
        else None
    )
    signal_age = _seconds_ago(
        signal_row.get("snapshot_time") or signal_row.get("updated_at")
        if signal_row
        else None
    )
    screener_age = _seconds_ago(
        screener_row.get("snapshot_time") or screener_row.get("updated_at")
        if screener_row
        else None
    )

    quote_status = _status_from_age(quote_age, warn_after=60, fail_after=300, live_session=live_session)
    signal_status = _status_from_age(signal_age, warn_after=180, fail_after=900, live_session=live_session)
    screener_status = _status_from_age(screener_age, warn_after=120, fail_after=600, live_session=live_session)
    index_status = _status_from_age(index_age, warn_after=120, fail_after=600, live_session=live_session)

    statuses = {quote_status, signal_status, screener_status, index_status}

    overall = "OK"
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

    _print_section("LATEST QUOTE SNAPSHOT - REDIS")
    print(f"Status     : {quote_status}")
    print(f"Total keys : {quote_count}")
    if quote_payload:
        print(f"Symbol     : {quote_payload.get('symbol')}")
        print(f"Last price : {quote_payload.get('last_price') or quote_payload.get('price')}")
        print(f"Change %   : {quote_payload.get('change_pct')}")
        print(f"Volume     : {quote_payload.get('volume') or quote_payload.get('last_volume')}")
        print(f"Snapshot   : {quote_payload.get('snapshot_time') or quote_payload.get('updated_at')}")
        print(f"Age (sec)  : {round(quote_age, 1) if quote_age is not None else 'None'}")
    else:
        print("No Redis quote data")

    _print_section("LATEST SIGNAL SNAPSHOT - POSTGRES")
    print(f"Status     : {signal_status}")
    print(f"Total rows : {pg['signal_count']}")
    print(f"Redis keys : {signal_redis_count}")
    if signal_row:
        print(f"Symbol     : {signal_row.get('symbol')}")
        print(f"Timeframe  : {signal_row.get('timeframe')}")
        print(f"Mode       : {signal_row.get('mode')}")
        print(f"Signal     : {signal_row.get('last_signal_label')}")
        print(f"Signal time: {_fmt_dt(signal_row.get('last_signal_time'))}")
        print(f"Snapshot   : {_fmt_dt(signal_row.get('snapshot_time') or signal_row.get('updated_at'))}")
        print(f"Age (sec)  : {round(signal_age, 1) if signal_age is not None else 'None'}")
    else:
        print("No PostgreSQL signal data")

    _print_section("LATEST SCREENER SNAPSHOT - POSTGRES")
    print(f"Status     : {screener_status}")
    print(f"Total rows : {pg['screener_count']}")
    if screener_row:
        print(f"Symbol     : {screener_row.get('symbol')}")
        print(f"Mode       : {screener_row.get('mode')}")
        print(f"Timeframe  : {screener_row.get('timeframe')}")
        print(f"Price      : {screener_row.get('price')}")
        print(f"Change %   : {screener_row.get('change_pct')}")
        print(f"Volume     : {screener_row.get('volume')}")
        print(f"Last signal: {_fmt_dt(screener_row.get('last_signal_time'))}")
        print(f"Snapshot   : {_fmt_dt(screener_row.get('snapshot_time') or screener_row.get('updated_at'))}")
        print(f"Age (sec)  : {round(screener_age, 1) if screener_age is not None else 'None'}")
    else:
        print("No PostgreSQL screener data")

    _print_section("LATEST MARKET INDEX SNAPSHOT - REDIS")
    print(f"Status     : {index_status}")
    print(f"Index keys : {sum(1 for key in INDEX_KEYS if _redis_json(f'dc:quote:{key}'))}")
    if index_payload:
        print(f"Symbol     : {index_payload.get('symbol')}")
        print(f"Last price : {index_payload.get('last_price') or index_payload.get('price')}")
        print(f"Change %   : {index_payload.get('change_pct')}")
        print(f"Volume     : {index_payload.get('volume') or index_payload.get('last_volume')}")
        print(f"Snapshot   : {index_payload.get('snapshot_time') or index_payload.get('updated_at')}")
        print(f"Age (sec)  : {round(index_age, 1) if index_age is not None else 'None'}")
    else:
        print("No Redis index data")

    _print_section("MWG CHECK")
    mwg_quote = _redis_json("dc:quote:MWG")
    mwg_signal_redis = _redis_json("dc:signal:MWG:mid:D")
    mwg_signal_pg = pg["mwg_signal_row"]
    mwg_screener_pg = pg["mwg_screener_row"]

    if mwg_quote:
        print(
            f"QUOTE REDIS: MWG | price={mwg_quote.get('last_price') or mwg_quote.get('price')} | "
            f"change_pct={mwg_quote.get('change_pct')} | volume={mwg_quote.get('volume') or mwg_quote.get('last_volume')} | "
            f"snapshot={mwg_quote.get('snapshot_time') or mwg_quote.get('updated_at')}"
        )
    else:
        print("QUOTE REDIS: No MWG quote data")

    if mwg_signal_redis:
        print(
            f"SIGNAL REDIS: MWG | label={mwg_signal_redis.get('signal_code') or mwg_signal_redis.get('last_signal_code')} | "
            f"snapshot={mwg_signal_redis.get('updated_at') or mwg_signal_redis.get('snapshot_time')}"
        )
    else:
        print("SIGNAL REDIS: No MWG signal data")

    if mwg_signal_pg:
        print(
            f"SIGNAL PG   : MWG | tf={mwg_signal_pg.get('timeframe')} | mode={mwg_signal_pg.get('mode')} | "
            f"label={mwg_signal_pg.get('last_signal_label')} | "
            f"signal_time={_fmt_dt(mwg_signal_pg.get('last_signal_time'))} | "
            f"snapshot={_fmt_dt(mwg_signal_pg.get('snapshot_time') or mwg_signal_pg.get('updated_at'))}"
        )
    else:
        print("SIGNAL PG   : No MWG signal data")

    if mwg_screener_pg:
        print(
            f"SCREENER PG : MWG | price={mwg_screener_pg.get('price')} | "
            f"change_pct={mwg_screener_pg.get('change_pct')} | volume={mwg_screener_pg.get('volume')} | "
            f"snapshot={_fmt_dt(mwg_screener_pg.get('snapshot_time') or mwg_screener_pg.get('updated_at'))}"
        )
    else:
        print("SCREENER PG : No MWG screener data")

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
            "redis_quote_keys": quote_count,
            "redis_signal_keys": signal_redis_count,
            "postgres_signal_rows": pg["signal_count"],
            "postgres_screener_rows": pg["screener_count"],
        }
    )


if __name__ == "__main__":
    main()