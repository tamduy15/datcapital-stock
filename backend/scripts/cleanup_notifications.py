from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

from app.db.repos.notification_repo import cleanup_runtime_notifications


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cleanup Datcap runtime notifications")
    parser.add_argument("--runtime-days", type=int, default=7)
    parser.add_argument("--read-days", type=int, default=3)
    parser.add_argument("--keep-latest-per-user", type=int, default=200)
    args = parser.parse_args()

    load_dotenv(BACKEND_DIR / ".env")
    load_dotenv()

    result = cleanup_runtime_notifications(
        runtime_days=args.runtime_days,
        read_days=args.read_days,
        keep_latest_per_user=args.keep_latest_per_user,
    )

    print(
        {
            "service": "cleanup_notifications",
            "result": result,
            "updated_at": now_iso(),
        },
        flush=True,
    )


if __name__ == "__main__":
    main()