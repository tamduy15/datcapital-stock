from __future__ import annotations

from datetime import datetime, UTC

from app.db.repos.market_ranking_repo import replace_market_ranking_rows
from app.services.vnstock.insights_service import get_top_movers


INDICES = ["VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"]


def _build_rows(market_index: str, payload: dict) -> list[tuple]:
    rows: list[tuple] = []
    snapshot_time = datetime.now(UTC)

    mapping = {
        "gainers": "gainer",
        "losers": "loser",
        "top_value": "value",
        "top_volume": "volume",
    }

    for source_key, rank_type in mapping.items():
        for item in payload.get(source_key, []):
            symbol = item.get("symbol")
            if not symbol:
                continue

            rows.append(
                (
                    rank_type,
                    market_index,
                    str(symbol).upper(),
                    item.get("exchange"),
                    item.get("price"),
                    item.get("change"),
                    item.get("change_pct"),
                    item.get("value"),
                    item.get("avg_volume_20d"),
                    item.get("volume_spike_20d_pct"),
                    item.get("last_updated"),
                    snapshot_time,
                )
            )

    return rows


def main():
    total_rows = 0

    for market_index in INDICES:
        try:
            payload = get_top_movers(index=market_index, limit=20)
            rows = _build_rows(market_index, payload)
            replace_market_ranking_rows(market_index, rows)
            total_rows += len(rows)
            print(f"ok {market_index}: rows={len(rows)}")
        except Exception as exc:
            print(f"failed {market_index}: {exc}")

    print(f"Done. total_rows={total_rows}")


if __name__ == "__main__":
    main()