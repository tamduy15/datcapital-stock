from __future__ import annotations

import argparse
import json

from app.services.realtime_market_ingest_service import ingest_realtime_market_data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stock-limit", type=int, default=0)
    args = parser.parse_args()

    stock_limit = args.stock_limit if args.stock_limit and args.stock_limit > 0 else None

    result = ingest_realtime_market_data(stock_limit=stock_limit)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
