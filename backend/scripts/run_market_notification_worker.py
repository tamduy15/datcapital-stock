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

from app.services.market_notification_service import process_market_notifications


stop = False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def handle_signal(signum, frame) -> None:
    global stop
    stop = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Datcap market notification worker")
    parser.add_argument("--interval", type=float, default=120.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    load_dotenv(BACKEND_DIR / ".env")
    load_dotenv()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    while True:
        started = time.time()

        try:
            result = process_market_notifications()
            print(
                {
                    "service": "market_notification_worker",
                    "result": result,
                    "updated_at": now_iso(),
                },
                flush=True,
            )

        except Exception as exc:
            print(
                {
                    "service": "market_notification_worker",
                    "error": repr(exc),
                    "updated_at": now_iso(),
                },
                flush=True,
            )

        if args.once or stop:
            break

        elapsed = time.time() - started
        sleep_for = max(float(args.interval) - elapsed, 10.0)
        time.sleep(sleep_for)


if __name__ == "__main__":
    main()