from __future__ import annotations

import argparse
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

from app.db.repos.notification_repo import cleanup_runtime_notifications
from app.services.watchlist_notification_service import (
    process_watchlist_notifications_for_all_users,
)


stop = False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def handle_signal(signum, frame) -> None:
    global stop
    stop = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Datcap watchlist notification worker")
    parser.add_argument("--interval", type=float, default=30.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--cleanup-interval", type=float, default=6 * 60 * 60)
    parser.add_argument("--runtime-days", type=int, default=7)
    parser.add_argument("--read-days", type=int, default=3)
    parser.add_argument("--keep-latest-per-user", type=int, default=200)
    args = parser.parse_args()

    load_dotenv(BACKEND_DIR / ".env")
    load_dotenv()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    last_cleanup_ts = 0.0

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

            if time.time() - last_cleanup_ts >= args.cleanup_interval:
                cleanup_result = cleanup_runtime_notifications(
                    runtime_days=args.runtime_days,
                    read_days=args.read_days,
                    keep_latest_per_user=args.keep_latest_per_user,
                )
                last_cleanup_ts = time.time()

                print(
                    {
                        "service": "watchlist_notification_worker",
                        "cleanup": cleanup_result,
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

        elapsed = time.time() - started
        sleep_for = max(float(args.interval) - elapsed, 5.0)
        time.sleep(sleep_for)


if __name__ == "__main__":
    main()