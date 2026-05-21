from __future__ import annotations

import argparse
import asyncio
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from psycopg2.extras import execute_values

from app.db.postgres_sync import get_postgres_connection
from app.services.market_data.ohlc_vnstock_adapter import fetch_ohlc_history


INDEX_SYMBOLS = {
    "VNINDEX",
    "VN30",
    "HNX",
    "UPCOM",
    "HNXINDEX",
    "UPCOMINDEX",
    "VN30F1M",
}


def _safe_symbol(value: Any) -> str | None:
    symbol = str(value or "").strip().upper()

    if not symbol:
        return None

    if symbol in {"SYMBOL", "TICKER", "CODE"}:
        return None

    if symbol in INDEX_SYMBOLS:
        return None

    return symbol


def _symbols_from_dataframe(df: Any) -> list[str]:
    if df is None:
        return []

    try:
        columns = {str(c).lower(): c for c in df.columns}
    except Exception:
        return []

    symbol_column = None
    for candidate in ["symbol", "ticker", "code"]:
        if candidate in columns:
            symbol_column = columns[candidate]
            break

    if symbol_column is None:
        try:
            values = list(df)
        except Exception:
            return []
    else:
        values = df[symbol_column].tolist()

    out: list[str] = []
    seen: set[str] = set()

    for value in values:
        symbol = _safe_symbol(value)
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        out.append(symbol)

    return out


def _load_symbols_from_vnstock_listing(
    *,
    listing_source: str,
) -> list[str]:
    errors: list[str] = []

    sources = [listing_source]
    for fallback in ["vci", "kbs", "vnd"]:
        if fallback not in sources:
            sources.append(fallback)

    for item_source in sources:
        try:
            from vnstock_data import Listing

            listing = Listing(source=item_source)
            df = listing.all_symbols()
            symbols = _symbols_from_dataframe(df)

            if symbols:
                print(
                    {
                        "stage": "vnstock_listing_loaded",
                        "source": item_source,
                        "symbols": len(symbols),
                    },
                    flush=True,
                )
                return symbols
        except Exception as exc:
            errors.append(
                f"vnstock_data.Listing(source={item_source!r}).all_symbols(): {repr(exc)}"
            )

    print({"stage": "vnstock_listing_failed", "errors": errors}, flush=True)
    return []


async def _load_symbols_from_company_master(limit: int | None = None) -> list[str]:
    try:
        from app.db.repos.company_master_repo import list_company_master_symbols

        rows = await list_company_master_symbols(limit=limit)
    except Exception as exc:
        print({"stage": "company_master_symbols_failed", "error": repr(exc)}, flush=True)
        return []

    out: list[str] = []
    seen: set[str] = set()

    for value in rows:
        symbol = _safe_symbol(value)
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        out.append(symbol)

    return out


async def _load_symbols(args: argparse.Namespace) -> list[str]:
    if args.symbols:
        raw_symbols = args.symbols.split(",")
        symbols = []
        seen = set()

        for raw in raw_symbols:
            symbol = _safe_symbol(raw)
            if not symbol or symbol in seen:
                continue
            seen.add(symbol)
            symbols.append(symbol)

    elif args.universe == "vnstock_listing":
        symbols = _load_symbols_from_vnstock_listing(
            listing_source=args.listing_source,
        )

    else:
        symbols = await _load_symbols_from_company_master(limit=None)

    if args.offset > 0:
        symbols = symbols[args.offset :]

    if args.limit > 0:
        symbols = symbols[: args.limit]

    return symbols


