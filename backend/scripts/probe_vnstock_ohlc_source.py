from __future__ import annotations

from datetime import date, timedelta
from pprint import pprint


def try_call(label: str, fn):
    print("\n" + "=" * 80)
    print(label)
    print("=" * 80)

    try:
        df = fn()
        print("type:", type(df))
        print("shape:", getattr(df, "shape", None))
        print("columns:", list(getattr(df, "columns", [])))
        if hasattr(df, "head"):
            print(df.head(5))
            print(df.tail(3))
        else:
            pprint(df)
    except Exception as exc:
        print("ERROR:", repr(exc))


def main() -> None:
    symbol = "FPT"
    end = date.today()
    start = end - timedelta(days=120)

    start_s = start.isoformat()
    end_s = end.isoformat()

    print({"symbol": symbol, "start": start_s, "end": end_s})

    try_call(
        "vnstock_data Quote(symbol, source='vci').history(start,end,interval='1D')",
        lambda: __import__("vnstock_data").Quote(
            symbol=symbol,
            source="vci",
        ).history(
            start=start_s,
            end=end_s,
            interval="1D",
        ),
    )

    try_call(
        "vnstock_data Quote(symbol, source='vci').history(start,end)",
        lambda: __import__("vnstock_data").Quote(
            symbol=symbol,
            source="vci",
        ).history(
            start=start_s,
            end=end_s,
        ),
    )

    try_call(
        "vnstock Quote(symbol, source='VCI').history(start,end,interval='1D')",
        lambda: __import__("vnstock").Quote(
            symbol=symbol,
            source="VCI",
        ).history(
            start=start_s,
            end=end_s,
            interval="1D",
        ),
    )

    try_call(
        "vnstock Quote(symbol='FPT', source='VCI').history(start,end)",
        lambda: __import__("vnstock").Quote(
            symbol=symbol,
            source="VCI",
        ).history(
            start=start_s,
            end=end_s,
        ),
    )


if __name__ == "__main__":
    main()
