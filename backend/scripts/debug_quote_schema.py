from __future__ import annotations

import json
from typing import Any

import pandas as pd
from vnstock_data import Market


TEST_SYMBOLS = ["HPG", "MWG", "VIC", "VHM", "SHB", "FPT", "STB", "VNINDEX"]


def _to_jsonable(value: Any):
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    if isinstance(value, (str, int, float, bool)) or value is None:
        return value

    try:
        return str(value)
    except Exception:
        return None


def _dump_df(name: str, df: pd.DataFrame) -> None:
    print("=" * 100)
    print(name)
    print("=" * 100)

    if df is None:
        print("df is None")
        return

    if df.empty:
        print("df is empty")
        return

    print("columns =", list(df.columns))
    print("shape =", df.shape)

    row = df.iloc[0]
    payload = {col: _to_jsonable(row[col]) for col in df.columns}

    print("row0 =")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def main():
    market = Market()

    for symbol in TEST_SYMBOLS:
        print("\n\n")
        print(f"########## SYMBOL: {symbol} ##########")

        if symbol.upper() in {"VNINDEX", "VN30", "HNXINDEX", "UPCOMINDEX"}:
            try:
                df = market.index(symbol=symbol).quote()
                _dump_df(f"index.quote({symbol})", df)
            except Exception as exc:
                print(f"index.quote({symbol}) failed: {exc}")
        else:
            try:
                df = market.equity(symbol).quote()
                _dump_df(f"equity.quote({symbol})", df)
            except Exception as exc:
                print(f"equity.quote({symbol}) failed: {exc}")


if __name__ == "__main__":
    main()