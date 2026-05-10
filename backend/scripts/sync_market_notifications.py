from __future__ import annotations

from app.services.market_notification_service import process_market_notifications


def main():
    result = process_market_notifications()
    print(result)


if __name__ == "__main__":
    main()