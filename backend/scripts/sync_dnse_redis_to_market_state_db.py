from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime
from typing import Any

import redis

from app.db.postgres_sync import get_postgres_connection


INDEX_SYMBOLS = {"VNINDEX", "VN30", "HNX", "UPCOM", "HNXINDEX", "UPINDEX", "UPCOMINDEX"}


def safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except Exception:
        return None
    if number != number:
        return None
    return number


def safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value))
    except Exception:
        return None


def safe_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None

def is_dnse_live_payload(payload: dict[str, Any]) -> bool:
    source = str(payload.get("source") or "")

    # quote_is_live dùng cho GIÁ khớp/last price.
    # Orderbook live không có nghĩa là last_price cũng live.
    return source.startswith("dnse_trade")


def is_snapshot_payload(payload: dict[str, Any]) -> bool:
    source = str(payload.get("source") or "")
    return source.startswith("vnstock_") or source in {"market_ohlc_bars_latest", "screener_snapshot_latest"}


def normalize_stock_price(value: Any, *, source: str | None = None) -> float | None:
    number = safe_float(value)

    if number is None:
        return None

    # Với snapshot intraday, price=0 thường là không có giá khớp hợp lệ,
    # không phải cổ phiếu giảm 100%.
    if number <= 0:
        return None

    return number

def norm_symbol(value: Any) -> str | None:
    text = safe_text(value)
    return text.upper() if text else None


def norm_index_symbol(symbol: str) -> str:
    upper = symbol.upper()
    if upper in {"HNXINDEX"}:
        return "HNX"
    if upper in {"UPINDEX", "UPCOMINDEX"}:
        return "UPCOM"
    return upper


def norm_exchange(value: Any) -> str | None:
    text = safe_text(value)
    if not text:
        return None

    upper = text.upper()
    if upper in {"HOSE", "HSX", "STO"}:
        return "HOSE"
    if upper in {"HNX", "STX"}:
        return "HNX"
    if upper in {"UPCOM", "UPC", "UPX"}:
        return "UPCOM"
    return upper


def normalize_index_value(value: Any) -> float | None:
    number = safe_float(value)
    if number is None:
        return None

    # DNSE grossTradeAmount của index thường là tỷ đồng.
    # DB/UI đang dùng VND cho money_flow/value.
    if 0 < abs(number) < 1_000_000_000:
        return number * 1_000_000_000

    return number