def _get_existing_ohlc_status(
    *,
    symbol: str,
    timeframe: str,
    source: str,
) -> dict[str, Any] | None:
    query = """
        SELECT
            COUNT(*) AS rows,
            MIN(trading_date) AS first_date,
            MAX(trading_date) AS last_date,
            COUNT(volume) AS volume_rows
        FROM public.market_ohlc_bars
        WHERE UPPER(symbol) = UPPER(%s)
          AND UPPER(timeframe) = UPPER(%s)
          AND source = 'vnstock'
          AND source_provider = %s
          AND is_adjusted = FALSE
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(query, (symbol, timeframe, source))
            row = cur.fetchone()

    if not row:
        return None

    data = dict(row)
    if int(data.get("rows") or 0) <= 0:
        return None

    return data


def _should_skip_existing(
    *,
    symbol: str,
    timeframe: str,
    source: str,
    min_rows: int,
    skip_existing: bool,
) -> bool:
    if not skip_existing:
        return False

    status = _get_existing_ohlc_status(
        symbol=symbol,
        timeframe=timeframe,
        source=source,
    )

    if not status:
        return False

    rows = int(status.get("rows") or 0)
    volume_rows = int(status.get("volume_rows") or 0)

    return rows >= min_rows and volume_rows >= max(1, rows - 5)


def _incremental_start_date(
    *,
    symbol: str,
    timeframe: str,
    source: str,
    default_start: date,
    buffer_days: int,
) -> date:
    status = _get_existing_ohlc_status(
        symbol=symbol,
        timeframe=timeframe,
        source=source,
    )

    if not status or not status.get("last_date"):
        return default_start

    last_date = status["last_date"]

    if isinstance(last_date, date):
        return last_date - timedelta(days=buffer_days)

    try:
        return date.fromisoformat(str(last_date)) - timedelta(days=buffer_days)
    except Exception:
        return default_start


def _upsert_ohlc_rows(rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0

    query = """
        INSERT INTO public.market_ohlc_bars (
            symbol,
            timeframe,
            trading_date,
            trading_time,
            open,
            high,
            low,
            close,
            volume,
            value,
            source,
            source_provider,
            is_adjusted,
            is_final
        )
        VALUES %s
        ON CONFLICT (symbol, timeframe, trading_date, source, is_adjusted)
        DO UPDATE SET
            trading_time = EXCLUDED.trading_time,
            open = EXCLUDED.open,
            high = EXCLUDED.high,
            low = EXCLUDED.low,
            close = EXCLUDED.close,
            volume = EXCLUDED.volume,
            value = EXCLUDED.value,
            source_provider = EXCLUDED.source_provider,
            is_final = EXCLUDED.is_final,
            updated_at = now()
    """

    values = [
        (
            row.get("symbol"),
            row.get("timeframe"),
            row.get("trading_date"),
            row.get("trading_time"),
            row.get("open"),
            row.get("high"),
            row.get("low"),
            row.get("close"),
            row.get("volume"),
            row.get("value"),
            row.get("source"),
            row.get("source_provider"),
            row.get("is_adjusted"),
            row.get("is_final"),
        )
        for row in rows
    ]

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            execute_values(cur, query, values, page_size=1000)
        con.commit()

    return len(rows)


def _update_sync_state(
    *,
    symbol: str,
    timeframe: str,
    source: str,
    first_date: Any,
    last_date: Any,
    rows_count: int,
    full: bool,
    error: str | None = None,
) -> None:
    query = """
        INSERT INTO public.market_ohlc_sync_state (
            symbol,
            timeframe,
            source,
            is_adjusted,
            first_trading_date,
            last_trading_date,
            rows_count,
            last_full_sync_at,
            last_incremental_sync_at,
            last_error,
            updated_at
        )
        VALUES (
            %(symbol)s,
            %(timeframe)s,
            'vnstock',
            FALSE,
            %(first_date)s,
            %(last_date)s,
            %(rows_count)s,
            CASE WHEN %(full)s THEN now() ELSE NULL END,
            CASE WHEN %(full)s THEN NULL ELSE now() END,
            %(error)s,
            now()
        )
        ON CONFLICT (symbol, timeframe, source, is_adjusted)
        DO UPDATE SET
            first_trading_date = COALESCE(EXCLUDED.first_trading_date, market_ohlc_sync_state.first_trading_date),
            last_trading_date = COALESCE(EXCLUDED.last_trading_date, market_ohlc_sync_state.last_trading_date),
            rows_count = EXCLUDED.rows_count,
            last_full_sync_at = CASE
                WHEN %(full)s THEN now()
                ELSE market_ohlc_sync_state.last_full_sync_at
            END,
            last_incremental_sync_at = CASE
                WHEN %(full)s THEN market_ohlc_sync_state.last_incremental_sync_at
                ELSE now()
            END,
            last_error = EXCLUDED.last_error,
            updated_at = now()
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                query,
                {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "first_date": first_date,
                    "last_date": last_date,
                    "rows_count": rows_count,
                    "full": full,
                    "error": error,
                },
            )
        con.commit()


