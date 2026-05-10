from __future__ import annotations

import json
import os
from pathlib import Path

import redis
from dotenv import load_dotenv

from app.db.postgres_sync import get_postgres_connection


def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    env_path = backend_dir / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    load_dotenv()


def _redis_client():
    _load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def main() -> None:
    client = _redis_client()

    keys = list(client.scan_iter("dc:quote:*"))
    updated = 0
    skipped = 0
    rows_seen = 0

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for key in keys:
                raw = client.get(key)
                if not raw:
                    skipped += 1
                    continue

                try:
                    payload = json.loads(raw)
                except Exception:
                    skipped += 1
                    continue

                symbol = str(payload.get("symbol") or "").strip().upper()
                exchange = str(payload.get("exchange") or "").strip().upper()

                if not symbol or not exchange:
                    skipped += 1
                    continue

                rows_seen += 1

                cur.execute(
                    """
                    UPDATE company_master
                    SET exchange = %(exchange)s,
                        updated_at = now()
                    WHERE upper(symbol) = %(symbol)s
                      AND (
                        exchange IS NULL
                        OR trim(exchange) = ''
                      )
                    """,
                    {
                        "symbol": symbol,
                        "exchange": exchange,
                    },
                )

                updated += cur.rowcount or 0

        con.commit()

    print(f"Redis quote keys: {len(keys)}")
    print(f"Rows with exchange: {rows_seen}")
    print(f"Company exchange updated: {updated}")
    print(f"Skipped: {skipped}")


if __name__ == "__main__":
    main()