from __future__ import annotations

import argparse
import asyncio
import json
import signal
import sys
from typing import Any

from vnstock_pipeline.stream import WSSClient


class ProbeProcessor:
    def __init__(self, max_messages: int = 20):
        self.max_messages = max_messages
        self.count = 0

    async def process(self, message: dict[str, Any]) -> None:
        self.count += 1

        print("\n" + "=" * 100)
        print("MESSAGE", self.count)
        print("message keys:", list(message.keys()) if isinstance(message, dict) else type(message))

        event_type = message.get("event_type") if isinstance(message, dict) else None
        raw_data = message.get("raw_data") if isinstance(message, dict) else None

        print("event_type:", event_type)
        print("raw_data type:", type(raw_data))

        try:
            print(json.dumps(message, ensure_ascii=False, indent=2, default=str)[:12000])
        except Exception as exc:
            print("json dump failed:", exc)
            print(message)

        sys.stdout.flush()

        if self.count >= self.max_messages:
            print(f"\nReached max_messages={self.max_messages}. Stop with CTRL+C if client keeps running.")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="FPT,HPG,SSI")
    parser.add_argument("--market", default="HOSE")
    parser.add_argument("--max-messages", type=int, default=10)
    parser.add_argument("--no-session-manager", action="store_true")
    args = parser.parse_args()

    symbols = [
        x.strip().upper()
        for x in args.symbols.split(",")
        if x.strip()
    ]

    client = WSSClient(
        enable_session_manager=not args.no_session_manager,
        market=args.market,
        session_check_interval=60,
    )

    client.subscribe_symbols(symbols)
    client.add_processor(ProbeProcessor(max_messages=args.max_messages))

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    print({
        "market": args.market,
        "symbols": symbols,
        "session_manager": not args.no_session_manager,
        "max_messages": args.max_messages,
    })

    try:
        await client.connect()

        if client.enable_session_manager and client.session_manager:
            monitor_task = asyncio.create_task(client.start_session_monitoring())
            await stop_event.wait()
            monitor_task.cancel()
        else:
            await client.wait_until_disconnected()
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(main())
