from __future__ import annotations

import argparse
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

from app.services.watchlist_notification_service import (
    process_watchlist_notifications_for_all_users,
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main() -> None:
    parser = argparse.ArgumentParser(description="Datcap watchlist notification worker")
    parser.add_argument("--interval", type=float, default=30.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    load_dotenv(BACKEND_DIR / ".env")
    load_dotenv()

    stop = False

    def _stop(*_: Any) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    while True:
        started = time.time()

        try:
            result = process_watchlist_notifications_for_all_users()
            print(
                {
                    "service": "watchlist_notification_worker",
                    "result": result,
                    "updated_at": now_iso(),
                },
                flush=True,
            )
        except Exception as exc:
            print(
                {
                    "service": "watchlist_notification_worker",
                    "error": repr(exc),
                    "updated_at": now_iso(),
                },
                flush=True,
            )

        if args.once or stop:
            break

        time.sleep(max(args.interval - (time.time() - started), 5.0))


if __name__ == "__main__":
    main()