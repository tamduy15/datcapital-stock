from __future__ import annotations

import argparse
import asyncio
import json
import signal
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from vnstock_pipeline.stream import WSSClient


def safe_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


class EventProbeProcessor:
    def __init__(
        self,
        *,
        max_messages: int,
        max_per_type: int,
        output_path: Path,
        symbols: set[str],
    ):
        self.max_messages = max_messages
        self.max_per_type = max_per_type
        self.output_path = output_path
        self.symbols = symbols

        self.total = 0
        self.type_counts: Counter[str] = Counter()
        self.symbol_counts: Counter[str] = Counter()
        self.saved_per_type: Counter[str] = Counter()
        self.examples: dict[str, list[dict[str, Any]]] = defaultdict(list)

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text("", encoding="utf-8")

    async def process(self, message: dict[str, Any]) -> None:
        if not isinstance(message, dict):
            return

        self.total += 1

        event_type = str(message.get("event_type") or "<missing>").strip().lower()
        symbol = str(message.get("symbol") or "").strip().upper()

        self.type_counts[event_type] += 1
        if symbol:
            self.symbol_counts[symbol] += 1

        # Nếu truyền symbols cụ thể thì vẫn lưu event không có symbol, nhưng ưu tiên event có symbol nằm trong list.
        if self.symbols and symbol and symbol not in self.symbols:
            return

        if self.saved_per_type[event_type] < self.max_per_type:
            self.saved_per_type[event_type] += 1
            self.examples[event_type].append(message)

            with self.output_path.open("a", encoding="utf-8") as f:
                f.write("\n" + "=" * 120 + "\n")
                f.write(f"TOTAL_MESSAGE: {self.total}\n")
                f.write(f"SAVED_EXAMPLE_FOR_TYPE: {event_type} #{self.saved_per_type[event_type]}\n")
                f.write(f"SYMBOL: {symbol or '<none>'}\n")
                f.write(f"KEYS: {list(message.keys())}\n")
                f.write(safe_json(message))
                f.write("\n")

            print(
                {
                    "saved": True,
                    "total": self.total,
                    "event_type": event_type,
                    "symbol": symbol,
                    "keys": list(message.keys()),
                    "output": str(self.output_path),
                }
            )
        else:
            if self.total % 50 == 0:
                print(
                    {
                        "saved": False,
                        "total": self.total,
                        "type_counts": dict(self.type_counts),
                        "symbol_counts": dict(self.symbol_counts),
                    }
                )

        if self.total >= self.max_messages:
            print("\nReached max_messages. Summary:")
            print(
                safe_json(
                    {
                        "total": self.total,
                        "type_counts": dict(self.type_counts),
                        "symbol_counts": dict(self.symbol_counts),
                        "saved_per_type": dict(self.saved_per_type),
                        "output_path": str(self.output_path),
                    }
                )
            )
            sys.stdout.flush()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="FPT,HPG,SSI")
    parser.add_argument("--market", default="HOSE")
    parser.add_argument("--max-messages", type=int, default=300)
    parser.add_argument("--max-per-type", type=int, default=5)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--no-session-manager", action="store_true")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    symbols = {x.strip().upper() for x in args.symbols.split(",") if x.strip()}

    output_path = Path(args.output or f"../vnstock_stream_probe_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")

    processor = EventProbeProcessor(
        max_messages=args.max_messages,
        max_per_type=args.max_per_type,
        output_path=output_path,
        symbols=symbols,
    )

    client = WSSClient(
        enable_session_manager=not args.no_session_manager,
        market=args.market,
        session_check_interval=60,
    )

    client.subscribe_symbols(sorted(symbols))
    client.add_processor(processor)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    print(
        {
            "market": args.market,
            "symbols": sorted(symbols),
            "session_manager": not args.no_session_manager,
            "max_messages": args.max_messages,
            "max_per_type": args.max_per_type,
            "seconds": args.seconds,
            "output": str(output_path),
        }
    )

    async def timer():
        await asyncio.sleep(args.seconds)
        stop_event.set()

    timer_task = asyncio.create_task(timer())

    try:
        await client.connect()

        if client.enable_session_manager and client.session_manager:
            monitor_task = asyncio.create_task(client.start_session_monitoring())
            await stop_event.wait()
            monitor_task.cancel()
        else:
            wait_task = asyncio.create_task(client.wait_until_disconnected())
            done, pending = await asyncio.wait(
                {wait_task, asyncio.create_task(stop_event.wait())},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
    finally:
        timer_task.cancel()
        try:
            await client.disconnect()
        except Exception:
            pass

        print("\nFINAL SUMMARY")
        print(
            safe_json(
                {
                    "total": processor.total,
                    "type_counts": dict(processor.type_counts),
                    "symbol_counts": dict(processor.symbol_counts),
                    "saved_per_type": dict(processor.saved_per_type),
                    "output_path": str(output_path),
                }
            )
        )


if __name__ == "__main__":
    asyncio.run(main())
