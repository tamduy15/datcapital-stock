from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv
from vnstock_data import Insights

from app.db.postgres_sync import get_postgres_connection


BACKEND_DIR = Path(__file__).resolve().parents[1]
RUNTIME_DIR = BACKEND_DIR / "storage" / "runtime"
RUNTIME_DIR.mkdir(parents=True, exist_ok=True)

INDEX_SYMBOLS = {
    "VNINDEX", "VN30", "HNX", "HNXINDEX", "UPCOM", "UPCOMINDEX",
    "UPINDEX", "VN30INDEX",
}

DEFAULT_EXTRA_SYMBOLS = [
    "FPT", "HPG", "SSI", "VIX", "MBB", "TCB", "VND", "VIC",
    "LPB", "VVS", "VN30F1M",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_env() -> None:
    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    load_dotenv()


def get_redis() -> redis.Redis:
    load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def normalize_symbol(value: Any) -> str | None:
    if value is None:
        return None

    symbol = str(value).strip().upper()
    if not symbol:
        return None

    if symbol in INDEX_SYMBOLS:
        return None

    if symbol in {"NAN", "NONE", "NULL", "SYMBOL"}:
        return None

    return symbol


def add_symbol(target: list[str], seen: set[str], value: Any) -> None:
    symbol = normalize_symbol(value)
    if not symbol or symbol in seen:
        return

    seen.add(symbol)
    target.append(symbol)


def symbols_from_df(df: Any) -> list[str]:
    if df is None or getattr(df, "empty", False):
        return []

    candidates = ["symbol", "ticker", "code", "stock_code", "stockCode"]
    output: list[str] = []
    seen: set[str] = set()

    for row in df.to_dict("records"):
        for col in candidates:
            if col in row:
                add_symbol(output, seen, row.get(col))
                break

    return output


def collect_from_db(
    *,
    include_all_company_master: bool = True,
    only_listed_exchanges: bool = True,
) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            # 1. Ưu tiên bảng quote state vì đây là universe phục vụ market insight.
            cur.execute("""
                SELECT symbol
                FROM market_quote_latest
                WHERE symbol IS NOT NULL
                  AND TRIM(symbol) <> ''
                ORDER BY symbol
            """)
            for row in cur.fetchall():
                add_symbol(output, seen, row.get("symbol"))

            # 2. Thêm universe từ screener mid-D.
            cur.execute("""
                SELECT symbol
                FROM screener_snapshot_latest
                WHERE UPPER(mode)='MID'
                  AND UPPER(timeframe)='D'
                  AND symbol IS NOT NULL
                  AND TRIM(symbol) <> ''
                ORDER BY symbol
            """)
            for row in cur.fetchall():
                add_symbol(output, seen, row.get("symbol"))

            # 3. Thêm company_master listed nếu cần.
            if include_all_company_master:
                if only_listed_exchanges:
                    cur.execute("""
                        SELECT symbol
                        FROM company_master
                        WHERE symbol IS NOT NULL
                          AND TRIM(symbol) <> ''
                          AND UPPER(COALESCE(exchange, '')) IN ('HOSE', 'HNX', 'UPCOM')
                        ORDER BY symbol
                    """)
                else:
                    cur.execute("""
                        SELECT symbol
                        FROM company_master
                        WHERE symbol IS NOT NULL
                          AND TRIM(symbol) <> ''
                        ORDER BY symbol
                    """)

                for row in cur.fetchall():
                    add_symbol(output, seen, row.get("symbol"))

    return output


def collect_from_screener(limit: int | None) -> list[str]:
    try:
        screener = Insights().screener()

        try:
            df = screener.filter(limit=limit) if limit else screener.filter()
        except TypeError:
            df = screener.filter()

        return symbols_from_df(df)
    except Exception as exc:
        print({"universe": "screener_failed", "error": repr(exc)}, flush=True)
        return []


def collect_from_rankings(limit: int) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    try:
        ranking = Insights().ranking()

        funcs = [
            ("gainer", lambda: ranking.gainer(index="VNINDEX", limit=limit)),
            ("loser", lambda: ranking.loser(index="VNINDEX", limit=limit)),
            ("value", lambda: ranking.value(index="VNINDEX", limit=limit)),
            ("volume", lambda: ranking.volume(index="VNINDEX", limit=limit)),
        ]

        for name, func in funcs:
            try:
                for symbol in symbols_from_df(func()):
                    add_symbol(output, seen, symbol)
            except Exception as exc:
                print({"universe": "ranking_failed", "name": name, "error": repr(exc)}, flush=True)

    except Exception as exc:
        print({"universe": "ranking_init_failed", "error": repr(exc)}, flush=True)

    return output


def collect_from_redis(client: redis.Redis) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    for pattern, prefix in [
        ("dc:quote:*", "dc:quote:"),
        ("dc:security:*", "dc:security:"),
        ("dc:signal:*", "dc:signal:"),
    ]:
        try:
            for key in client.scan_iter(pattern, count=1000):
                text = str(key)

                if not text.startswith(prefix):
                    continue

                rest = text[len(prefix):]
                symbol = rest.split(":")[0]
                add_symbol(output, seen, symbol)
        except Exception as exc:
            print({"universe": "redis_scan_failed", "pattern": pattern, "error": repr(exc)}, flush=True)

    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--screener-limit", type=int, default=1200)
    parser.add_argument("--ranking-limit", type=int, default=50)
    parser.add_argument("--include", default="")
    parser.add_argument("--max-symbols", type=int, default=0)
    parser.add_argument("--no-db", action="store_true")
    parser.add_argument("--no-insights", action="store_true")
    parser.add_argument("--include-all-company-master", action="store_true", default=True)
    parser.add_argument("--all-exchanges", action="store_true")
    args = parser.parse_args()

    client = get_redis()

    symbols: list[str] = []
    seen: set[str] = set()

    source_counts: dict[str, int] = {}

    def add_many(source: str, values: list[str]) -> None:
        before = len(symbols)
        for value in values:
            add_symbol(symbols, seen, value)
        source_counts[source] = len(symbols) - before

    add_many("default_extra", DEFAULT_EXTRA_SYMBOLS)

    manual = [x for x in args.include.split(",") if x.strip()]
    add_many("manual_include", manual)

    if not args.no_db:
        add_many(
            "db",
            collect_from_db(
                include_all_company_master=args.include_all_company_master,
                only_listed_exchanges=not args.all_exchanges,
            ),
        )

    if not args.no_insights:
        add_many("vnstock_insights_screener", collect_from_screener(args.screener_limit))
        add_many("vnstock_insights_rankings", collect_from_rankings(args.ranking_limit))

    add_many("redis_existing", collect_from_redis(client))

    if args.max_symbols and args.max_symbols > 0:
        symbols = symbols[: args.max_symbols]

    payload = {
        "symbols": symbols,
        "count": len(symbols),
        "source_counts": source_counts,
        "updated_at": now_iso(),
        "source": "db_market_quote_screener_company_master_vnstock_insights_redis",
    }

    client.set("dc:universe:realtime", json.dumps(payload, ensure_ascii=False, default=str))
    client.set("dc:universe:all", json.dumps(payload, ensure_ascii=False, default=str))

    runtime_file = RUNTIME_DIR / "realtime_symbols.txt"
    runtime_file.write_text(",".join(symbols), encoding="utf-8")

    print(payload, flush=True)
    print({"runtime_file": str(runtime_file)}, flush=True)


if __name__ == "__main__":
    main()
