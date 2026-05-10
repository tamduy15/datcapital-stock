from __future__ import annotations

import asyncio
import logging
import signal
import sys
from pathlib import Path

from vnstock_pipeline.stream import WSSClient
from vnstock_pipeline.stream.utils.market_hours import trading_hours

from app.services.realtime_stream_db_processor import AppDBProcessor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("market_data.log"),
    ],
)
logger = logging.getLogger("datcapital.realtime_stream")

client = None
shutdown_event = None


async def shutdown():
    logger.info("Shutting down...")
    if shutdown_event:
        shutdown_event.set()


async def cleanup():
    global client
    if client:
        try:
            await client.disconnect()
            logger.info("Client disconnected")
        except Exception as exc:
            logger.warning(f"Cleanup disconnect failed: {exc}")


async def main():
    global client, shutdown_event

    Path("data/realtime").mkdir(parents=True, exist_ok=True)
    shutdown_event = asyncio.Event()

    market_status = trading_hours(market="HOSE", enable_log=True)
    logger.info(f"Current market status: {market_status}")

    # Test toi thieu, chi 3 ma de xac minh socket co song hay khong
    hose_symbols = ["HPG", "FPT", "MWG"]

    print(
        {
            "hose_count": len(hose_symbols),
            "hose_sample": hose_symbols,
        }
    )

    client = WSSClient(
        enable_session_manager=True,
        market="HOSE",
        session_check_interval=60,
    )

    client.subscribe_symbols(hose_symbols)
    logger.info(f"Subscribed equity universe: {len(hose_symbols)} symbols")

    client.add_processor(AppDBProcessor())

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: asyncio.create_task(shutdown()))
        except NotImplementedError:
            pass

    try:
        logger.info("Starting DatCapital realtime stream...")
        await client.connect()

        if client.enable_session_manager and client.session_manager:
            await client.start_session_monitoring()
        else:
            await client.wait_until_disconnected()

        if not shutdown_event.is_set():
            await shutdown_event.wait()

    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as exc:
        logger.exception(f"Realtime stream crashed: {exc}")
    finally:
        await cleanup()
        logger.info("Finished")


if __name__ == "__main__":
    asyncio.run(main())