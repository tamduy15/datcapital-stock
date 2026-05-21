from __future__ import annotations

import json
import os
import time
from typing import Any

import pandas as pd
import redis
from vnstock_data import Insights


CACHE_TTL_SECONDS = int(os.getenv("DASHBOARD_TOP_MOVERS_CACHE_TTL", "30"))


def _redis_client() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def _safe_float(value: Any) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except Exception:
        return None


def _safe_int(value: Any) -> int | None:
    try:
        if value is None:
            return None
        return int(float(value))
    except Exception:
        return None


def _symbol(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    return text or None


def _read_quote(symbol: str) -> dict[str, Any]:
    try:
        raw = _redis_client().get(f"dc:quote:{symbol}")
        if not raw:
            return {}
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _normalize_price(value: Any) -> float | None:
    number = _safe_float(value)
    if number is None:
        return None

    if abs(number) >= 1000:
        number = number / 1000.0

    return round(number, 4)


def _df_to_items(df: pd.DataFrame | None, limit: int) -> list[dict[str, Any]]:
    if df is None or getattr(df, "empty", True):
        return []

    items: list[dict[str, Any]] = []

    for row in df.head(limit).to_dict("records"):
        symbol = _symbol(row.get("symbol"))
        if not symbol:
            continue

        quote = _read_quote(symbol)

        vn_price = _normalize_price(row.get("last_price"))
        quote_price = _safe_float(quote.get("last_price") or quote.get("price"))
        price = quote_price if quote_price is not None else vn_price

        reference_price = _safe_float(quote.get("reference_price"))

        change = _safe_float(row.get("price_change_1d"))
        change_pct = _safe_float(row.get("price_change_pct_1d"))

        # Nếu mã này cũng đang có DNSE realtime + giá tham chiếu thì ưu tiên tính lại realtime.
        if price is not None and reference_price not in (None, 0):
            change = price - reference_price
            change_pct = change / reference_price * 100

        value = _safe_float(row.get("total_value"))
        volume = _safe_int(quote.get("volume"))

        # Insights ranking không trả volume thực tế ở mọi bảng.
        # Không tự suy ra volume = value / price vì đơn vị value của các nguồn có thể khác nhau.
        # top_volume dùng bảng volume ranking của Vnstock, nếu có thiếu volume thì vẫn hiển thị theo danh sách ranking.

        items.append(
            {
                "symbol": symbol,
                "company_name": quote.get("company_name"),
                "industry": quote.get("industry"),
                "exchange": row.get("exchange") or quote.get("exchange"),
                "price": price,
                "last_price": price,
                "reference_price": reference_price,
                "change": change,
                "change_value": change,
                "change_pct": change_pct,
                "volume": volume,
                "value": value,
                "total_value": value,
                "avg_volume_20d": _safe_float(row.get("avg_volume_20d")),
                "volume_spike_20d_pct": _safe_float(row.get("volume_spike_20d_pct")),
                "last_updated": row.get("last_updated"),
                "snapshot_time": quote.get("snapshot_time") or row.get("last_updated"),
                "source": "vnstock_data.Insights.ranking",
                "quote_source": quote.get("source"),
            }
        )

    return items


def _cache_get(key: str) -> dict[str, Any] | None:
    try:
        raw = _redis_client().get(key)
        if not raw:
            return None
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _cache_set(key: str, payload: dict[str, Any]) -> None:
    try:
        _redis_client().setex(
            key,
            CACHE_TTL_SECONDS,
            json.dumps(payload, ensure_ascii=False, default=str),
        )
    except Exception:
        pass


def get_top_movers_from_cache(index: str = "VNINDEX", limit: int = 8) -> dict[str, Any]:
    clean_index = str(index or "VNINDEX").strip().upper()
    clean_limit = max(1, int(limit or 8))

    cache_key = f"dc:dashboard:top_movers:{clean_index}:{clean_limit}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    started = time.perf_counter()
    ins = Insights()
    ranking = ins.ranking()

    errors: dict[str, str] = {}

    try:
        gainers_df = ranking.gainer(index=clean_index, limit=clean_limit)
    except Exception as exc:
        gainers_df = None
        errors["gainer"] = repr(exc)

    try:
        losers_df = ranking.loser(index=clean_index, limit=clean_limit)
    except Exception as exc:
        losers_df = None
        errors["loser"] = repr(exc)

    try:
        value_df = ranking.value(index=clean_index, limit=clean_limit)
    except Exception as exc:
        value_df = None
        errors["value"] = repr(exc)

    try:
        volume_df = ranking.volume(index=clean_index, limit=clean_limit)
    except Exception as exc:
        volume_df = None
        errors["volume"] = repr(exc)

    payload = {
        "index": clean_index,
        "limit": clean_limit,
        "gainers": _df_to_items(gainers_df, clean_limit),
        "losers": _df_to_items(losers_df, clean_limit),
        "top_value": _df_to_items(value_df, clean_limit),
        "top_volume": _df_to_items(volume_df, clean_limit),
        "source": "vnstock_data.Insights.ranking",
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        "errors": errors,
    }

    _cache_set(cache_key, payload)
    return payload


def get_top_movers(index: str = "VNINDEX", limit: int = 8) -> dict[str, Any]:
    return get_top_movers_from_cache(index=index, limit=limit)


def get_dashboard_top_movers(index: str = "VNINDEX", limit: int = 8) -> dict[str, Any]:
    return get_top_movers_from_cache(index=index, limit=limit)
