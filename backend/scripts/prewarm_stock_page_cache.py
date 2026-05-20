from __future__ import annotations

import argparse
import json
from typing import Any

from app.core.redis_client import redis_get_json
from app.services.stock_analysis_service import build_signal_narrative
from app.services.stock_chart_cache_service import set_cached_stock_chart
from app.services.stock_chart_service import get_stock_chart_payload
from app.services.stock_detail_cache_service import set_cached_stock_detail
from app.services.stock_detail_service import get_stock_detail_payload


def _symbols_from_universe(limit: int = 100) -> list[str]:
    payload = redis_get_json("dc:universe:realtime")
    if not isinstance(payload, dict):
        return []

    symbols = payload.get("symbols") or []
    out: list[str] = []
    seen: set[str] = set()

    for raw in symbols:
        symbol = str(raw or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        if symbol in {"VNINDEX", "VN30", "HNX", "UPCOM", "VN30F1M"}:
            continue
        seen.add(symbol)
        out.append(symbol)
        if len(out) >= limit:
            break

    return out


def _parse_symbols(value: str, limit: int) -> list[str]:
    if value.strip():
        raw_symbols = value.split(",")
        symbols = []
        seen = set()
        for raw in raw_symbols:
            symbol = raw.strip().upper()
            if symbol and symbol not in seen:
                seen.add(symbol)
                symbols.append(symbol)
        return symbols

    return _symbols_from_universe(limit=limit)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--timeframes", default="D")
    parser.add_argument("--detail-ttl", type=int, default=300)
    parser.add_argument("--chart-ttl", type=int, default=300)
    args = parser.parse_args()

    symbols = _parse_symbols(args.symbols, limit=args.limit)
    timeframes = [x.strip().upper() for x in args.timeframes.split(",") if x.strip()]

    result: dict[str, Any] = {
        "symbols": len(symbols),
        "detail_ok": 0,
        "chart_ok": 0,
        "analysis_ok": 0,
        "errors": [],
    }

    for symbol in symbols:
        try:
            detail = get_stock_detail_payload(symbol)
            if isinstance(detail, dict) and detail:
                set_cached_stock_detail(symbol, detail, ttl_seconds=args.detail_ttl)
                result["detail_ok"] += 1
        except Exception as exc:
            result["errors"].append({"symbol": symbol, "stage": "detail", "error": repr(exc)})

        for timeframe in timeframes:
            try:
                chart = get_stock_chart_payload(symbol=symbol, mode=args.mode, timeframe=timeframe)
                if isinstance(chart, dict) and chart:
                    set_cached_stock_chart(
                        symbol,
                        args.mode,
                        timeframe,
                        chart,
                        ttl_seconds=args.chart_ttl,
                    )
                    result["chart_ok"] += 1
            except Exception as exc:
                result["errors"].append(
                    {"symbol": symbol, "stage": f"chart:{timeframe}", "error": repr(exc)}
                )

        try:
            # Route analysis hiện đã cache trong API; prewarm này chủ yếu buộc build trước.
            build_signal_narrative(symbol=symbol, mode=args.mode, timeframe="D")
            result["analysis_ok"] += 1
        except Exception as exc:
            result["errors"].append({"symbol": symbol, "stage": "analysis", "error": repr(exc)})

        print({"prewarmed": symbol}, flush=True)

    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
