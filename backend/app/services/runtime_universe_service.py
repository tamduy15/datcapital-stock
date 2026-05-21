from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.db.postgres_sync import get_postgres_connection


DEFAULT_INDEX_SYMBOLS = ["VNINDEX", "VN30", "HNX", "UPCOM"]
DEFAULT_DERIVATIVE_SYMBOLS = ["VN30F1M"]

# Các mã index/derivative được phép đi vào OHLC universe dù không có price/volume như cổ phiếu.
SPECIAL_RUNTIME_SYMBOLS = set(DEFAULT_INDEX_SYMBOLS + DEFAULT_DERIVATIVE_SYMBOLS)

# Một số mã rác/không phải mã giao dịch.
INVALID_SYMBOLS = {
    "",
    "SYMBOL",
    "NULL",
    "NONE",
    "NAN",
    "NA",
    "N/A",
    "-",
}


@dataclass(frozen=True)
class RuntimeUniverse:
    priority_symbols: list[str]
    realtime_symbols: list[str]
    ohlc_symbols: list[str]
    index_symbols: list[str]


def _normalize_symbol(value: Any) -> str | None:
    if value is None:
        return None

    text = str(value).strip().upper()
    if text in INVALID_SYMBOLS:
        return None

    # Mã VN thường ngắn; giữ rộng một chút để không loại nhầm chứng quyền/future.
    if len(text) > 16:
        return None

    return text


