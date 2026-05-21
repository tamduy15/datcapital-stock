from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv

from app.services.runtime_universe_service import (
    build_runtime_universe,
    write_runtime_universe_files,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Datcap runtime universe files")
    parser.add_argument("--screener-limit", type=int, default=1200)
    parser.add_argument("--priority-liquid-limit", type=int, default=120)
    parser.add_argument("--top-mover-limit", type=int, default=120)
    parser.add_argument("--recent-signal-limit", type=int, default=300)
    parser.add_argument("--output-dir", default="storage/runtime")
    parser.add_argument("--no-indices", action="store_true")
    parser.add_argument("--no-derivatives", action="store_true")
    args = parser.parse_args()

    load_dotenv(BACKEND_DIR / ".env")
    load_dotenv()

    universe = build_runtime_universe(
        screener_limit=args.screener_limit,
        priority_liquid_limit=args.priority_liquid_limit,
        top_mover_limit=args.top_mover_limit,
        recent_signal_limit=args.recent_signal_limit,
        include_indices=not args.no_indices,
        include_derivatives=not args.no_derivatives,
    )

    result = write_runtime_universe_files(
        universe,
        output_dir=args.output_dir,
    )

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
