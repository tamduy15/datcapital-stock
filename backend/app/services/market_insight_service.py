from __future__ import annotations

from datetime import datetime, timezone
from statistics import median
from typing import Any

from app.db.postgres_sync import get_postgres_connection


SCREENER_MODE = "mid"
SCREENER_TIMEFRAME = "D"

# Ngưỡng lọc nhóm ngành để tránh penny/nhóm chỉ có 1 mã kéo nhiễu dashboard.
MIN_INDUSTRY_SYMBOLS = 3
MIN_INDUSTRY_CHANGED_SYMBOLS = 3
MIN_INDUSTRY_DIRECTION_SYMBOLS = 2
MIN_INDUSTRY_TOTAL_VALUE = 50_000_000_000
MIN_INDUSTRY_DIRECTION_VALUE = 10_000_000_000
MIN_LEADER_BREADTH_RATIO = 0.30
MIN_LAGGARD_BREADTH_RATIO = 0.30

def _safe_float(value: Any) -> float | None:
    if value is None:
        return None

    try:
        number = float(value)
    except Exception:
        return None

    if number != number:
        return None

    return number


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def _canonical_exchange(value: Any) -> str | None:
    text = _safe_text(value)
    if not text:
        return None

    upper = text.upper()

    if upper in {"HOSE", "HSX", "STO"}:
        return "HOSE"

    if upper == "HNX":
        return "HNX"

    if upper in {"UPCOM", "UPC", "UPX"}:
        return "UPCOM"

    return upper

def _max_allowed_change_pct(exchange: Any) -> float:
    exchange_text = _canonical_exchange(exchange)

    if exchange_text == "HOSE":
        return 7.2

    if exchange_text == "HNX":
        return 10.2

    if exchange_text == "UPCOM":
        return 15.5

    return 15.5
    
def _calc_change_pct(price: Any, reference_price: Any, change_pct: Any) -> float | None:
    existing = _safe_float(change_pct)
    if existing is not None:
        return existing

    price_value = _safe_float(price)
    ref_value = _safe_float(reference_price)

    if price_value is None or ref_value is None or ref_value == 0:
        return None

    return ((price_value - ref_value) / ref_value) * 100


def _calc_change_value(price: Any, reference_price: Any, change_value: Any) -> float | None:
    existing = _safe_float(change_value)
    if existing is not None:
        return existing

    price_value = _safe_float(price)
    ref_value = _safe_float(reference_price)

    if price_value is None or ref_value is None:
        return None

    return price_value - ref_value


