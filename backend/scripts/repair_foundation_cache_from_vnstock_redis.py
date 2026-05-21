from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv
from psycopg2 import sql

from app.db.postgres_sync import get_postgres_connection
from app.services.stock_detail_service import _load_listing_company_meta


BACKEND_DIR = Path(__file__).resolve().parents[1]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_env() -> None:
    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)


def get_redis() -> redis.Redis:
    load_env()
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def read_json(client: redis.Redis, key: str) -> dict[str, Any]:
    raw = client.get(key)
    if not raw:
        return {}

    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except Exception:
        return None


def safe_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if value is None:
        return False

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "t"}

    return bool(value)


def clean_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def normalize_exchange(value: Any) -> str | None:
    text = clean_text(value)
    if not text:
        return None

    upper = text.upper()

    mapping = {
        "STO": "HOSE",
        "HSX": "HOSE",
        "HOSE": "HOSE",
        "STX": "HNX",
        "HNX": "HNX",
        "UPX": "UPCOM",
        "UPC": "UPCOM",
        "UPCOM": "UPCOM",
    }

    return mapping.get(upper, upper)


def _row_get(row: Any, key: str, index: int = 0) -> Any:
    if isinstance(row, dict):
        return row.get(key)

    try:
        return row[index]
    except Exception:
        return None


