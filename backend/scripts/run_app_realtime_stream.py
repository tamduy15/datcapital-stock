from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
import sys
from pathlib import Path
from typing import Any

# Cho phép chạy file từ cả repo root hoặc backend mà không lỗi import app.*
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from vnstock_pipeline.stream import WSSClient
from vnstock_pipeline.stream.utils.market_hours import trading_hours

from app.db.postgres_sync import get_postgres_connection
from app.services.realtime_stream_db_processor import AppDBProcessor


LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("market_data.log"),
    ],
)

logger = logging.getLogger("datcapital.realtime_stream")

client: WSSClient | None = None
shutdown_event: asyncio.Event | None = None


def configure_runtime_logging(verbose: bool = False) -> None:
    """
    Giảm log rác từ vnstock_pipeline/WSSClient.

    Mặc định:
      - Ẩn handshake/raw socket message/reconnect spam.
      - Giữ log chính của datcapital.realtime_stream.
      - AppDBProcessor vẫn tự in stats/stock/index theo env REALTIME_PROCESSOR_LOG.

    Khi cần debug sâu:
      python scripts/run_app_realtime_stream.py ... --verbose
    """
    noisy_level = logging.INFO if verbose else logging.CRITICAL

    for logger_name in [
        "WSSClient",
        "vnstock_pipeline",
        "vnstock_pipeline.stream",
        "vnstock_pipeline.stream.client",
        "vnstock_pipeline.stream.sources.vps",
        "vnstock_pipeline.stream.utils.session_manager",
        "vnstock_pipeline.stream.utils.market_hours",
        "websockets",
        "websockets.client",
        "websockets.server",
    ]:
        logging.getLogger(logger_name).setLevel(noisy_level)

    logging.getLogger("datcapital.realtime_stream").setLevel(logging.INFO)


def _normalize_symbol(value: Any) -> str | None:
    symbol = str(value or "").strip().upper()
    return symbol or None


def _parse_symbols(value: str | None) -> list[str]:
    if not value:
        return []

    output: list[str] = []
    seen: set[str] = set()

    for raw in value.split(","):
        symbol = _normalize_symbol(raw)
        if not symbol or symbol in seen:
            continue

        seen.add(symbol)
        output.append(symbol)

    return output