def _load_market_rows() -> list[dict[str, Any]]:
    sql = """
        WITH latest_signal AS (
            SELECT *
            FROM (
                SELECT
                    s.*,
                    ROW_NUMBER() OVER (
                        PARTITION BY UPPER(TRIM(s.symbol))
                        ORDER BY
                            s.signal_snapshot_time DESC NULLS LAST,
                            s.snapshot_time DESC NULLS LAST
                    ) AS rn
                FROM screener_snapshot_latest s
                WHERE UPPER(s.mode) = UPPER(%(mode)s)
                  AND UPPER(s.timeframe) = UPPER(%(timeframe)s)
                  AND s.symbol IS NOT NULL
                  AND TRIM(s.symbol) <> ''
            ) x
            WHERE rn = 1
        )
        SELECT
            q.symbol,

            -- Metadata ngành nên ưu tiên company_master.
            -- market_quote_latest là bảng giá, không nên là nguồn ngành chính.
            COALESCE(NULLIF(TRIM(cm.company_name), ''), q.company_name) AS company_name,
            COALESCE(NULLIF(TRIM(cm.exchange), ''), q.exchange) AS exchange,
            COALESCE(NULLIF(TRIM(cm.industry), ''), q.industry) AS industry,
            COALESCE(NULLIF(TRIM(cm.sector), ''), q.sector) AS sector,

            q.price,
            q.reference_price,
            q.open,
            q.high,
            q.low,
            q.ceiling_price,
            q.floor_price,

            q.change_value,
            q.change_pct,
            q.volume,
            q.value,

            s.signal,
            s.signal_code,
            s.signal_side,
            s.holding,
            s.last_signal_time,
            s.signal_snapshot_time,
            s.technical_snapshot_time,

            q.quote_source,
            q.quote_is_live,
            q.snapshot_time,
            q.updated_at
        FROM market_quote_latest q
        LEFT JOIN company_master cm
          ON UPPER(cm.symbol) = UPPER(q.symbol)
        LEFT JOIN latest_signal s
          ON UPPER(s.symbol) = UPPER(q.symbol)
        WHERE q.symbol IS NOT NULL
          AND TRIM(q.symbol) <> ''
          AND q.price IS NOT NULL
          AND q.reference_price IS NOT NULL
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                sql,
                {
                    "mode": SCREENER_MODE,
                    "timeframe": SCREENER_TIMEFRAME,
                },
            )
            rows = [dict(row) for row in cur.fetchall()]

    normalized: list[dict[str, Any]] = []

    for row in rows:
        price = _safe_float(row.get("price"))
        reference_price = _safe_float(row.get("reference_price"))
        change_pct = _calc_change_pct(price, reference_price, row.get("change_pct"))
        change_value = _calc_change_value(price, reference_price, row.get("change_value"))

        max_change_pct = _max_allowed_change_pct(row.get("exchange"))

        if change_pct is not None and abs(change_pct) > max_change_pct:
            change_pct = None
            change_value = None

        value = _safe_float(row.get("value"))
        volume = _safe_float(row.get("volume"))
        
        exchange = _canonical_exchange(row.get("exchange"))

        # Market Insight production chỉ tính HOSE/HNX/UPCOM.
        # Các mã UNKNOWN thường là thiếu metadata sàn hoặc mã snapshot cũ,
        # nếu đưa vào breadth sẽ làm nhiễu thống kê toàn thị trường.
        if exchange not in {"HOSE", "HNX", "UPCOM"}:
            continue
        # Giá VN thường lưu đơn vị nghìn đồng, value chuẩn đã có từ quote nếu có.
        # Nếu thiếu value thì fallback price * 1000 * volume.
        if value is None and price is not None and volume is not None:
            value = price * 1000 * volume

        normalized.append(
            {
                "symbol": _safe_text(row.get("symbol")),
                "company_name": _safe_text(row.get("company_name")),
                "exchange": exchange,
                "industry": _safe_text(row.get("industry")) or "Chưa phân ngành",
                "sector": _safe_text(row.get("sector")) or "Chưa phân nhóm",

                "price": price,
                "reference_price": reference_price,
                "open": _safe_float(row.get("open")),
                "high": _safe_float(row.get("high")),
                "low": _safe_float(row.get("low")),
                "ceiling_price": _safe_float(row.get("ceiling_price")),
                "floor_price": _safe_float(row.get("floor_price")),
                "change_value": change_value,
                "change_pct": change_pct,
                "volume": volume,
                "value": value,

                "signal": _safe_text(row.get("signal")),
                "signal_code": _safe_text(row.get("signal_code")),
                "signal_side": _safe_text(row.get("signal_side")),
                "holding": bool(row.get("holding")),

                "last_signal_time": row.get("last_signal_time"),
                "signal_snapshot_time": row.get("signal_snapshot_time"),
                "technical_snapshot_time": row.get("technical_snapshot_time"),

                "quote_source": _safe_text(row.get("quote_source")),
                "quote_is_live": bool(row.get("quote_is_live")),
                "snapshot_time": row.get("snapshot_time"),
                "updated_at": row.get("updated_at"),
            }
        )

    return normalized


def _split_change(rows: list[dict[str, Any]]) -> dict[str, int]:
    advancers = 0
    decliners = 0
    unchanged = 0
    no_change_data = 0
    ceiling = 0
    floor = 0

    for row in rows:
        price = _safe_float(row.get("price"))
        reference_price = _safe_float(row.get("reference_price"))
        ceiling_price = _safe_float(row.get("ceiling_price"))
        floor_price = _safe_float(row.get("floor_price"))
        change_pct = _safe_float(row.get("change_pct"))

        if price is not None and ceiling_price is not None and abs(price - ceiling_price) < 1e-9:
            ceiling += 1

        if price is not None and floor_price is not None and abs(price - floor_price) < 1e-9:
            floor += 1

        if change_pct is None and price is not None and reference_price is not None:
            if price > reference_price:
                advancers += 1
            elif price < reference_price:
                decliners += 1
            else:
                unchanged += 1
        elif change_pct is None:
            no_change_data += 1
        elif change_pct > 0:
            advancers += 1
        elif change_pct < 0:
            decliners += 1
        else:
            unchanged += 1

    return {
        "advancers": advancers,
        "decliners": decliners,
        "unchanged": unchanged,
        "no_change_data": no_change_data,
        "ceiling": ceiling,
        "floor": floor,
    }

def _sum_float(rows: list[dict[str, Any]], key: str) -> float:
    total = 0.0

    for row in rows:
        value = _safe_float(row.get(key))
        if value is not None:
            total += value

    return total


def _avg(values: list[float]) -> float | None:
    if not values:
        return None

    return sum(values) / len(values)


def _round(value: Any, digits: int = 4) -> float | None:
    number = _safe_float(value)

    if number is None:
        return None

    return round(number, digits)


def _signal_counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    buy = 0
    sell = 0
    hold = 0

    for row in rows:
        signal_side = str(row.get("signal_side") or "").upper()
        signal = str(row.get("signal") or "").upper()
        signal_code = str(row.get("signal_code") or "").upper()

        if signal_side == "BUY" or signal_code.startswith("BUY") or signal == "BUY":
            buy += 1
        elif signal_side == "SELL" or signal_code.startswith("SELL") or signal == "SELL":
            sell += 1
        elif signal == "HOLD" or row.get("holding"):
            hold += 1

    return {
        "buy_signals": buy,
        "sell_signals": sell,
        "hold_signals": hold,
    }


def _market_block(rows: list[dict[str, Any]], name: str | None = None) -> dict[str, Any]:
    change_values = [
        value
        for value in (_safe_float(row.get("change_pct")) for row in rows)
        if value is not None
    ]

    volume_values = [
        value
        for value in (_safe_float(row.get("volume")) for row in rows)
        if value is not None
    ]

    value_values = [
        value
        for value in (_safe_float(row.get("value")) for row in rows)
        if value is not None
    ]

    up_value = 0.0
    down_value = 0.0
    flat_value = 0.0
    unknown_value = 0.0

    for row in rows:
        row_value = _safe_float(row.get("value"))
        change_pct = _safe_float(row.get("change_pct"))

        if row_value is None:
            continue

        if change_pct is None:
            unknown_value += row_value
        elif change_pct > 0:
            up_value += row_value
        elif change_pct < 0:
            down_value += row_value
        else:
            flat_value += row_value
            
    split = _split_change(rows)
    signals = _signal_counts(rows)

    block = {
        "name": name,
        "total": len(rows),
        "with_price": sum(1 for row in rows if _safe_float(row.get("price")) is not None),
        "with_change_pct": len(change_values),
        "with_volume": len(volume_values),
        **split,
        "breadth_ratio": _round(
            split["advancers"] / max(split["advancers"] + split["decliners"] + split["unchanged"], 1),
            4,
        ),
        "advance_decline_ratio": _round(
            split["advancers"] / max(split["decliners"], 1),
            4,
        ),
        "avg_change_pct": _round(_avg(change_values), 4),
        "median_change_pct": _round(median(change_values) if change_values else None, 4),
        "total_volume": _round(sum(volume_values), 0),
        "total_value": _round(sum(value_values), 0),
        "money_flow": {
            "up_value": _round(up_value / 1_000_000_000, 2),
            "down_value": _round(down_value / 1_000_000_000, 2),
            "flat_value": _round(flat_value / 1_000_000_000, 2),
            "unknown_value": _round(unknown_value / 1_000_000_000, 2),
            "unit": "billion_vnd",
        },
        **signals,
    }

    return block


def _industry_score(item: dict[str, Any]) -> float:
    total_with_change = max(
        int(item.get("advancers") or 0)
        + int(item.get("decliners") or 0)
        + int(item.get("unchanged") or 0),
        1,
    )

    breadth_score = (int(item.get("advancers") or 0) / total_with_change) * 100

    avg_change = _safe_float(item.get("avg_change_pct")) or 0.0
    avg_change_score = max(0.0, min(100.0, 50.0 + avg_change * 10.0))

    buy = int(item.get("buy_signals") or 0)
    sell = int(item.get("sell_signals") or 0)
    signal_total = max(buy + sell, 1)
    signal_score = max(0.0, min(100.0, 50.0 + ((buy - sell) / signal_total) * 50.0))

    total_volume = _safe_float(item.get("total_volume")) or 0.0
    symbols = max(int(item.get("symbols") or 0), 1)
    avg_volume_per_symbol = total_volume / symbols

    # Không dùng log để tránh import/math phức tạp. Bucket nhẹ.
    if avg_volume_per_symbol >= 1_000_000:
        liquidity_score = 100.0
    elif avg_volume_per_symbol >= 500_000:
        liquidity_score = 80.0
    elif avg_volume_per_symbol >= 100_000:
        liquidity_score = 60.0
    elif avg_volume_per_symbol >= 20_000:
        liquidity_score = 40.0
    else:
        liquidity_score = 20.0

    score = (
        breadth_score * 0.35
        + avg_change_score * 0.25
        + liquidity_score * 0.20
        + signal_score * 0.20
    )

    return round(score, 2)

def _representative_symbols(
    rows: list[dict[str, Any]],
    *,
    limit: int = 5,
    direction: str = "leader",
) -> list[dict[str, Any]]:
    """
    Chọn mã đại diện theo đóng góp dòng tiền, không chọn đơn thuần theo % tăng/giảm.
    Tránh penny/UPCOM ít thanh khoản làm nhiễu sector.
    """
    candidates: list[tuple[float, dict[str, Any]]] = []

    for row in rows:
        change_pct = _safe_float(row.get("change_pct"))
        value = _safe_float(row.get("value"))
        volume = _safe_float(row.get("volume"))

        if change_pct is None:
            continue

        if value is None or value <= 0:
            # fallback nhẹ nếu chưa có value
            value = volume if volume is not None and volume > 0 else 1.0

        if direction == "laggard":
            if change_pct >= 0:
                continue
            contribution = abs(change_pct) * value
        else:
            if change_pct <= 0:
                continue
            contribution = change_pct * value

        candidates.append((contribution, row))

    # Nếu không có mã đúng chiều, fallback về các mã có change_pct hợp lệ.
    if not candidates:
        for row in rows:
            change_pct = _safe_float(row.get("change_pct"))
            value = _safe_float(row.get("value")) or _safe_float(row.get("volume")) or 1.0

            if change_pct is None:
                continue

            contribution = abs(change_pct) * value
            candidates.append((contribution, row))

    candidates = sorted(candidates, key=lambda item: item[0], reverse=True)

    output: list[dict[str, Any]] = []

    for _, row in candidates[:limit]:
        output.append(
            {
                "symbol": row.get("symbol"),
                "company_name": row.get("company_name"),
                "exchange": row.get("exchange"),
                "price": row.get("price"),
                "change_pct": _round(row.get("change_pct"), 4),
                "volume": _round(row.get("volume"), 0),
                "value": _round(row.get("value"), 0),
                "signal_code": row.get("signal_code"),
                "signal_side": row.get("signal_side"),
            }
        )

    return output


def get_market_breadth_payload() -> dict[str, Any]:
    rows = _load_market_rows()

    exchange_groups: dict[str, list[dict[str, Any]]] = {}

    for row in rows:
        exchange = row.get("exchange") or "UNKNOWN"
        exchange_groups.setdefault(exchange, []).append(row)

    by_exchange = [
        {
            "exchange": exchange,
            **_market_block(group, exchange),
        }
        for exchange, group in sorted(exchange_groups.items())
    ]

    return {
        "source": "market_quote_latest+company_master",
        "mode": SCREENER_MODE,
        "timeframe": SCREENER_TIMEFRAME,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "market": _market_block(rows, "ALL"),
        "by_exchange": by_exchange,
        "data_quality": {
            "rows": len(rows),
            "exchange_rows": sum(1 for row in rows if row.get("exchange")),
            "industry_rows": sum(1 for row in rows if row.get("industry") and row.get("industry") != "Chưa phân ngành"),
            "sector_rows": sum(1 for row in rows if row.get("sector") and row.get("sector") != "Chưa phân nhóm"),
            "price_rows": sum(1 for row in rows if _safe_float(row.get("price")) is not None),
            "reference_price_rows": sum(1 for row in rows if _safe_float(row.get("reference_price")) is not None),
            "change_pct_rows": sum(1 for row in rows if _safe_float(row.get("change_pct")) is not None),
            "volume_rows": sum(1 for row in rows if _safe_float(row.get("volume")) is not None),
            "signal_side_rows": sum(1 for row in rows if row.get("signal_side")),
        },
    }


def get_market_industries_payload(
    *,
    min_symbols: int = 3,
    limit: int = 30,
) -> dict[str, Any]:
    rows = _load_market_rows()

    industry_groups: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for row in rows:
        industry = row.get("industry") or "Chưa phân ngành"
        sector = row.get("sector") or "Chưa phân nhóm"
        industry_groups.setdefault((sector, industry), []).append(row)

    items: list[dict[str, Any]] = []

    for (sector, industry), group in industry_groups.items():
        if len(group) < min_symbols:
            continue

        rows_with_change = [
            row for row in group
            if _safe_float(row.get("change_pct")) is not None
        ]

        # Không xếp hạng ngành nếu không đủ dữ liệu biến động.
        # Tránh trường hợp ngành có 30 mã nhưng chỉ 0-1 mã có change_pct.
        if len(rows_with_change) < 2:
            continue

        block = _market_block(group, industry)
        item = {
            "sector": sector,
            "industry": industry,
            "symbols": len(group),
            **{key: value for key, value in block.items() if key != "name"},
            "top_symbols": _representative_symbols(group, limit=5, direction="leader"),
            "weak_symbols": _representative_symbols(group, limit=5, direction="laggard"),
        }
        item["score"] = _industry_score(item)
        items.append(item)

    leaders = sorted(
        items,
        key=lambda item: (
            _safe_float(item.get("score")) or 0,
            _safe_float(item.get("avg_change_pct")) or -999999,
            _safe_float(item.get("total_volume")) or 0,
        ),
        reverse=True,
    )[:limit]

    laggards_candidates = [
        item for item in items
        if _safe_float(item.get("avg_change_pct")) is not None
    ]

    laggards = sorted(
        laggards_candidates,
        key=lambda item: (
            _safe_float(item.get("avg_change_pct")) or 999999,
            _safe_float(item.get("score")) or 100,
        ),
    )[:limit]

    items_sorted = sorted(
        items,
        key=lambda item: (
            _safe_float(item.get("score")) or 0,
            _safe_float(item.get("total_volume")) or 0,
        ),
        reverse=True,
    )

    return {
        "source": "market_quote_latest+company_master",
        "mode": SCREENER_MODE,
        "timeframe": SCREENER_TIMEFRAME,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "industries": len(items_sorted),
            "min_symbols": min_symbols,
            "total_symbols": len(rows),
        },
        "leaders": leaders,
        "laggards": laggards,
        "items": items_sorted,
        "data_quality": {
            "rows": len(rows),
            "industry_groups_raw": len(industry_groups),
            "industry_groups_after_min_symbols": len(items_sorted),
            "change_pct_rows": sum(1 for row in rows if _safe_float(row.get("change_pct")) is not None),
            "volume_rows": sum(1 for row in rows if _safe_float(row.get("volume")) is not None),
        },
    }

def _market_label_from_breadth(market: dict[str, Any]) -> str:
    advancers = int(market.get("advancers") or 0)
    decliners = int(market.get("decliners") or 0)
    unchanged = int(market.get("unchanged") or 0)
    total = max(advancers + decliners + unchanged, 1)

    advance_ratio = advancers / total
    decline_ratio = decliners / total

    if advance_ratio >= 0.55 and advancers > decliners:
        return "Tích cực"

    if decline_ratio >= 0.50 and decliners > advancers:
        return "Thận trọng"

    return "Trung tính"


def _market_summary_from_breadth(market: dict[str, Any]) -> str:
    label = _market_label_from_breadth(market)

    advancers = int(market.get("advancers") or 0)
    decliners = int(market.get("decliners") or 0)
    unchanged = int(market.get("unchanged") or 0)
    total = int(market.get("total") or 0)
    total_with_change = advancers + decliners + unchanged
    avg_change_pct = market.get("avg_change_pct")

    coverage_note = (
        f"trên {total_with_change}/{total} mã có dữ liệu biến động"
        if total and total_with_change < total
        else f"trên {total} mã"
    )

    if label == "Tích cực":
        return (
            f"Độ rộng thị trường nghiêng tích cực với {advancers} mã tăng, "
            f"{decliners} mã giảm và {unchanged} mã đứng giá, {coverage_note}."
        )

    if label == "Thận trọng":
        return (
            f"Độ rộng thị trường nghiêng thận trọng với {decliners} mã giảm, "
            f"{advancers} mã tăng và {unchanged} mã đứng giá, {coverage_note}."
        )

    if avg_change_pct is not None:
        return (
            f"Thị trường đang phân hóa với {advancers} mã tăng, {decliners} mã giảm, "
            f"{unchanged} mã đứng giá, {coverage_note}; mức biến động trung bình khoảng "
            f"{round(float(avg_change_pct), 2)}%."
        )

    return (
        f"Thị trường đang phân hóa với {advancers} mã tăng, {decliners} mã giảm "
        f"và {unchanged} mã đứng giá, {coverage_note}."
    )

def _index_label(change_pct: Any) -> str:
    value = _safe_float(change_pct)

    if value is None:
        return "Trung tính"

    if value > 0.2:
        return "Tích cực"

    if value < -0.2:
        return "Thận trọng"

    return "Trung tính"


def _index_summary(item: dict[str, Any]) -> str:
    symbol = item.get("exchange") or item.get("name") or "Chỉ số"
    advancers = int(item.get("advancers") or 0)
    decliners = int(item.get("decliners") or 0)
    unchanged = int(item.get("unchanged") or 0)
    avg_change_pct = item.get("avg_change_pct")

    if avg_change_pct is not None:
        return (
            f"{symbol}: {advancers} mã tăng, {decliners} mã giảm, "
            f"{unchanged} mã đứng giá; bình quân {round(float(avg_change_pct), 2)}%."
        )

    return f"{symbol}: {advancers} mã tăng, {decliners} mã giảm, {unchanged} mã đứng giá."


def _exchange_to_index_item(item: dict[str, Any]) -> dict[str, Any]:
    exchange = str(item.get("exchange") or item.get("name") or "").upper()

    symbol_map = {
        "HOSE": "VNINDEX",
        "HNX": "HNX",
        "UPCOM": "UPCOM",
        "UNKNOWN": "UNKNOWN",
    }

    symbol = symbol_map.get(exchange, exchange or "UNKNOWN")
    avg_change_pct = item.get("avg_change_pct")

    return {
        "symbol": symbol,
        "name": symbol,
        "last_price": None,
        "change": None,
        "change_pct": avg_change_pct,
        "open": None,
        "high": None,
        "low": None,
        "reference_price": None,
        "volume": item.get("total_volume"),
        "snapshot_time": None,
        "label": _index_label(avg_change_pct),
        "summary": _index_summary(item),
    }


def _industry_to_dashboard_item(
    item: dict[str, Any],
    *,
    direction: str = "leader",
) -> dict[str, Any]:
    symbols_source = (
        item.get("weak_symbols")
        if direction == "laggard"
        else item.get("top_symbols")
    ) or []

    avg_change = (
        item.get("value_weighted_change_pct")
        if item.get("value_weighted_change_pct") is not None
        else item.get("avg_change_pct")
    )

    return {
        # Frontend cũ đọc field industry, nên field này phải là ngành chi tiết.
        "industry": item.get("industry"),

        # Sector chỉ là metadata phụ, không dùng làm tên nhóm chính.
        "sector": item.get("sector"),

        "count": int(item.get("symbols") or item.get("total") or 0),
        "avg_change_pct": avg_change,
        "value_weighted_change_pct": item.get("value_weighted_change_pct"),
        "advancers": item.get("advancers"),
        "decliners": item.get("decliners"),
        "unchanged": item.get("unchanged"),
        "total_value": item.get("total_value"),
        "positive_symbols": item.get("positive_symbols"),
        "negative_symbols": item.get("negative_symbols"),
        "positive_value": item.get("positive_value"),
        "negative_value": item.get("negative_value"),
        "score": item.get("score"),
        "symbols": [
            {
                "symbol": symbol_item.get("symbol"),
                "change_pct": symbol_item.get("change_pct"),
            }
            for symbol_item in symbols_source[:8]
            if isinstance(symbol_item, dict)
            and symbol_item.get("symbol")
            and symbol_item.get("change_pct") is not None
        ],
    }


def _value_weighted_change(rows: list[dict[str, Any]]) -> float | None:
    numerator = 0.0
    denominator = 0.0

    for row in rows:
        change_pct = _safe_float(row.get("change_pct"))
        value = _safe_float(row.get("value"))

        if change_pct is None:
            continue

        # Nếu thiếu value, dùng volume làm trọng số phụ; nếu vẫn thiếu thì trọng số 1.
        if value is None or value <= 0:
            volume = _safe_float(row.get("volume"))
            value = volume if volume is not None and volume > 0 else 1.0

        numerator += change_pct * value
        denominator += value

    if denominator <= 0:
        return None

    return numerator / denominator


def _money_flow_strength(block: dict[str, Any]) -> float:
    flow = block.get("money_flow") or {}
    up_value = _safe_float(flow.get("up_value")) or 0.0
    down_value = _safe_float(flow.get("down_value")) or 0.0
    flat_value = _safe_float(flow.get("flat_value")) or 0.0

    total = up_value + down_value + flat_value
    if total <= 0:
        return 0.0

    return (up_value - down_value) / total


def _sector_score(item: dict[str, Any]) -> float:
    weighted_change = _safe_float(item.get("value_weighted_change_pct")) or 0.0

    # -5% đến +5% map về 0..100
    weighted_change_score = max(0.0, min(100.0, 50.0 + weighted_change * 10.0))

    advancers = int(item.get("advancers") or 0)
    decliners = int(item.get("decliners") or 0)
    unchanged = int(item.get("unchanged") or 0)
    total_with_change = max(advancers + decliners + unchanged, 1)
    breadth_score = advancers / total_with_change * 100.0

    money_flow_score = max(0.0, min(100.0, 50.0 + _money_flow_strength(item) * 50.0))

    total_value = _safe_float(item.get("total_value")) or 0.0
    if total_value >= 5_000_000_000_000:
        liquidity_score = 100.0
    elif total_value >= 2_000_000_000_000:
        liquidity_score = 85.0
    elif total_value >= 1_000_000_000_000:
        liquidity_score = 70.0
    elif total_value >= 300_000_000_000:
        liquidity_score = 55.0
    else:
        liquidity_score = 35.0

    score = (
        weighted_change_score * 0.40
        + breadth_score * 0.25
        + money_flow_score * 0.20
        + liquidity_score * 0.15
    )

    return round(score, 2)

def _direction_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    positive_symbols = 0
    negative_symbols = 0
    flat_symbols = 0

    positive_value = 0.0
    negative_value = 0.0
    flat_value = 0.0

    for row in rows:
        change_pct = _safe_float(row.get("change_pct"))
        value = _safe_float(row.get("value"))

        if value is None or value <= 0:
            volume = _safe_float(row.get("volume"))
            price = _safe_float(row.get("price"))
            if volume is not None and price is not None:
                value = price * 1000 * volume
            elif volume is not None:
                value = volume
            else:
                value = 0.0

        if change_pct is None:
            continue

        if change_pct > 0:
            positive_symbols += 1
            positive_value += value
        elif change_pct < 0:
            negative_symbols += 1
            negative_value += value
        else:
            flat_symbols += 1
            flat_value += value

    return {
        "positive_symbols": positive_symbols,
        "negative_symbols": negative_symbols,
        "flat_symbols": flat_symbols,
        "positive_value": positive_value,
        "negative_value": negative_value,
        "flat_value": flat_value,
    }


def _is_valid_leader_industry(item: dict[str, Any]) -> bool:
    weighted_change = _safe_float(item.get("value_weighted_change_pct"))
    total_value = _safe_float(item.get("total_value")) or 0.0

    positive_symbols = int(item.get("positive_symbols") or 0)
    negative_symbols = int(item.get("negative_symbols") or 0)
    flat_symbols = int(item.get("flat_symbols") or 0)
    positive_value = _safe_float(item.get("positive_value")) or 0.0

    changed_total = max(positive_symbols + negative_symbols + flat_symbols, 1)
    positive_ratio = positive_symbols / changed_total

    return bool(
        weighted_change is not None
        and weighted_change > 0
        and total_value >= MIN_INDUSTRY_TOTAL_VALUE
        and positive_symbols >= MIN_INDUSTRY_DIRECTION_SYMBOLS
        and positive_value >= MIN_INDUSTRY_DIRECTION_VALUE
        and positive_ratio >= MIN_LEADER_BREADTH_RATIO
    )

def _is_valid_laggard_industry(item: dict[str, Any]) -> bool:
    weighted_change = _safe_float(item.get("value_weighted_change_pct"))
    total_value = _safe_float(item.get("total_value")) or 0.0

    positive_symbols = int(item.get("positive_symbols") or 0)
    negative_symbols = int(item.get("negative_symbols") or 0)
    flat_symbols = int(item.get("flat_symbols") or 0)
    negative_value = _safe_float(item.get("negative_value")) or 0.0

    changed_total = max(positive_symbols + negative_symbols + flat_symbols, 1)
    negative_ratio = negative_symbols / changed_total

    return bool(
        weighted_change is not None
        and weighted_change < 0
        and total_value >= MIN_INDUSTRY_TOTAL_VALUE
        and negative_symbols >= MIN_INDUSTRY_DIRECTION_SYMBOLS
        and negative_value >= MIN_INDUSTRY_DIRECTION_VALUE
        and negative_ratio >= MIN_LAGGARD_BREADTH_RATIO
    )

def _industry_items(
    rows: list[dict[str, Any]],
    *,
    min_symbols: int = 3,
    min_changed_symbols: int = 2,
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for row in rows:
        industry = row.get("industry") or "Chưa phân ngành"
        sector = row.get("sector") or "Chưa phân nhóm"

        if industry == "Chưa phân ngành":
            continue

        groups.setdefault((str(sector), str(industry)), []).append(row)

    items: list[dict[str, Any]] = []

    for (sector, industry), group in groups.items():
        rows_with_change = [
            row for row in group
            if _safe_float(row.get("change_pct")) is not None
        ]

        if len(group) < min_symbols or len(rows_with_change) < min_changed_symbols:
            continue

        block = _market_block(group, industry)
        value_weighted_change = _value_weighted_change(group)
        direction_stats = _direction_stats(group)

        total_value = _safe_float(block.get("total_value")) or 0.0
        if total_value < MIN_INDUSTRY_TOTAL_VALUE:
            continue

        item = {
            "sector": sector,
            "industry": industry,
            "symbols": len(group),
            "changed_symbols": len(rows_with_change),

            **{key: value for key, value in block.items() if key != "name"},

            "value_weighted_change_pct": _round(value_weighted_change, 4),

            "positive_symbols": direction_stats["positive_symbols"],
            "negative_symbols": direction_stats["negative_symbols"],
            "flat_symbols": direction_stats["flat_symbols"],
            "positive_value": _round(direction_stats["positive_value"], 0),
            "negative_value": _round(direction_stats["negative_value"], 0),
            "flat_value": _round(direction_stats["flat_value"], 0),

            "top_symbols": _representative_symbols(group, limit=5, direction="leader"),
            "weak_symbols": _representative_symbols(group, limit=5, direction="laggard"),
        }

        item["score"] = _sector_score(item)
        items.append(item)

    return items

    
def _sector_items(
    rows: list[dict[str, Any]],
    *,
    min_symbols: int = 3,
    min_changed_symbols: int = 2,
) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}

    for row in rows:
        sector = row.get("sector") or "Chưa phân nhóm"
        groups.setdefault(str(sector), []).append(row)

    items: list[dict[str, Any]] = []

    for sector, group in groups.items():
        if sector == "Chưa phân nhóm":
            continue

        rows_with_change = [
            row for row in group
            if _safe_float(row.get("change_pct")) is not None
        ]

        if len(group) < min_symbols or len(rows_with_change) < min_changed_symbols:
            continue

        block = _market_block(group, sector)
        value_weighted_change = _value_weighted_change(group)

        item = {
            "sector": sector,
            "industry": sector,  # giữ tương thích frontend cũ đang đọc field industry
            "symbols": len(group),
            "changed_symbols": len(rows_with_change),
            **{key: value for key, value in block.items() if key != "name"},
            "value_weighted_change_pct": _round(value_weighted_change, 4),
            "top_symbols": _representative_symbols(group, limit=5, direction="leader"),
            "weak_symbols": _representative_symbols(group, limit=5, direction="laggard"),
        }

        item["score"] = _sector_score(item)
        items.append(item)

    return items


INDEX_ORDER = {
    "VNINDEX": 1,
    "VN30": 2,
    "HNX": 3,
    "UPCOM": 4,
}


def _index_label_from_change(change_pct: Any) -> str:
    value = _safe_float(change_pct)

    if value is None:
        return "Chưa có dữ liệu"

    if value > 0.2:
        return "Tích cực"

    if value < -0.2:
        return "Thận trọng"

    return "Trung tính"


def _index_summary_from_row(row: dict[str, Any]) -> str:
    symbol = str(row.get("symbol") or "").upper()
    source = row.get("source")

    last_price = _safe_float(row.get("last_price"))
    change_pct = _safe_float(row.get("change_pct"))
    advancers = row.get("advancers")
    decliners = row.get("decliners")
    unchanged = row.get("unchanged")

    if last_price is None:
        if source == "missing_real_index_source":
            return f"{symbol}: chưa có nguồn dữ liệu chỉ số thật."

        if advancers is not None and decliners is not None and unchanged is not None:
            return (
                f"{symbol}: đang dùng dữ liệu độ rộng tạm thời "
                f"({int(advancers or 0)} mã tăng, {int(decliners or 0)} mã giảm, "
                f"{int(unchanged or 0)} mã đứng giá)."
            )

        return f"{symbol}: chưa có dữ liệu chỉ số."

    if change_pct is not None:
        return f"{symbol}: biến động {round(change_pct, 2)}%."

    return f"{symbol}: đã có dữ liệu chỉ số."


def _load_index_sparkline(symbol: str, *, resolution: str = "1", limit: int = 80) -> list[dict[str, Any]]:
    sql = """
        SELECT
            candle_time,
            open,
            high,
            low,
            close,
            volume
        FROM market_index_ohlc_intraday
        WHERE UPPER(symbol) = UPPER(%(symbol)s)
          AND resolution = %(resolution)s
          AND close IS NOT NULL
        ORDER BY candle_time DESC
        LIMIT %(limit)s
    """

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(
                sql,
                {
                    "symbol": symbol,
                    "resolution": resolution,
                    "limit": limit,
                },
            )
            rows = [dict(row) for row in cur.fetchall()]

    rows.reverse()

    return [
        {
            "time": row.get("candle_time").isoformat() if row.get("candle_time") else None,
            "open": _safe_float(row.get("open")),
            "high": _safe_float(row.get("high")),
            "low": _safe_float(row.get("low")),
            "close": _safe_float(row.get("close")),
            "value": _safe_float(row.get("close")),
            "volume": _safe_float(row.get("volume")),
        }
        for row in rows
        if _safe_float(row.get("close")) is not None
    ]

def _load_market_indices() -> list[dict[str, Any]]:
    required_symbols = ["VNINDEX", "VN30", "HNX", "UPCOM"]

    sql = """
        SELECT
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
        FROM market_index_latest
        WHERE UPPER(symbol) = ANY(%(symbols)s)
    """

    rows_by_symbol: dict[str, dict[str, Any]] = {}

    with get_postgres_connection() as con:
        with con.cursor() as cur:
            cur.execute(sql, {"symbols": required_symbols})
            for row in cur.fetchall():
                item = dict(row)
                symbol = str(item.get("symbol") or "").upper()
                rows_by_symbol[symbol] = item

    output: list[dict[str, Any]] = []

    for symbol in required_symbols:
        row = rows_by_symbol.get(symbol) or {
            "symbol": symbol,
            "name": symbol,
            "source": "missing_market_index_latest_row",
            "is_live": False,
        }

        change_pct = _safe_float(row.get("change_pct"))

        output.append(
            {
                "symbol": symbol,
                "name": row.get("name") or symbol,
                "last_price": _safe_float(row.get("last_price")),
                "change": _safe_float(row.get("change_value")),
                "change_pct": change_pct,
                "open": _safe_float(row.get("open")),
                "high": _safe_float(row.get("high")),
                "low": _safe_float(row.get("low")),
                "reference_price": _safe_float(row.get("reference_price")),
                "volume": _safe_float(row.get("volume")),
                "value": _safe_float(row.get("value")),
                "advancers": int(row.get("advancers") or 0) if row.get("advancers") is not None else None,
                "decliners": int(row.get("decliners") or 0) if row.get("decliners") is not None else None,
                "unchanged": int(row.get("unchanged") or 0) if row.get("unchanged") is not None else None,
                "ceiling": int(row.get("ceiling") or 0) if row.get("ceiling") is not None else None,
                "floor": int(row.get("floor") or 0) if row.get("floor") is not None else None,
                "source": row.get("source"),
                "is_live": bool(row.get("is_live")),
                "snapshot_time": row.get("snapshot_time").isoformat() if row.get("snapshot_time") else None,
                "updated_at": row.get("updated_at").isoformat() if row.get("updated_at") else None,
                "label": _index_label_from_change(change_pct),
                "summary": _index_summary_from_row(row),
                "sparkline": _load_index_sparkline(symbol, resolution="1", limit=80),
            }
        )

    return sorted(output, key=lambda item: INDEX_ORDER.get(str(item.get("symbol")), 99))


def get_market_insight_payload() -> dict[str, Any]:
    """
    Compatibility contract cho Dashboard hiện tại.

    Frontend MarketInsightPanel đang cần:
    - market_view.label / market_view.summary
    - breadth.advancers / decliners / unchanged / total
    - indices[]
    - top_industries[]
    - weak_industries[]

    Service mới vẫn giữ /market/breadth và /market/industries,
    hàm này chỉ chuyển format mới về format cũ để dashboard không vỡ.
    """
    breadth_payload = get_market_breadth_payload()
    industries_payload = get_market_industries_payload(min_symbols=3, limit=30)
    rows = _load_market_rows()
    industry_items = _industry_items(
        rows,
        min_symbols=MIN_INDUSTRY_SYMBOLS,
        min_changed_symbols=MIN_INDUSTRY_CHANGED_SYMBOLS,
    )

    industry_leader_candidates = [
        item
        for item in industry_items
        if _is_valid_leader_industry(item)
    ]

    industry_laggard_candidates = [
        item
        for item in industry_items
        if _is_valid_laggard_industry(item)
    ]

    industry_leaders = sorted(
        industry_leader_candidates,
        key=lambda item: (
            _safe_float(item.get("value_weighted_change_pct")) or -999999,
            _money_flow_strength(item),
            _safe_float(item.get("total_value")) or 0,
        ),
        reverse=True,
    )[:10]

    industry_laggards = sorted(
        industry_laggard_candidates,
        key=lambda item: (
            _safe_float(item.get("value_weighted_change_pct")) or 999999,
            _money_flow_strength(item),
        ),
    )[:10]

    market = breadth_payload.get("market") or {}
    by_exchange = breadth_payload.get("by_exchange") or []

    label = _market_label_from_breadth(market)
    summary = _market_summary_from_breadth(market)

    indices = _load_market_indices()

    leaders = industry_leaders
    laggards = industry_laggards

    return {
        "market_view": {
            "label": label,
            "summary": summary,
        },
        "indices": indices,
        "breadth": {
            "advancers": int(market.get("advancers") or 0),
            "decliners": int(market.get("decliners") or 0),
            "unchanged": int(market.get("unchanged") or 0),
            "ceiling": int(market.get("ceiling") or 0),
            "floor": int(market.get("floor") or 0),
            "total": int(market.get("total") or 0),
        },
        "by_exchange": by_exchange,
        "money_flow": market.get("money_flow") or {
            "up_value": 0,
            "down_value": 0,
            "flat_value": 0,
            "unknown_value": 0,
            "unit": "billion_vnd",
        },
        "top_industries": [
            _industry_to_dashboard_item(item, direction="leader")
            for item in leaders[:10]
            if isinstance(item, dict)
        ],
        "weak_industries": [
            _industry_to_dashboard_item(item, direction="laggard")
            for item in laggards[:10]
            if isinstance(item, dict)
        ],
        "updated_at": breadth_payload.get("updated_at"),
        "source": "market_insight_service",

        "runtime_source": "market_quote_latest+market_index_latest",
        "data_quality": {
            "breadth": breadth_payload.get("data_quality"),
            "industries": industries_payload.get("data_quality"),
            "industries_runtime": {
                "industry_groups": len(industry_items),
                "leader_candidates": len(industry_leader_candidates),
                "laggard_candidates": len(industry_laggard_candidates),
                "min_symbols": MIN_INDUSTRY_SYMBOLS,
                "min_changed_symbols": MIN_INDUSTRY_CHANGED_SYMBOLS,
                "min_direction_symbols": MIN_INDUSTRY_DIRECTION_SYMBOLS,
                "min_total_value": MIN_INDUSTRY_TOTAL_VALUE,
                "min_direction_value": MIN_INDUSTRY_DIRECTION_VALUE,
                "min_leader_breadth_ratio": MIN_LEADER_BREADTH_RATIO,
                "min_laggard_breadth_ratio": MIN_LAGGARD_BREADTH_RATIO,
                "source": "company_master.industry",
            },
        },
    }