def parse_json(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def get_redis() -> redis.Redis:
    return redis.from_url(
        os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
        decode_responses=True,
    )


def compute_change(
    *,
    price: float | None,
    reference_price: float | None,
    change_value: Any,
    change_pct: Any,
) -> tuple[float | None, float | None]:
    existing_change = safe_float(change_value)
    existing_pct = safe_float(change_pct)

    if existing_change is not None or existing_pct is not None:
        return existing_change, existing_pct

    if price is not None and reference_price not in (None, 0):
        change = price - reference_price
        return change, change / reference_price * 100

    return None, None


def upsert_index(cur, payload: dict[str, Any]) -> bool:
    symbol = norm_symbol(payload.get("symbol") or payload.get("indexName"))
    if not symbol:
        return False

    symbol = norm_index_symbol(symbol)
    if symbol not in {"VNINDEX", "VN30", "HNX", "UPCOM"}:
        return False

    last_price = safe_float(payload.get("last_price") or payload.get("price"))
    reference_price = safe_float(payload.get("reference_price") or payload.get("priorValueIndexes"))
    change_value, change_pct = compute_change(
        price=last_price,
        reference_price=reference_price,
        change_value=payload.get("change_value") if payload.get("change_value") is not None else payload.get("change"),
        change_pct=payload.get("change_pct"),
    )

    cur.execute(
        """
        INSERT INTO market_index_latest (
            symbol,
            name,
            last_price,
            reference_price,
            open,
            high,
            low,
            change_value,
            change_pct,
            volume,
            value,
            advancers,
            decliners,
            unchanged,
            ceiling,
            floor,
            source,
            is_live,
            snapshot_time,
            updated_at
        )
        VALUES (
            %(symbol)s,
            %(name)s,
            %(last_price)s,
            %(reference_price)s,
            %(open)s,
            %(high)s,
            %(low)s,
            %(change_value)s,
            %(change_pct)s,
            %(volume)s,
            %(value)s,
            %(advancers)s,
            %(decliners)s,
            %(unchanged)s,
            %(ceiling)s,
            %(floor)s,
            %(source)s,
            true,
            %(snapshot_time)s,
            now()
        )
        ON CONFLICT (symbol)
        DO UPDATE SET
            name = COALESCE(EXCLUDED.name, market_index_latest.name),
            last_price = COALESCE(EXCLUDED.last_price, market_index_latest.last_price),
            reference_price = COALESCE(EXCLUDED.reference_price, market_index_latest.reference_price),
            open = COALESCE(EXCLUDED.open, market_index_latest.open),
            high = COALESCE(EXCLUDED.high, market_index_latest.high),
            low = COALESCE(EXCLUDED.low, market_index_latest.low),
            change_value = COALESCE(EXCLUDED.change_value, market_index_latest.change_value),
            change_pct = COALESCE(EXCLUDED.change_pct, market_index_latest.change_pct),
            volume = COALESCE(EXCLUDED.volume, market_index_latest.volume),
            value = COALESCE(EXCLUDED.value, market_index_latest.value),
            advancers = COALESCE(EXCLUDED.advancers, market_index_latest.advancers),
            decliners = COALESCE(EXCLUDED.decliners, market_index_latest.decliners),
            unchanged = COALESCE(EXCLUDED.unchanged, market_index_latest.unchanged),
            ceiling = COALESCE(EXCLUDED.ceiling, market_index_latest.ceiling),
            floor = COALESCE(EXCLUDED.floor, market_index_latest.floor),
            source = COALESCE(EXCLUDED.source, market_index_latest.source),
            is_live = true,
            snapshot_time = COALESCE(EXCLUDED.snapshot_time, market_index_latest.snapshot_time),
            updated_at = now()
        """,
        {
            "symbol": symbol,
            "name": payload.get("name") or symbol,
            "last_price": last_price,
            "reference_price": reference_price,
            "open": safe_float(payload.get("open")),
            "high": safe_float(payload.get("high")),
            "low": safe_float(payload.get("low")),
            "change_value": change_value,
            "change_pct": change_pct,
            "volume": safe_float(payload.get("volume")),
            "value": normalize_index_value(payload.get("value")),
            "advancers": safe_int(payload.get("advancers") if payload.get("advancers") is not None else payload.get("advances")),
            "decliners": safe_int(payload.get("decliners") if payload.get("decliners") is not None else payload.get("declines")),
            "unchanged": safe_int(payload.get("unchanged")),
            "ceiling": safe_int(payload.get("ceiling") if payload.get("ceiling") is not None else payload.get("ceilings")),
            "floor": safe_int(payload.get("floor") if payload.get("floor") is not None else payload.get("floors")),
            "source": payload.get("source") or "dnse_redis_index",
            "snapshot_time": payload.get("snapshot_time"),
        },
    )
    


    return True


def upsert_quote(cur, payload: dict[str, Any]) -> bool:
    symbol = norm_symbol(payload.get("symbol"))
    if not symbol:
        return False

    if symbol in INDEX_SYMBOLS:
        return False

    quote_source = (
        payload.get("source")
        or payload.get("source_orderbook")
        or payload.get("source_security")
        or "dnse_redis_quote"
    )

    price = normalize_stock_price(
        payload.get("last_price") if payload.get("last_price") is not None else payload.get("price"),
        source=str(quote_source),
    )
    reference_price = safe_float(payload.get("reference_price") or payload.get("basic_price"))
    change_value, change_pct = compute_change(
        price=price,
        reference_price=reference_price,
        change_value=payload.get("change_value") if payload.get("change_value") is not None else payload.get("change"),
        change_pct=payload.get("change_pct"),
    )

    volume = safe_float(payload.get("volume"))
    value = safe_float(payload.get("value"))

    # Với cổ phiếu, price thường là nghìn đồng, volume là cổ phiếu.
    computed_value = price * 1000 * volume if price is not None and volume is not None else None
    if computed_value is not None and (value is None or value <= 0 or value < computed_value * 0.05):
        value = computed_value

    exchange = norm_exchange(payload.get("exchange") or payload.get("market_id") or payload.get("marketId"))

    cur.execute(
        """
        WITH meta AS (
            SELECT company_name, exchange, industry, sector
            FROM company_master
            WHERE UPPER(symbol)=UPPER(%(symbol)s)
            LIMIT 1
        )
        INSERT INTO market_quote_latest (
            symbol,
            company_name,
            exchange,
            industry,
            sector,
            price,
            reference_price,
            open,
            high,
            low,
            ceiling_price,
            floor_price,
            change_value,
            change_pct,
            volume,
            value,
            bid_price_1,
            bid_volume_1,
            ask_price_1,
            ask_volume_1,
            quote_source,
            quote_is_live,
            snapshot_time,
            updated_at
        )
        SELECT
            %(symbol)s,
            meta.company_name,
            COALESCE(%(exchange)s, meta.exchange),
            meta.industry,
            meta.sector,
            %(price)s,
            %(reference_price)s,
            %(open)s,
            %(high)s,
            %(low)s,
            %(ceiling_price)s,
            %(floor_price)s,
            %(change_value)s,
            %(change_pct)s,
            %(volume)s,
            %(value)s,
            %(bid_price_1)s,
            %(bid_volume_1)s,
            %(ask_price_1)s,
            %(ask_volume_1)s,
            %(quote_source)s,
            %(quote_is_live)s,
            %(snapshot_time)s,
            now()
        FROM meta
        RIGHT JOIN (SELECT 1) dummy ON true
        ON CONFLICT (symbol)
        DO UPDATE SET
            company_name = COALESCE(EXCLUDED.company_name, market_quote_latest.company_name),
            exchange = COALESCE(EXCLUDED.exchange, market_quote_latest.exchange),
            industry = COALESCE(EXCLUDED.industry, market_quote_latest.industry),
            sector = COALESCE(EXCLUDED.sector, market_quote_latest.sector),
            price = COALESCE(EXCLUDED.price, market_quote_latest.price),
            reference_price = COALESCE(EXCLUDED.reference_price, market_quote_latest.reference_price),
            open = COALESCE(EXCLUDED.open, market_quote_latest.open),
            high = COALESCE(EXCLUDED.high, market_quote_latest.high),
            low = COALESCE(EXCLUDED.low, market_quote_latest.low),
            ceiling_price = COALESCE(EXCLUDED.ceiling_price, market_quote_latest.ceiling_price),
            floor_price = COALESCE(EXCLUDED.floor_price, market_quote_latest.floor_price),
            change_value = COALESCE(EXCLUDED.change_value, market_quote_latest.change_value),
            change_pct = COALESCE(EXCLUDED.change_pct, market_quote_latest.change_pct),
            volume = COALESCE(EXCLUDED.volume, market_quote_latest.volume),
            value = COALESCE(EXCLUDED.value, market_quote_latest.value),
            bid_price_1 = COALESCE(EXCLUDED.bid_price_1, market_quote_latest.bid_price_1),
            bid_volume_1 = COALESCE(EXCLUDED.bid_volume_1, market_quote_latest.bid_volume_1),
            ask_price_1 = COALESCE(EXCLUDED.ask_price_1, market_quote_latest.ask_price_1),
            ask_volume_1 = COALESCE(EXCLUDED.ask_volume_1, market_quote_latest.ask_volume_1),
            quote_source = COALESCE(EXCLUDED.quote_source, market_quote_latest.quote_source),
            quote_is_live = EXCLUDED.quote_is_live,
            snapshot_time = COALESCE(EXCLUDED.snapshot_time, market_quote_latest.snapshot_time),
            updated_at = now()
        """,
        {
            "symbol": symbol,
            "exchange": exchange,
            "price": price,
            "reference_price": reference_price,
            "open": safe_float(payload.get("open")),
            "high": safe_float(payload.get("high")),
            "low": safe_float(payload.get("low")),
            "ceiling_price": safe_float(payload.get("ceiling_price")),
            "floor_price": safe_float(payload.get("floor_price")),
            "change_value": change_value,
            "change_pct": change_pct,
            "volume": volume,
            "value": value,
            "bid_price_1": safe_float(payload.get("bid_price_1")),
            "bid_volume_1": safe_float(payload.get("bid_volume_1") or payload.get("bid_vol_1")),
            "ask_price_1": safe_float(payload.get("ask_price_1")),
            "ask_volume_1": safe_float(payload.get("ask_volume_1") or payload.get("ask_vol_1")),
            "quote_source": quote_source,
            "quote_is_live": is_dnse_live_payload(payload),
            "snapshot_time": payload.get("snapshot_time"),
        },
    )
    return True

def upsert_index_ohlc(cur, payload: dict[str, Any]) -> bool:
    symbol = norm_symbol(payload.get("symbol"))
    if not symbol:
        return False

    symbol = norm_index_symbol(symbol)

    if symbol not in {"VNINDEX", "VN30", "HNX", "UPCOM"}:
        return False

    if str(payload.get("type") or "").upper() != "INDEX":
        return False

    resolution = safe_text(payload.get("resolution")) or "1"
    candle_time = payload.get("time")
    snapshot_time = payload.get("snapshot_time")

    cur.execute(
        """
        INSERT INTO market_index_ohlc_intraday (
            symbol,
            resolution,
            candle_time,
            open,
            high,
            low,
            close,
            volume,
            source,
            snapshot_time,
            updated_at
        )
        VALUES (
            %(symbol)s,
            %(resolution)s,
            to_timestamp(%(candle_time)s),
            %(open)s,
            %(high)s,
            %(low)s,
            %(close)s,
            %(volume)s,
            %(source)s,
            %(snapshot_time)s,
            now()
        )
        ON CONFLICT (symbol, resolution, candle_time)
        DO UPDATE SET
            open = COALESCE(EXCLUDED.open, market_index_ohlc_intraday.open),
            high = COALESCE(EXCLUDED.high, market_index_ohlc_intraday.high),
            low = COALESCE(EXCLUDED.low, market_index_ohlc_intraday.low),
            close = COALESCE(EXCLUDED.close, market_index_ohlc_intraday.close),
            volume = COALESCE(EXCLUDED.volume, market_index_ohlc_intraday.volume),
            source = COALESCE(EXCLUDED.source, market_index_ohlc_intraday.source),
            snapshot_time = COALESCE(EXCLUDED.snapshot_time, market_index_ohlc_intraday.snapshot_time),
            updated_at = now()
        """,
        {
            "symbol": symbol,
            "resolution": resolution,
            "candle_time": safe_int(candle_time),
            "open": safe_float(payload.get("open")),
            "high": safe_float(payload.get("high")),
            "low": safe_float(payload.get("low")),
            "close": safe_float(payload.get("close")),
            "volume": safe_float(payload.get("volume")),
            "source": payload.get("source") or "dnse_ohlc_ws",
            "snapshot_time": snapshot_time,
        },
    )

    return True

def sync_once() -> dict[str, int]:
    r = get_redis()
    index_written = 0
    quote_written = 0
    index_seen = 0
    quote_seen = 0
    ohlc_seen = 0
    ohlc_written = 0

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            for key in r.scan_iter("dc:index:*"):
                payload = parse_json(r.get(key))
                if not payload:
                    continue
                index_seen += 1
                if upsert_index(cur, payload):
                    index_written += 1

            for key in r.scan_iter("dc:quote:*"):
                payload = parse_json(r.get(key))
                if not payload:
                    continue
                quote_seen += 1
                if upsert_quote(cur, payload):
                    quote_written += 1

            for key in r.scan_iter("dc:ohlc_live:*"):
                payload = parse_json(r.get(key))
                if not payload:
                    continue

                ohlc_seen += 1

                if upsert_index_ohlc(cur, payload):
                    ohlc_written += 1

        con.commit()

    return {
        "index_seen": index_seen,
        "index_written": index_written,
        "quote_seen": quote_seen,
        "quote_written": quote_written,
        "ohlc_seen": ohlc_seen,
        "ohlc_written": ohlc_written,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=float, default=2.0)
    args = parser.parse_args()

    if not args.loop:
        print(sync_once())
        return

    while True:
        try:
            result = sync_once()
            print({"stage": "dnse_redis_to_market_state_db", **result, "at": datetime.now().isoformat()}, flush=True)
        except Exception as exc:
            print({"stage": "dnse_redis_to_market_state_db_error", "error": repr(exc), "at": datetime.now().isoformat()}, flush=True)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