def _sync_one_symbol(
    *,
    symbol: str,
    timeframe: str,
    source: str,
    start: date,
    end: date,
    incremental: bool,
    buffer_days: int,
) -> dict[str, Any]:
    effective_start = (
        _incremental_start_date(
            symbol=symbol,
            timeframe=timeframe,
            source=source,
            default_start=start,
            buffer_days=buffer_days,
        )
        if incremental
        else start
    )

    df = fetch_ohlc_history(
        symbol=symbol,
        start=effective_start,
        end=end,
        timeframe=timeframe,
        source=source,
    )

    rows = df.to_dict("records")
    count = _upsert_ohlc_rows(rows)

    first_date = df["trading_date"].min() if not df.empty else None
    last_date = df["trading_date"].max() if not df.empty else None

    _update_sync_state(
        symbol=symbol,
        timeframe=timeframe,
        source=source,
        first_date=first_date,
        last_date=last_date,
        rows_count=count,
        full=not incremental,
        error=None,
    )

    return {
        "rows": count,
        "first_date": str(first_date),
        "last_date": str(last_date),
        "effective_start": effective_start.isoformat(),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument("--symbols", default="")
    parser.add_argument(
        "--universe",
        default="symbols",
        choices=["symbols", "vnstock_listing", "company_master"],
    )
    parser.add_argument("--listing-source", default="vci", choices=["vci", "kbs", "vnd"])

    parser.add_argument("--timeframe", default="D", choices=["D", "W", "M"])
    parser.add_argument("--source", default="vci", choices=["vci", "kbs", "vnd"])

    parser.add_argument("--years", type=int, default=5)
    parser.add_argument("--start", default="")
    parser.add_argument("--end", default="")

    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)

    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument("--min-rows", type=int, default=1000)

    parser.add_argument("--incremental", action="store_true")
    parser.add_argument("--buffer-days", type=int, default=10)

    parser.add_argument("--sleep", type=float, default=0.0)
    parser.add_argument("--max-errors", type=int, default=100000)

    args = parser.parse_args()

    end = date.fromisoformat(args.end) if args.end else date.today()
    start = (
        date.fromisoformat(args.start)
        if args.start
        else end - timedelta(days=365 * args.years + 30)
    )

    symbols = await _load_symbols(args)

    print(
        {
            "stage": "sync_start",
            "symbols": len(symbols),
            "universe": args.universe,
            "offset": args.offset,
            "limit": args.limit,
            "timeframe": args.timeframe,
            "source": args.source,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "skip_existing": args.skip_existing,
            "incremental": args.incremental,
        },
        flush=True,
    )

    written_symbols = 0
    skipped_symbols = 0
    failed_symbols = 0
    total_rows = 0

    for index, symbol in enumerate(symbols, start=1):
        if _should_skip_existing(
            symbol=symbol,
            timeframe=args.timeframe,
            source=args.source,
            min_rows=args.min_rows,
            skip_existing=args.skip_existing,
        ):
            skipped_symbols += 1
            print(
                {
                    "stage": "sync_symbol_skipped",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "reason": "existing_enough_rows",
                },
                flush=True,
            )
            continue

        print(
            {
                "stage": "sync_symbol_start",
                "index": index,
                "total": len(symbols),
                "symbol": symbol,
                "timeframe": args.timeframe,
            },
            flush=True,
        )

        try:
            result = _sync_one_symbol(
                symbol=symbol,
                timeframe=args.timeframe,
                source=args.source,
                start=start,
                end=end,
                incremental=args.incremental,
                buffer_days=args.buffer_days,
            )

            written_symbols += 1
            total_rows += int(result.get("rows") or 0)

            print(
                {
                    "stage": "sync_symbol_done",
                    "symbol": symbol,
                    **result,
                },
                flush=True,
            )
        except Exception as exc:
            failed_symbols += 1

            _update_sync_state(
                symbol=symbol,
                timeframe=args.timeframe,
                source=args.source,
                first_date=None,
                last_date=None,
                rows_count=0,
                full=not args.incremental,
                error=repr(exc),
            )

            print(
                {
                    "stage": "sync_symbol_failed",
                    "index": index,
                    "total": len(symbols),
                    "symbol": symbol,
                    "error": repr(exc),
                },
                flush=True,
            )

            if failed_symbols >= args.max_errors:
                print(
                    {
                        "stage": "sync_abort",
                        "reason": "max_errors_reached",
                        "failed_symbols": failed_symbols,
                    },
                    flush=True,
                )
                break

        if args.sleep > 0:
            time.sleep(args.sleep)

    print(
        {
            "stage": "sync_done",
            "symbols": len(symbols),
            "written_symbols": written_symbols,
            "skipped_symbols": skipped_symbols,
            "failed_symbols": failed_symbols,
            "total_rows": total_rows,
        },
        flush=True,
    )


if __name__ == "__main__":
    asyncio.run(main())