def _dedupe_symbols(symbols: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    for raw in symbols:
        symbol = _normalize_symbol(raw)
        if not symbol or symbol in seen:
            continue

        seen.add(symbol)
        output.append(symbol)

    return output


def _fetch_watchlist_symbols() -> list[str]:
    """
    Lấy symbols từ watchlist nếu có DB.

    Không fail toàn runner nếu DB chưa có bảng hoặc schema khác.
    """
    sql = """
        SELECT DISTINCT wi.symbol
        FROM watchlist_items wi
        JOIN watchlist_lists wl
          ON wl.id = wi.list_id
        WHERE wi.symbol IS NOT NULL
          AND TRIM(wi.symbol) <> ''
        ORDER BY wi.symbol
    """

    try:
        with get_postgres_connection() as con:
            with con.cursor() as cur:
                cur.execute(sql)
                rows = cur.fetchall()
    except Exception as exc:
        logger.warning("Cannot fetch watchlist symbols: %s", exc)
        return []

    return _dedupe_symbols([str(row.get("symbol") or "") for row in rows])


def _fetch_holding_symbols() -> list[str]:
    """
    Lấy các mã đang holding từ signal_snapshot_latest nếu có.
    """
    sql = """
        SELECT DISTINCT symbol
        FROM signal_snapshot_latest
        WHERE holding = TRUE
          AND symbol IS NOT NULL
          AND TRIM(symbol) <> ''
        ORDER BY symbol
    """

    try:
        with get_postgres_connection() as con:
            with con.cursor() as cur:
                cur.execute(sql)
                rows = cur.fetchall()
    except Exception as exc:
        logger.warning("Cannot fetch holding symbols: %s", exc)
        return []

    return _dedupe_symbols([str(row.get("symbol") or "") for row in rows])


def _fetch_hot_symbols(limit: int) -> list[str]:
    """
    Lấy mã thanh khoản cao từ screener_snapshot_latest.

    Đây là fallback để stream có universe nếu không truyền --symbols.
    """
    if limit <= 0:
        return []

    sql = """
        SELECT symbol
        FROM (
            SELECT
                symbol,
                MAX(COALESCE(volume, 0)) AS max_volume
            FROM screener_snapshot_latest
            WHERE symbol IS NOT NULL
              AND TRIM(symbol) <> ''
              AND (
                exchange IS NULL
                OR UPPER(exchange) IN ('HOSE', 'HSX')
              )
            GROUP BY symbol
        ) ranked
        ORDER BY max_volume DESC, symbol ASC
        LIMIT %(limit)s
    """

    try:
        with get_postgres_connection() as con:
            with con.cursor() as cur:
                cur.execute(sql, {"limit": limit})
                rows = cur.fetchall()
    except Exception as exc:
        logger.warning("Cannot fetch hot symbols: %s", exc)
        return []

    return _dedupe_symbols([str(row.get("symbol") or "") for row in rows])


def _fetch_futures_symbols() -> list[str]:
    """
    Theo file mẫu Vnstock:
      Listing().symbols_by_group("FU_INDEX")

    Tạm dùng vnstock Listing đúng theo mẫu để lấy mã phái sinh thực.
    Mặc định runner KHÔNG bật futures, chỉ bật khi truyền --include-futures.
    """
    try:
        from vnstock import Listing

        raw = Listing().symbols_by_group("FU_INDEX")
        if hasattr(raw, "to_list"):
            return _dedupe_symbols([str(x) for x in raw.to_list()])

        if hasattr(raw, "tolist"):
            return _dedupe_symbols([str(x) for x in raw.tolist()])

        return _dedupe_symbols([str(x) for x in list(raw)])
    except Exception as exc:
        logger.warning("Cannot fetch FU_INDEX futures symbols: %s", exc)
        return []


def _build_universe(
    *,
    manual_symbols: list[str],
    include_watchlist: bool,
    include_holding: bool,
    include_futures: bool,
    hot_limit: int,
    max_symbols: int,
) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()

    def add_many(symbols: list[str]) -> None:
        nonlocal ordered, seen

        for raw in symbols:
            symbol = _normalize_symbol(raw)
            if not symbol or symbol in seen:
                continue

            seen.add(symbol)
            ordered.append(symbol)

            if max_symbols > 0 and len(ordered) >= max_symbols:
                return

    add_many(manual_symbols)

    if max_symbols <= 0 or len(ordered) < max_symbols:
        if include_watchlist:
            add_many(_fetch_watchlist_symbols())

    if max_symbols <= 0 or len(ordered) < max_symbols:
        if include_holding:
            add_many(_fetch_holding_symbols())

    if max_symbols <= 0 or len(ordered) < max_symbols:
        remaining = hot_limit
        if max_symbols > 0:
            remaining = max(max_symbols - len(ordered), 0)

        if remaining > 0:
            add_many(_fetch_hot_symbols(remaining))

    if include_futures and (max_symbols <= 0 or len(ordered) < max_symbols):
        add_many(_fetch_futures_symbols())

    return ordered


async def shutdown() -> None:
    logger.info("Shutting down...")

    if shutdown_event:
        shutdown_event.set()


async def cleanup() -> None:
    global client

    if client:
        try:
            await client.disconnect()
            logger.info("Client disconnected")
        except Exception as exc:
            logger.warning("Cleanup disconnect failed: %s", exc)


async def main() -> None:
    global client, shutdown_event

    parser = argparse.ArgumentParser(
        description="DatCapital production-safe Vnstock Pipeline realtime stream runner"
    )

    parser.add_argument("--market", default="HOSE")
    parser.add_argument("--symbols", default="")
    parser.add_argument("--hot-limit", type=int, default=80)
    parser.add_argument("--max-symbols", type=int, default=80)

    parser.add_argument("--disable-watchlist", action="store_true")
    parser.add_argument("--disable-holding", action="store_true")
    parser.add_argument("--include-futures", action="store_true")

    parser.add_argument("--session-check-interval", type=int, default=60)
    parser.add_argument("--verbose", action="store_true")

    args = parser.parse_args()
    configure_runtime_logging(verbose=args.verbose)

    shutdown_event = asyncio.Event()

    market_status = trading_hours(market=args.market, enable_log=True)
    logger.info("Current market status: %s", market_status)

    manual_symbols = _parse_symbols(args.symbols)

    subscribed_symbols = _build_universe(
        manual_symbols=manual_symbols,
        include_watchlist=not args.disable_watchlist,
        include_holding=not args.disable_holding,
        include_futures=args.include_futures,
        hot_limit=args.hot_limit,
        max_symbols=args.max_symbols,
    )

    if not subscribed_symbols:
        raise RuntimeError(
            "No symbols to subscribe. Pass --symbols FPT,HPG or check DB universe."
        )

    logger.info(
        "Realtime subscribe universe: count=%s sample=%s",
        len(subscribed_symbols),
        subscribed_symbols[:30],
    )

    print(
        {
            "market": args.market,
            "symbol_count": len(subscribed_symbols),
            "symbol_sample": subscribed_symbols[:30],
            "include_futures": args.include_futures,
            "stream_index_to_main": os.getenv("STREAM_INDEX_TO_MAIN", "0"),
        },
        flush=True,
    )

    # Theo file mẫu Vnstock:
    #   WSSClient(enable_session_manager=True, market="HOSE", session_check_interval=60)
    client = WSSClient(
        enable_session_manager=True,
        market=args.market,
        session_check_interval=args.session_check_interval,
    )

    # Một client duy nhất, subscribe toàn bộ universe.
    client.subscribe_symbols(subscribed_symbols)

    # Production: không ConsoleProcessor/CSVProcessor/DuckDBProcessor.
    # Datcap dùng custom processor ghi Redis/Postgres.
    client.add_processor(AppDBProcessor())

    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: asyncio.create_task(shutdown()))
        except NotImplementedError:
            pass

    try:
        logger.info("Starting DatCapital Vnstock WSS stream...")
        await client.connect()

        if client.enable_session_manager and client.session_manager:
            logger.info("Starting session manager monitoring...")
            monitor_task = asyncio.create_task(client.start_session_monitoring())
            await shutdown_event.wait()
            monitor_task.cancel()
        else:
            logger.info("Running without session manager...")
            await client.wait_until_disconnected()

    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as exc:
        logger.exception("Realtime stream crashed: %s", exc)
    finally:
        await cleanup()
        logger.info("Finished")


if __name__ == "__main__":
    asyncio.run(main())