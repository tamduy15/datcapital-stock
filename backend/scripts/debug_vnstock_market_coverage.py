from __future__ import annotations

import inspect
from datetime import date

from vnstock_data import Market, Reference


def show_df(label, df):
    print(f"\n===== {label} =====")
    if df is None:
        print("None")
        return

    print(type(df), getattr(df, "shape", None))
    try:
        print("columns:", list(df.columns))
        print(df.head(3).to_string())
        print("...")
        print(df.tail(3).to_string())
    except Exception as exc:
        print("print error:", repr(exc))


def try_call(label, fn):
    try:
        data = fn()
        show_df(label, data)
        return data
    except Exception as exc:
        print(f"\n===== {label} ERROR =====")
        print(repr(exc))
        return None


def main():
    mkt = Market()

    start_long = f"{date.today().year - 10}-01-01"
    start_short = f"{date.today().year - 2}-01-01"

    print("Market:", mkt)
    print("Market methods:", [x for x in dir(mkt) if not x.startswith("_")])

    print("\n--- Reference futures introspection ---")
    try:
        ref = Reference()
        fut = ref.futures()
        print("ref.futures():", fut)
        print("methods:", [x for x in dir(fut) if not x.startswith("_")])
        for name in ["list", "all", "symbols", "active", "current"]:
            method = getattr(fut, name, None)
            if callable(method):
                try:
                    print("method", name, inspect.signature(method))
                except Exception:
                    print("method", name, "<no signature>")
                try_call(f"Reference.futures().{name}()", method)
    except Exception as exc:
        print("Reference futures error:", repr(exc))

    print("\n--- Index OHLCV ---")
    for sym in ["VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"]:
        try_call(
            f"index {sym} D long",
            lambda sym=sym: mkt.index(sym).ohlcv(start=start_long, interval="1D"),
        )
        try_call(
            f"index {sym} W long",
            lambda sym=sym: mkt.index(sym).ohlcv(start=start_long, interval="1W"),
        )

    print("\n--- Futures OHLCV candidates ---")
    candidates = [
        "VN30F1M",
        "VN30F2M",
        "VN30F2501",
        "VN30F2502",
        "VN30F2503",
        "VN30F2504",
        "VN30F2505",
        "VN30F2506",
        "VN30F2507",
        "VN30F2508",
        "VN30F2509",
        "VN30F2510",
        "VN30F2511",
        "VN30F2512",
        "41I1G2000",
    ]

    for sym in candidates:
        try_call(
            f"futures {sym} D short",
            lambda sym=sym: mkt.futures(sym).ohlcv(start=start_short, interval="1D"),
        )

    print("\n--- Futures object introspection ---")
    for sym in ["VN30F1M", "VN30F2506", "41I1G2000"]:
        try:
            obj = mkt.futures(sym)
            print(f"\n{sym} object:", obj)
            print("methods:", [x for x in dir(obj) if not x.startswith("_")])
            for method_name in ["summary", "quote", "trades", "ohlcv"]:
                method = getattr(obj, method_name, None)
                if callable(method):
                    try:
                        print(sym, method_name, inspect.signature(method))
                    except Exception:
                        print(sym, method_name, "<no signature>")
        except Exception as exc:
            print(f"{sym} object error:", repr(exc))


if __name__ == "__main__":
    main()
