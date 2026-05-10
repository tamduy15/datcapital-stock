from __future__ import annotations

from app.db.repos.notification_repo import delete_notifications_older_than_days


def main():
    deleted = delete_notifications_older_than_days(1)
    print({"ok": True, "deleted": deleted})


if __name__ == "__main__":
    main()