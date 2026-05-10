from __future__ import annotations

import json
import os
import pprint
from pathlib import Path

import redis
from dotenv import load_dotenv

from app.db.postgres_sync import get_postgres_connection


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


def _get_json(key: str) -> dict | None:
    raw = _redis_client().get(key)
    if not raw:
        return None

    try:
        return json.loads(raw)
    except Exception:
        return {"raw": raw}


def main() -> None:
    symbol = os.getenv("CHECK_SYMBOL", "MWG").strip().upper() or "MWG"

    print(f"QUOTE {symbol} - Redis")
    pprint.pp(_get_json(f"dc:quote:{symbol}"))

    print(f"\nSIGNAL {symbol} - Redis")
    # mặc định Datcap đang dùng mid/D
    pprint.pp(_get_json(f"dc:signal:{symbol}:mid:D"))

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            print(f"\nSCREENER {symbol} - PostgreSQL")
            cur.execute(
                """
                SELECT
                    symbol,
                    mode,
                    timeframe,
                    price,
                    change_pct,
                    volume,
                    signal,
                    signal_code,
                    last_signal_time,
                    snapshot_time,
                    updated_at
                FROM screener_snapshot_latest
                WHERE UPPER(symbol) = %(symbol)s
                ORDER BY updated_at DESC
                LIMIT 10
                """,
                {"symbol": symbol},
            )
            pprint.pp([dict(row) for row in cur.fetchall()])

            print(f"\nSIGNAL SNAPSHOT {symbol} - PostgreSQL")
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
                WHERE UPPER(symbol) = %(symbol)s
                ORDER BY updated_at DESC
                LIMIT 10
                """,
                {"symbol": symbol},
            )
            pprint.pp([dict(row) for row in cur.fetchall()])


if __name__ == "__main__":
    main()