def get_table_columns(table: str) -> set[str]:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema='public' AND table_name=%s
                """,
                (table,),
            )

            columns: set[str] = set()

            for row in cur.fetchall():
                value = _row_get(row, "column_name", 0)
                if value:
                    columns.add(str(value))

            return columns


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

    output: list[str] = []
    seen: set[str] = set()

    for value in values:
        symbol = str(value or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        if symbol in {"SYMBOL", "TICKER", "CODE"}:
            continue
        seen.add(symbol)
        output.append(symbol)

    return output


def load_symbols_from_vnstock_listing(limit: int, source: str = "vci") -> list[str]:
    errors: list[str] = []

    sources = [source]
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
                print({
                    "stage": "vnstock_listing_loaded",
                    "source": item_source,
                    "symbols": len(symbols),
                })
                return symbols[:limit] if limit > 0 else symbols
        except Exception as exc:
            errors.append(f"vnstock_data.Listing(source={item_source!r}).all_symbols(): {repr(exc)}")

    print({"stage": "load_vnstock_listing_failed", "errors": errors})
    return []


def load_universe(
    client: redis.Redis,
    cli_symbols: str,
    universe: str,
    limit: int,
    listing_source: str,
) -> list[str]:
    raw_symbols: list[Any]

    if cli_symbols.strip():
        raw_symbols = cli_symbols.split(",")
    elif universe == "vnstock_listing":
        raw_symbols = load_symbols_from_vnstock_listing(
            limit=limit,
            source=listing_source,
        )
    else:
        payload = read_json(client, "dc:universe:all_symbols") or read_json(
            client,
            "dc:universe:realtime",
        )
        raw_symbols = payload.get("symbols") or []

    output: list[str] = []
    seen: set[str] = set()

    for raw in raw_symbols:
        symbol = str(raw or "").strip().upper()
        if not symbol or symbol in seen:
            continue

        if symbol in {
            "VNINDEX",
            "VN30",
            "HNX",
            "UPCOM",
            "HNXINDEX",
            "UPCOMINDEX",
            "VN30F1M",
            "SYMBOL",
            "TICKER",
            "CODE",
        }:
            continue

        seen.add(symbol)
        output.append(symbol)

        if limit > 0 and len(output) >= limit:
            break

    return output


def quote_for_symbol(client: redis.Redis, symbol: str) -> dict[str, Any]:
    live = read_json(client, f"dc:quote:{symbol}")
    snapshot = read_json(client, f"dc:snapshot:quote:{symbol}")
    return live or snapshot or {}


def signal_for_symbol(
    client: redis.Redis,
    symbol: str,
    mode: str,
    timeframe: str,
) -> dict[str, Any]:
    return read_json(client, f"dc:signal:{symbol}:{mode}:{timeframe}")


def normalize_signal(payload: dict[str, Any]) -> str:
    holding = safe_bool(payload.get("holding"))
    if holding:
        return "HOLD"

    signal = str(payload.get("signal") or payload.get("signal_side") or "").strip().upper()
    if signal in {"BUY", "HOLD", "SELL"}:
        return signal

    code = str(payload.get("signal_code") or "").strip().upper()
    if code.startswith("BUY"):
        return "BUY"
    if code.startswith("SELL"):
        return "SELL"

    return "HOLD"


def signal_event_time(payload: dict[str, Any]) -> str | None:
    """
    Thời điểm tín hiệu thật.
    Không dùng updated_at/snapshot_time làm last_signal_time.
    """
    for key in [
        "last_signal_time",
        "last_signal_at",
        "signal_time",
        "signal_at",
        "event_time",
        "event_at",
        "triggered_at",
        "trigger_time",
        "signal_date",
        "last_signal_date",
        "bar_time",
        "bar_date",
        "date",
        "time",
    ]:
        value = clean_text(payload.get(key))
        if value:
            return value

    return None


def signal_sync_time(payload: dict[str, Any]) -> str | None:
    return clean_text(
        payload.get("signal_snapshot_time")
        or payload.get("updated_at")
        or payload.get("snapshot_time")
    )


def delete_bad_header_rows() -> None:
    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for table in ["company_master", "screener_snapshot_latest"]:
                try:
                    cur.execute(
                        sql.SQL("DELETE FROM {} WHERE UPPER(symbol) = 'SYMBOL'").format(
                            sql.Identifier(table)
                        )
                    )
                    print({"table": table, "deleted_bad_rows": cur.rowcount})
                except Exception as exc:
                    print({"table": table, "delete_bad_rows_error": repr(exc)})
        con.commit()


def replace_company_master(symbols: list[str], meta_map: dict[str, dict[str, Any]]) -> int:
    table = "company_master"
    columns = get_table_columns(table)

    allowed = [
        "symbol",
        "company_name",
        "industry",
        "exchange",
        "updated_at",
        "created_at",
    ]
    insert_columns = [c for c in allowed if c in columns]

    if "symbol" not in insert_columns:
        print({"company_master": "skip", "reason": "missing symbol column"})
        return 0

    rows: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for symbol in symbols:
        meta = meta_map.get(symbol) or {}

        company_name = (
            clean_text(meta.get("company_name"))
            or clean_text(meta.get("organ_name"))
            or clean_text(meta.get("short_name"))
            or symbol
        )
        industry = clean_text(meta.get("industry"))
        exchange = normalize_exchange(meta.get("exchange") or meta.get("listed_exchange"))

        row = {
            "symbol": symbol,
            "company_name": company_name,
            "industry": industry,
            "exchange": exchange,
            "updated_at": now,
            "created_at": now,
        }
        rows.append({k: v for k, v in row.items() if k in insert_columns})

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                sql.SQL("DELETE FROM {} WHERE UPPER(symbol) = ANY(%s)").format(
                    sql.Identifier(table)
                ),
                ([s.upper() for s in symbols],),
            )

            if rows:
                insert_sql = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, insert_columns)),
                    sql.SQL(", ").join(sql.Placeholder(c) for c in insert_columns),
                )

                for row in rows:
                    cur.execute(insert_sql, row)

        con.commit()

    return len(rows)


def replace_screener_snapshot(
    symbols: list[str],
    meta_map: dict[str, dict[str, Any]],
    client: redis.Redis,
    *,
    mode: str,
    timeframe: str,
) -> int:
    table = "screener_snapshot_latest"
    columns = get_table_columns(table)

    allowed = [
        "symbol",
        "mode",
        "timeframe",
        "company_name",
        "industry",
        "exchange",
        "price",
        "reference_price",
        "change_value",
        "change_pct",
        "volume",
        "signal",
        "signal_code",
        "signal_side",
        "action",
        "entry_price",
        "target1",
        "target2",
        "target3",
        "target4",
        "stop_loss",
        "holding",
        "snapshot_time",
        "last_signal_time",
        "signal_snapshot_time",
        "updated_at",
        "created_at",
    ]

    insert_columns = [c for c in allowed if c in columns]

    if "symbol" not in insert_columns:
        print({"screener_snapshot_latest": "skip", "reason": "missing symbol column"})
        return 0

    rows: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    missing_signal_time = 0

    for symbol in symbols:
        meta = meta_map.get(symbol) or {}
        quote = quote_for_symbol(client, symbol)
        signal = signal_for_symbol(client, symbol, mode, timeframe)

        price = safe_float(
            quote.get("last_price")
            if quote.get("last_price") is not None
            else quote.get("price")
        )
        reference_price = safe_float(quote.get("reference_price"))
        change_value = safe_float(
            quote.get("change_value")
            if quote.get("change_value") is not None
            else quote.get("change")
        )
        change_pct = safe_float(quote.get("change_pct"))

        if change_value is None and price is not None and reference_price not in (None, 0):
            change_value = price - reference_price

        if change_pct is None and change_value is not None and reference_price not in (None, 0):
            change_pct = change_value / reference_price * 100.0

        company_name = (
            clean_text(meta.get("company_name"))
            or clean_text(meta.get("organ_name"))
            or clean_text(meta.get("short_name"))
            or symbol
        )

        industry = clean_text(meta.get("industry"))
        exchange = normalize_exchange(
            meta.get("exchange") or quote.get("exchange") or meta.get("listed_exchange")
        )

        normalized_signal = normalize_signal(signal)
        last_signal_time = signal_event_time(signal)
        signal_snapshot_time = signal_sync_time(signal)

        if signal and not last_signal_time:
            missing_signal_time += 1

        row = {
            "symbol": symbol,
            "mode": mode,
            "timeframe": timeframe,
            "company_name": company_name,
            "industry": industry,
            "exchange": exchange,
            "price": price,
            "reference_price": reference_price,
            "change_value": change_value,
            "change_pct": change_pct,
            "volume": safe_float(quote.get("volume")),
            "signal": normalized_signal,
            "signal_code": clean_text(signal.get("signal_code")),
            "signal_side": clean_text(signal.get("signal_side")),
            "action": clean_text(signal.get("action")) or "Tiếp tục theo dõi",
            "entry_price": safe_float(signal.get("entry_price")),
            "target1": safe_float(
                signal.get("target1")
                if signal.get("target1") is not None
                else signal.get("target")
            ),
            "target2": safe_float(signal.get("target2")),
            "target3": safe_float(signal.get("target3")),
            "target4": safe_float(signal.get("target4")),
            "stop_loss": safe_float(
                signal.get("stop_loss")
                if signal.get("stop_loss") is not None
                else signal.get("stoploss")
            ),
            "holding": safe_bool(signal.get("holding")),
            "snapshot_time": clean_text(quote.get("snapshot_time") or quote.get("updated_at")),
            "last_signal_time": last_signal_time,
            "signal_snapshot_time": signal_snapshot_time,
            "updated_at": now,
            "created_at": now,
        }

        rows.append({k: v for k, v in row.items() if k in insert_columns})

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            if "mode" in columns and "timeframe" in columns:
                cur.execute(
                    sql.SQL(
                        """
                        DELETE FROM {}
                        WHERE UPPER(symbol) = ANY(%s)
                          AND UPPER(COALESCE(mode, '')) = UPPER(%s)
                          AND UPPER(COALESCE(timeframe, '')) = UPPER(%s)
                        """
                    ).format(sql.Identifier(table)),
                    ([s.upper() for s in symbols], mode, timeframe),
                )
            else:
                cur.execute(
                    sql.SQL("DELETE FROM {} WHERE UPPER(symbol) = ANY(%s)").format(
                        sql.Identifier(table)
                    ),
                    ([s.upper() for s in symbols],),
                )

            if rows:
                insert_sql = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, insert_columns)),
                    sql.SQL(", ").join(sql.Placeholder(c) for c in insert_columns),
                )

                for row in rows:
                    cur.execute(insert_sql, row)

        con.commit()

    print({"stage": "signal_time_audit", "missing_signal_time": missing_signal_time})
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="")
    parser.add_argument("--universe", default="vnstock_listing", choices=["vnstock_listing", "universe_key"])
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--listing-source", default="vci", choices=["vci", "kbs", "vnd"])
    parser.add_argument("--mode", default="mid")
    parser.add_argument("--timeframe", default="D")
    args = parser.parse_args()

    client = get_redis()
    symbols = load_universe(
        client,
        args.symbols,
        args.universe,
        args.limit,
        args.listing_source,
    )

    print(
        {
            "stage": "start",
            "symbols": len(symbols),
            "universe": args.universe,
            "mode": args.mode,
            "timeframe": args.timeframe,
        }
    )

    delete_bad_header_rows()

    print({"stage": "load_vnstock_listing_meta"})
    meta_map = _load_listing_company_meta()
    meta_map = {str(k).upper(): v for k, v in meta_map.items()}

    company_count = replace_company_master(symbols, meta_map)
    print({"stage": "company_master_repaired", "rows": company_count})

    screener_count = replace_screener_snapshot(
        symbols,
        meta_map,
        client,
        mode=args.mode,
        timeframe=args.timeframe,
    )
    print({"stage": "screener_snapshot_repaired", "rows": screener_count})

    print({"ok": True, "symbols": len(symbols), "updated_at": now_iso()})


if __name__ == "__main__":
    main()