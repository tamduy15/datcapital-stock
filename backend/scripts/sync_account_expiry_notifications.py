from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from app.db.repos.user_repo import list_users
from app.services.notification_service import (
    create_account_expiry_notification_if_needed,
)


def main():
    users = list_users()
    now = datetime.now(timezone.utc)

    created = 0
    checked = 0

    for user in users:
        if not user:
            continue

        if not bool(user.get("is_active")):
            continue

        expires_at = user.get("expires_at")
        if not expires_at:
            continue

        checked += 1

        try:
            parsed = pd.to_datetime(expires_at, utc=True).to_pydatetime()
        except Exception:
            continue

        diff_days = (parsed.date() - now.date()).days

        if diff_days in {7, 3, 1, 0}:
          ok = create_account_expiry_notification_if_needed(
              user_id=str(user["id"]),
              expires_at=str(expires_at),
              days_left=diff_days,
          )
          if ok:
              created += 1

    print(
        {
            "ok": True,
            "checked": checked,
            "created": created,
        }
    )


if __name__ == "__main__":
    main()