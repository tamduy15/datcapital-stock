from __future__ import annotations

from app.services.watchlist_notification_service import (
    process_watchlist_notifications_for_all_users,
)


def main():
    result = process_watchlist_notifications_for_all_users()
    print(result)


if __name__ == "__main__":
    main()