def _unique_ordered(symbols: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []

    for raw in symbols:
        symbol = _normalize_symbol(raw)
        if not symbol or symbol in seen:
            continue

        seen.add(symbol)
        out.append(symbol)

    return out


def _query_symbols(sql: str, params: dict[str, Any] | None = None) -> list[str]:
    try:
        with get_postgres_connection() as con:
            with con.cursor() as cur:
                cur.execute(sql, params or {})
                rows = cur.fetchall()
    except Exception as exc:
        print(f"[runtime_universe] query failed: {exc}")
        return []

    symbols: list[str] = []

    for row in rows:
        symbol = _normalize_symbol(row.get("symbol"))
        if symbol:
            symbols.append(symbol)

    return symbols


def load_watchlist_symbols() -> list[str]:
    return _query_symbols(
        """
        SELECT DISTINCT UPPER(TRIM(wi.symbol)) AS symbol
        FROM watchlist_items wi
        JOIN watchlist_lists wl
          ON wl.id = wi.list_id
        WHERE wi.symbol IS NOT NULL
          AND TRIM(wi.symbol) <> ''
        ORDER BY symbol ASC
        """
    )


def load_recent_signal_symbols(limit: int = 300) -> list[str]:
    return _query_symbols(
        """
        SELECT DISTINCT UPPER(TRIM(symbol)) AS symbol
        FROM signal_runtime_latest
        WHERE symbol IS NOT NULL
          AND TRIM(symbol) <> ''
          AND mode = 'mid'
          AND timeframe = 'D'
        ORDER BY symbol ASC
        LIMIT %(limit)s
        """,
        {"limit": max(int(limit or 300), 1)},
    )


def load_market_quote_tradable_symbols(limit: int = 1500) -> list[str]:
    """
    Ưu tiên market_quote_latest vì đây là bảng quote current/latest đã được snapshot/sync.
    Loại mã không giao dịch bằng price/volume/value.
    """
    return _query_symbols(
        """
        SELECT UPPER(TRIM(symbol)) AS symbol
        FROM market_quote_latest
        WHERE symbol IS NOT NULL
          AND TRIM(symbol) <> ''
          AND UPPER(COALESCE(symbol, '')) <> 'SYMBOL'
          AND price IS NOT NULL
          AND reference_price IS NOT NULL
          AND COALESCE(volume, 0) > 0
          AND COALESCE(value, price * volume, 0) > 0
        ORDER BY
          COALESCE(value, price * volume, 0) DESC NULLS LAST,
          COALESCE(volume, 0) DESC NULLS LAST,
          symbol ASC
        LIMIT %(limit)s
        """,
        {"limit": max(int(limit or 1500), 1)},
    )


def load_liquid_screener_symbols(limit: int = 1200) -> list[str]:
    """
    Lấy mã từ screener snapshot nhưng chỉ lấy bản mới nhất mỗi symbol,
    đồng thời loại các mã không giao dịch: price/reference/volume/value phải hợp lệ.
    """
    return _query_symbols(
        """
        SELECT UPPER(TRIM(symbol)) AS symbol
        FROM (
            SELECT
                s.symbol,
                COALESCE(s.price * s.volume, 0) AS traded_value,
                COALESCE(s.volume, 0) AS traded_volume,
                ROW_NUMBER() OVER (
                    PARTITION BY UPPER(TRIM(s.symbol))
                    ORDER BY
                        s.signal_snapshot_time DESC NULLS LAST,
                        s.snapshot_time DESC NULLS LAST
                ) AS rn
            FROM screener_snapshot_latest s
            WHERE s.symbol IS NOT NULL
              AND TRIM(s.symbol) <> ''
              AND UPPER(s.mode) = 'MID'
              AND UPPER(s.timeframe) = 'D'
              AND UPPER(COALESCE(s.symbol, '')) <> 'SYMBOL'
              AND s.price IS NOT NULL
              AND s.reference_price IS NOT NULL
              AND COALESCE(s.volume, 0) > 0
              AND COALESCE(s.price * s.volume, 0) > 0
        ) x
        WHERE rn = 1
        ORDER BY traded_value DESC NULLS LAST, traded_volume DESC NULLS LAST, symbol ASC
        LIMIT %(limit)s
        """,
        {"limit": max(int(limit or 1200), 1)},
    )


def load_top_mover_symbols(limit: int = 200) -> list[str]:
    """
    Best-effort từ screener_snapshot_latest.
    Sau này nếu có market_ranking_snapshot_latest thì thay nguồn ở đây.
    """
    return _query_symbols(
        """
        SELECT UPPER(TRIM(symbol)) AS symbol
        FROM (
            SELECT
                s.symbol,
                ABS(COALESCE(s.change_pct, 0)) AS abs_change_pct,
                COALESCE(s.price * s.volume, 0) AS traded_value,
                ROW_NUMBER() OVER (
                    PARTITION BY UPPER(TRIM(s.symbol))
                    ORDER BY
                        s.signal_snapshot_time DESC NULLS LAST,
                        s.snapshot_time DESC NULLS LAST
                ) AS rn
            FROM screener_snapshot_latest s
            WHERE s.symbol IS NOT NULL
              AND TRIM(s.symbol) <> ''
              AND UPPER(s.mode) = 'MID'
              AND UPPER(s.timeframe) = 'D'
              AND UPPER(COALESCE(s.symbol, '')) <> 'SYMBOL'
              AND s.price IS NOT NULL
              AND s.reference_price IS NOT NULL
              AND COALESCE(s.volume, 0) > 0
              AND COALESCE(s.price * s.volume, 0) > 0
        ) x
        WHERE rn = 1
        ORDER BY abs_change_pct DESC NULLS LAST, traded_value DESC NULLS LAST, symbol ASC
        LIMIT %(limit)s
        """,
        {"limit": max(int(limit or 200), 1)},
    )

def build_runtime_universe(
    *,
    screener_limit: int = 1200,
    quote_limit: int = 1500,
    priority_liquid_limit: int = 120,
    top_mover_limit: int = 120,
    recent_signal_limit: int = 300,
    ohlc_top_mover_limit: int = 30,
    ohlc_liquid_limit: int = 30,
    include_derivatives: bool = True,
    include_indices: bool = True,
) -> RuntimeUniverse:
    watchlist_symbols = load_watchlist_symbols()
    recent_signal_symbols = load_recent_signal_symbols(recent_signal_limit)
    top_mover_symbols = load_top_mover_symbols(top_mover_limit)
    liquid_symbols = load_liquid_screener_symbols(screener_limit)
    quote_tradable_symbols = load_market_quote_tradable_symbols(quote_limit)

    priority_liquid_symbols = liquid_symbols[: max(int(priority_liquid_limit or 120), 1)]

    priority_symbols = _unique_ordered(
        watchlist_symbols
        + top_mover_symbols
        + recent_signal_symbols[:100]
        + priority_liquid_symbols
    )

    # Realtime quote/trade universe: rộng hơn, nhưng vẫn đã lọc mã có giao dịch.
    realtime_symbols = _unique_ordered(
        priority_symbols
        + liquid_symbols[: max(int(screener_limit or 1200), 1)]
        + quote_tradable_symbols[:500]
        + recent_signal_symbols[:200]
    )

    # OHLC không nên quá rộng: watchlist + hot movers + top thanh khoản + index/future.
    ohlc_base_symbols = _unique_ordered(
        watchlist_symbols
        + top_mover_symbols[: max(int(ohlc_top_mover_limit or 30), 0)]
        + priority_liquid_symbols[: max(int(ohlc_liquid_limit or 30), 0)]
    )

    ohlc_symbols = _unique_ordered(
        ohlc_base_symbols
        + (DEFAULT_DERIVATIVE_SYMBOLS if include_derivatives else [])
        + (DEFAULT_INDEX_SYMBOLS if include_indices else [])
    )

    index_symbols = DEFAULT_INDEX_SYMBOLS.copy() if include_indices else []

    return RuntimeUniverse(
        priority_symbols=priority_symbols,
        realtime_symbols=realtime_symbols,
        ohlc_symbols=ohlc_symbols,
        index_symbols=index_symbols,
    )


def write_runtime_universe_files(
    universe: RuntimeUniverse,
    *,
    output_dir: str | Path = "storage/runtime",
) -> dict[str, Any]:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)

    files = {
        "priority_symbols": root / "priority_symbols.txt",
        "realtime_symbols": root / "realtime_symbols.txt",
        "ohlc_symbols": root / "ohlc_symbols.txt",
        "index_symbols": root / "index_symbols.txt",
    }

    files["priority_symbols"].write_text(
        ",".join(universe.priority_symbols),
        encoding="utf-8",
    )
    files["realtime_symbols"].write_text(
        ",".join(universe.realtime_symbols),
        encoding="utf-8",
    )
    files["ohlc_symbols"].write_text(
        ",".join(universe.ohlc_symbols),
        encoding="utf-8",
    )
    files["index_symbols"].write_text(
        ",".join(universe.index_symbols),
        encoding="utf-8",
    )

    return {
        "priority_count": len(universe.priority_symbols),
        "realtime_count": len(universe.realtime_symbols),
        "ohlc_count": len(universe.ohlc_symbols),
        "index_count": len(universe.index_symbols),
        "files": {key: str(value) for key, value in files.items()},
        "samples": {
            "priority": universe.priority_symbols[:30],
            "realtime": universe.realtime_symbols[:30],
            "ohlc": universe.ohlc_symbols[:30],
            "indices": universe.index_symbols,
        },
    }