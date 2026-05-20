from __future__ import annotations

import argparse
import asyncio
import json
import os
import signal
import sys
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import redis
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent
DNSE_SDK_DIR = REPO_DIR / "external_dnse_openapi_sdk" / "python"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if DNSE_SDK_DIR.exists() and str(DNSE_SDK_DIR) not in sys.path:
    sys.path.insert(0, str(DNSE_SDK_DIR))

from dnse import TradingClient


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_env() -> None:
    env_path = BACKEND_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    load_dotenv()


def get_redis() -> redis.Redis:
    redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    return redis.Redis.from_url(redis_url, decode_responses=True)


def safe_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def parse_csv(value: str) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()

    for raw in str(value or "").split(","):
        item = raw.strip().upper()
        if not item or item in seen:
            continue
        seen.add(item)
        output.append(item)

    return output


def to_plain_dict(data: Any) -> dict[str, Any]:
    if data is None:
        return {}

    if isinstance(data, dict):
        return dict(data)

    if is_dataclass(data):
        return asdict(data)

    out: dict[str, Any] = {}

    for key in dir(data):
        if key.startswith("_"):
            continue

        try:
            value = getattr(data, key)
        except Exception:
            continue

        if callable(value):
            continue

        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        elif isinstance(value, list):
            out[key] = [
                to_plain_dict(item)
                if not isinstance(item, (str, int, float, bool))
                else item
                for item in value
            ]

    return out


class DatcapDnseWriter:
    def __init__(
        self,
        *,
        ttl: int = 300,
        secdef_ttl: int = 36 * 60 * 60,
        max_print_per_type: int = 20,
    ) -> None:
        self.redis = get_redis()
        self.ttl = ttl
        self.secdef_ttl = secdef_ttl
        self.max_print_per_type = max_print_per_type
        self.counts: dict[str, int] = {}
        self.last_dedupe: dict[str, str] = {}

    def _count(self, event_type: str) -> int:
        self.counts[event_type] = self.counts.get(event_type, 0) + 1
        return self.counts[event_type]

    def _safe_float(self, value: Any) -> float | None:
        try:
            if value is None:
                return None
            return float(value)
        except Exception:
            return None

    def _safe_int(self, value: Any) -> int | None:
        try:
            if value is None:
                return None
            return int(float(value))
        except Exception:
            return None

    def _normalize_price_scale(self, value: Any) -> float | None:
        raw = self._safe_float(value)
        if raw is None:
            return None

        # vnstock seed có thể là 70700, DNSE realtime dùng 70.7.
        if abs(raw) >= 1000:
            raw = raw / 1000.0

        return round(raw, 4)

    def _is_derivative_symbol(self, symbol: str) -> bool:
        clean = str(symbol or "").strip().upper()

        return (
            clean.startswith("VN30F")
            or clean.startswith("GB05F")
            or clean.startswith("GB10F")
            or clean.startswith("GB20F")
            or clean.startswith("GB30F")
        )

    def _is_index_symbol(self, symbol: str) -> bool:
        clean = str(symbol or "").strip().upper()
        return clean in {"VNINDEX", "VN30", "HNX", "UPCOM", "HNXINDEX", "UPCOMINDEX"}

    def _quantity_multiplier(
        self,
        *,
        symbol: str,
        raw: dict[str, Any] | None = None,
        security: dict[str, Any] | None = None,
    ) -> int:
        """
        DNSE trade/quote feed for equity board quantities is in board units.
        For Vietnamese stock board display in this project, convert to shares by *10.

        Do not apply this multiplier to:
        - derivatives contracts
        - market indices
        """
        clean = str(symbol or "").strip().upper()

        if not clean:
            return 1

        if self._is_index_symbol(clean) or self._is_derivative_symbol(clean):
            return 1

        raw = raw or {}
        security = security or {}

        product_group = str(
            raw.get("productGrpId")
            or raw.get("productGroupId")
            or security.get("product_group_id")
            or security.get("productGrpId")
            or ""
        ).upper()

        security_group = str(
            raw.get("securityGroupId")
            or security.get("security_group_id")
            or security.get("securityGroupId")
            or ""
        ).upper()

        instrument_type = str(
            raw.get("type")
            or raw.get("instrumentType")
            or security.get("type")
            or security.get("instrument_type")
            or ""
        ).upper()

        if "FUT" in product_group or "FUT" in security_group or "FUT" in instrument_type:
            return 1

        return 10

    def _normalize_quantity(
        self,
        value: Any,
        *,
        symbol: str,
        raw: dict[str, Any] | None = None,
        security: dict[str, Any] | None = None,
    ) -> int | None:
        quantity = self._safe_int(value)

        if quantity is None:
            return None

        return quantity * self._quantity_multiplier(
            symbol=symbol,
            raw=raw,
            security=security,
        )
    def _parse_time(self, value: Any) -> str:
        if value is None:
            return now_iso()

        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(
                float(value),
                tz=timezone.utc,
            ).isoformat(timespec="seconds")

        text = str(value).strip()
        if not text:
            return now_iso()

        for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
            try:
                return (
                    datetime.strptime(text, fmt)
                    .replace(tzinfo=timezone.utc)
                    .isoformat(timespec="seconds")
                )
            except Exception:
                pass

        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.isoformat(timespec="seconds")
        except Exception:
            return now_iso()

    def _get_json(self, key: str) -> dict[str, Any]:
        raw = self.redis.get(key)
        if not raw:
            return {}

        try:
            obj = json.loads(raw)
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}

    def _set_json(self, key: str, payload: dict[str, Any], ttl: int | None = None) -> None:
        self.redis.setex(key, ttl or self.ttl, safe_json(payload))

    def _merge_keep_existing_when_none(
        self,
        existing: dict[str, Any],
        patch: dict[str, Any],
    ) -> dict[str, Any]:
        output = dict(existing)

        for key, value in patch.items():
            if value is not None:
                output[key] = value
            elif key not in output:
                output[key] = value

        return output

    def _dedupe(self, key: str, payload: dict[str, Any]) -> bool:
        token = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)

        if self.last_dedupe.get(key) == token:
            return False

        self.last_dedupe[key] = token
        return True

    def _level(
        self,
        items: Any,
        index: int,
        field: str,
        *,
        symbol: str = "",
        raw: dict[str, Any] | None = None,
        security: dict[str, Any] | None = None,
    ) -> float | int | None:
        if not isinstance(items, list) or len(items) <= index:
            return None

        item = items[index]
        if not isinstance(item, dict):
            item = to_plain_dict(item)

        value = item.get(field)

        if field == "quantity":
            return self._normalize_quantity(
                value,
                symbol=symbol,
                raw=raw,
                security=security,
            )

        return self._safe_float(value)

    def _print(self, event_type: str, payload: dict[str, Any]) -> None:
        count = self._count(event_type)

        if count <= self.max_print_per_type or count % 100 == 0:
            print(
                {
                    "provider": "dnse",
                    "event_type": event_type,
                    "count": count,
                    **payload,
                },
                flush=True,
            )

    def _security_key(self, symbol: str) -> str:
        return f"dc:security:{symbol}"

    def _quote_key(self, symbol: str) -> str:
        return f"dc:quote:{symbol}"

    def _index_key(self, symbol: str) -> str:
        return f"dc:index:{symbol}"

    def _read_security(self, symbol: str) -> dict[str, Any]:
        return self._get_json(self._security_key(symbol))

    def _compute_change(
        self,
        *,
        price: float | None,
        reference_price: float | None,
        existing: dict[str, Any],
    ) -> tuple[float | None, float | None]:
        if price is not None and reference_price not in (None, 0):
            change = price - reference_price
            change_pct = change / reference_price * 100.0
            return change, change_pct

        existing_change = self._safe_float(
            existing.get("change")
            if existing.get("change") is not None
            else existing.get("change_value")
        )
        existing_change_pct = self._safe_float(existing.get("change_pct"))

        return existing_change, existing_change_pct

    def write(self, event_type: str, data: Any) -> None:
        try:
            if event_type == "sec_def":
                self.write_sec_def(data)
            elif event_type == "market_index":
                self.write_market_index(data)
            elif event_type == "trade":
                self.write_trade(data)
            elif event_type == "trade_extra":
                self.write_trade_extra(data)
            elif event_type == "quote":
                self.write_quote(data)
            elif event_type == "ohlc":
                self.write_ohlc(data)
            else:
                self.write_audit(event_type, data)
        except Exception as exc:
            payload = {
                "event_type": event_type,
                "error": repr(exc),
                "data_type": type(data).__name__,
                "data_repr": repr(data)[:3000],
                "written_at": now_iso(),
            }
            self._set_json(f"dc:audit:dnse:last:error:{event_type}", payload)
            print({"provider": "dnse", "callback_error": payload}, flush=True)

    def write_audit(self, event_type: str, data: Any) -> None:
        payload = to_plain_dict(data)
        payload["_audit_event_type"] = event_type
        payload["_audit_written_at"] = now_iso()

        self._set_json(f"dc:audit:dnse:last:{event_type}", payload)
        self._print(
            event_type,
            {
                "symbol": payload.get("symbol") or payload.get("indexName"),
            },
        )

    def write_sec_def(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("symbol") or "").strip().upper()

        if not symbol:
            return

        reference_price = self._normalize_price_scale(raw.get("basicPrice"))
        ceiling_price = self._normalize_price_scale(raw.get("ceilingPrice"))
        floor_price = self._normalize_price_scale(raw.get("floorPrice"))

        security_payload = {
            "symbol": symbol,
            "exchange": raw.get("marketId"),
            "board_id": raw.get("boardId"),
            "isin": raw.get("isin"),
            "product_group_id": raw.get("productGrpId"),
            "security_group_id": raw.get("securityGroupId"),
            "reference_price": reference_price,
            "basic_price": reference_price,
            "ceiling_price": ceiling_price,
            "floor_price": floor_price,
            "open_interest_quantity": self._safe_int(raw.get("openInterestQuantity")),
            "security_status": raw.get("securityStatus"),
            "symbol_admin_status_code": raw.get("symbolAdminStatusCode"),
            "symbol_trading_method_status_code": raw.get("symbolTradingMethodStatusCode"),
            "symbol_trading_sanction_status_code": raw.get("symbolTradingSanctionStatusCode"),
            "listing_date": raw.get("listingDate"),
            "final_trade_date": raw.get("finalTradeDate"),
            "snapshot_time": now_iso(),
            "updated_at": now_iso(),
            "source": "dnse_sec_def_ws",
        }

        quote_key = self._quote_key(symbol)
        quote_existing = self._get_json(quote_key)

        price = self._safe_float(
            quote_existing.get("last_price")
            if quote_existing.get("last_price") is not None
            else quote_existing.get("price")
        )

        change, change_pct = self._compute_change(
            price=price,
            reference_price=reference_price,
            existing=quote_existing,
        )

        quote_patch = {
            "symbol": symbol,
            "exchange": security_payload.get("exchange"),
            "board_id": security_payload.get("board_id"),
            "isin": security_payload.get("isin"),
            "reference_price": reference_price,
            "basic_price": reference_price,
            "ceiling_price": ceiling_price,
            "floor_price": floor_price,
            "change": change,
            "change_value": change,
            "change_pct": change_pct,
            "security_status": security_payload.get("security_status"),
            "secdef_snapshot_time": security_payload.get("snapshot_time"),
            "source_security": "dnse_sec_def_ws",
            "updated_at": now_iso(),
        }

        if not self._dedupe(
            f"dc:security:{symbol}:sec_def",
            {
                "reference_price": reference_price,
                "ceiling_price": ceiling_price,
                "floor_price": floor_price,
                "security_status": security_payload.get("security_status"),
            },
        ):
            return

        self._set_json(self._security_key(symbol), security_payload, ttl=self.secdef_ttl)
        self._set_json(
            quote_key,
            self._merge_keep_existing_when_none(quote_existing, quote_patch),
        )
        self._set_json(
            f"dc:audit:dnse:sec_def:{symbol}",
            {
                "raw": raw,
                "security": security_payload,
                "quote_patch": quote_patch,
            },
            ttl=self.secdef_ttl,
        )

        self._print(
            "sec_def",
            {
                "symbol": symbol,
                "reference_price": reference_price,
                "ceiling_price": ceiling_price,
                "floor_price": floor_price,
            },
        )

    def write_market_index(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("indexName") or "").strip().upper()

        if not symbol:
            return

        key = self._index_key(symbol)
        existing = self._get_json(key)

        price = self._safe_float(raw.get("valueIndexes"))
        reference_price = self._safe_float(raw.get("priorValueIndexes"))
        change = self._safe_float(raw.get("changedValue"))
        change_pct = self._safe_float(raw.get("changedRatio"))

        if price is not None and reference_price not in (None, 0):
            change = price - reference_price
            change_pct = change / reference_price * 100.0

        payload = {
            "symbol": symbol,
            "name": existing.get("name") or symbol,
            "price": price,
            "last_price": price,
            "reference_price": reference_price,
            "change": change,
            "change_value": change,
            "change_pct": change_pct,

            # DNSE market_index không có open.
            # Giữ open đã seed từ vnstock, không ghi đè về null.
            "open": existing.get("open"),
            "source_open": existing.get("source_open"),
            "index_open_seed_time": existing.get("index_open_seed_time"),

            "high": self._safe_float(raw.get("highestValueIndexes")),
            "low": self._safe_float(raw.get("lowestValueIndexes")),
            "volume": self._safe_int(raw.get("totalVolumeTraded")),
            "value": self._safe_float(raw.get("grossTradeAmount")),
            "matched_volume": self._safe_int(raw.get("contauctAccTrdVol")),
            "matched_value": self._safe_float(raw.get("contauctAccTrdVal")),
            "putthrough_volume": self._safe_int(raw.get("blkTrdAccTrdVol")),
            "putthrough_value": self._safe_float(raw.get("blkTrdAccTrdVal")),
            "advances": self._safe_int(raw.get("fluctuationUpIssueCount")),
            "declines": self._safe_int(raw.get("fluctuationDownIssueCount")),
            "unchanged": self._safe_int(raw.get("fluctuationSteadinessIssueCount")),
            "ceilings": self._safe_int(raw.get("fluctuationUpperLimitIssueCount")),
            "floors": self._safe_int(raw.get("fluctuationLowerLimitIssueCount")),
            "market_id": raw.get("marketId"),
            "market_index_class": raw.get("marketIndexClass"),
            "index_type_code": raw.get("indexTypeCode"),
            "trading_session_id": raw.get("tradingSessionId"),
            "snapshot_time": self._parse_time(raw.get("transactTime") or raw.get("receivedAt")),
            "updated_at": now_iso(),
            "source": "dnse_market_index_ws",
        }

        if not self._dedupe(
            key,
            {
                "price": payload.get("price"),
                "change": payload.get("change"),
                "change_pct": payload.get("change_pct"),
                "volume": payload.get("volume"),
                "snapshot_time": payload.get("snapshot_time"),
            },
        ):
            return

        self._set_json(key, payload)
        self._set_json(
            f"dc:audit:dnse:index:{symbol}",
            {
                "raw": raw,
                "payload": payload,
            },
        )

        self._print(
            "market_index",
            {
                "symbol": symbol,
                "price": payload.get("price"),
                "change_pct": payload.get("change_pct"),
                "open": payload.get("open"),
                "snapshot_time": payload.get("snapshot_time"),
            },
        )

    def _write_trade_like(self, data: Any, *, event_source: str) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("symbol") or "").strip().upper()

        if not symbol:
            return

        key = self._quote_key(symbol)
        existing = self._get_json(key)
        security = self._read_security(symbol)

        price = self._safe_float(raw.get("price"))
        reference_price = (
            self._normalize_price_scale(security.get("reference_price"))
            or self._normalize_price_scale(existing.get("reference_price"))
            or self._normalize_price_scale(raw.get("basicPrice"))
        )

        change, change_pct = self._compute_change(
            price=price,
            reference_price=reference_price,
            existing=existing,
        )

        patch = {
            "symbol": symbol,
            "exchange": raw.get("marketId") or existing.get("exchange") or security.get("exchange"),
            "board_id": raw.get("boardId") or existing.get("board_id") or security.get("board_id"),
            "isin": raw.get("isin") or existing.get("isin") or security.get("isin"),
            "price": price,
            "last_price": price,
            "reference_price": reference_price,
            "basic_price": reference_price,
            "ceiling_price": self._normalize_price_scale(security.get("ceiling_price")) or self._normalize_price_scale(existing.get("ceiling_price")),
            "floor_price": self._normalize_price_scale(security.get("floor_price")) or self._normalize_price_scale(existing.get("floor_price")),
            "change": change,
            "change_value": change,
            "change_pct": change_pct,
            "last_volume": self._normalize_quantity(
                raw.get("quantity"),
                symbol=symbol,
                raw=raw,
                security=security,
            ),
            "volume": self._normalize_quantity(
                raw.get("totalVolumeTraded"),
                symbol=symbol,
                raw=raw,
                security=security,
            ),
            "value": self._safe_float(raw.get("grossTradeAmount")),
            "open": self._safe_float(raw.get("openPrice")) or self._safe_float(existing.get("open")),
            "high": self._safe_float(raw.get("highestPrice")) or self._safe_float(existing.get("high")),
            "low": self._safe_float(raw.get("lowestPrice")) or self._safe_float(existing.get("low")),
            "average_price": self._safe_float(raw.get("avgPrice")) or self._safe_float(existing.get("average_price")),
            "side": raw.get("side") or existing.get("side"),
            "trading_session_id": raw.get("tradingSessionId") or existing.get("trading_session_id"),
            "snapshot_time": self._parse_time(raw.get("time") or raw.get("receivedAt")),
            "updated_at": now_iso(),
            "source": event_source,
            "quantity_multiplier": self._quantity_multiplier(
                symbol=symbol,
                raw=raw,
                security=security,
            ),
        }

        if not self._dedupe(
            f"{key}:{event_source}",
            {
                "price": patch.get("price"),
                "reference_price": patch.get("reference_price"),
                "change": patch.get("change"),
                "change_pct": patch.get("change_pct"),
                "volume": patch.get("volume"),
                "last_volume": patch.get("last_volume"),
                "snapshot_time": patch.get("snapshot_time"),
            },
        ):
            return

        payload = self._merge_keep_existing_when_none(existing, patch)

        self._set_json(key, payload)
        self._set_json(
            f"dc:audit:dnse:{event_source}:{symbol}",
            {
                "raw": raw,
                "security": security,
                "patch": patch,
                "payload": payload,
            },
        )

        self._print(
            "trade" if event_source == "dnse_trade_ws" else "trade_extra",
            {
                "symbol": symbol,
                "price": patch.get("price"),
                "reference_price": patch.get("reference_price"),
                "change_pct": patch.get("change_pct"),
                "volume": patch.get("volume"),
                "snapshot_time": patch.get("snapshot_time"),
            },
        )

    def write_trade(self, data: Any) -> None:
        self._write_trade_like(data, event_source="dnse_trade_ws")

    def write_trade_extra(self, data: Any) -> None:
        self._write_trade_like(data, event_source="dnse_trade_extra_ws")

    def write_quote(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("symbol") or "").strip().upper()

        if not symbol:
            return

        key = self._quote_key(symbol)
        existing = self._get_json(key)
        security = self._read_security(symbol)

        bid = raw.get("bid") if isinstance(raw.get("bid"), list) else []
        offer = raw.get("offer") if isinstance(raw.get("offer"), list) else []

        patch = {
            "symbol": symbol,
            "exchange": raw.get("marketId") or existing.get("exchange") or security.get("exchange"),
            "board_id": raw.get("boardId") or existing.get("board_id") or security.get("board_id"),
            "isin": raw.get("isin") or existing.get("isin") or security.get("isin"),

            "reference_price": self._normalize_price_scale(security.get("reference_price")) or self._normalize_price_scale(existing.get("reference_price")),
            "basic_price": self._normalize_price_scale(security.get("basic_price")) or self._normalize_price_scale(existing.get("basic_price")),
            "ceiling_price": self._normalize_price_scale(security.get("ceiling_price")) or self._normalize_price_scale(existing.get("ceiling_price")),
            "floor_price": self._normalize_price_scale(security.get("floor_price")) or self._normalize_price_scale(existing.get("floor_price")),

            "bid_price_1": self._level(bid, 0, "price"),
            "bid_volume_1": self._level(bid, 0, "quantity", symbol=symbol, raw=raw, security=security),
            "bid_vol_1": self._level(bid, 0, "quantity", symbol=symbol, raw=raw, security=security),
            "bid_price_2": self._level(bid, 1, "price"),
            "bid_volume_2": self._level(bid, 1, "quantity", symbol=symbol, raw=raw, security=security),
            "bid_vol_2": self._level(bid, 1, "quantity", symbol=symbol, raw=raw, security=security),
            "bid_price_3": self._level(bid, 2, "price"),
            "bid_volume_3": self._level(bid, 2, "quantity", symbol=symbol, raw=raw, security=security),
            "bid_vol_3": self._level(bid, 2, "quantity", symbol=symbol, raw=raw, security=security),

            "ask_price_1": self._level(offer, 0, "price"),
            "ask_volume_1": self._level(offer, 0, "quantity", symbol=symbol, raw=raw, security=security),
            "ask_vol_1": self._level(offer, 0, "quantity", symbol=symbol, raw=raw, security=security),
            "ask_price_2": self._level(offer, 1, "price"),
            "ask_volume_2": self._level(offer, 1, "quantity", symbol=symbol, raw=raw, security=security),
            "ask_vol_2": self._level(offer, 1, "quantity", symbol=symbol, raw=raw, security=security),
            "ask_price_3": self._level(offer, 2, "price"),
            "ask_volume_3": self._level(offer, 2, "quantity", symbol=symbol, raw=raw, security=security),
            "ask_vol_3": self._level(offer, 2, "quantity", symbol=symbol, raw=raw, security=security),

            "total_bid_volume": self._normalize_quantity(
                raw.get("totalBidQtty"),
                symbol=symbol,
                raw=raw,
                security=security,
            ),
            "total_ask_volume": self._normalize_quantity(
                raw.get("totalOfferQtty"),
                symbol=symbol,
                raw=raw,
                security=security,
            ),

            "total_bid_volume": self._safe_int(raw.get("totalBidQtty")),
            "total_ask_volume": self._safe_int(raw.get("totalOfferQtty")),
            "snapshot_time": self._parse_time(raw.get("time") or raw.get("receivedAt")),
            "updated_at": now_iso(),
            "source_orderbook": "dnse_quote_ws",
            "quantity_multiplier": self._quantity_multiplier(
                symbol=symbol,
                raw=raw,
                security=security,
            ),
        }

        if not self._dedupe(
            f"{key}:quote",
            {
                "bid_price_1": patch.get("bid_price_1"),
                "bid_volume_1": patch.get("bid_volume_1"),
                "ask_price_1": patch.get("ask_price_1"),
                "ask_volume_1": patch.get("ask_volume_1"),
                "total_bid_volume": patch.get("total_bid_volume"),
                "total_ask_volume": patch.get("total_ask_volume"),
                "snapshot_time": patch.get("snapshot_time"),
            },
        ):
            return

        payload = self._merge_keep_existing_when_none(existing, patch)

        self._set_json(key, payload)
        self._set_json(
            f"dc:audit:dnse:quote:{symbol}",
            {
                "raw": raw,
                "security": security,
                "patch": patch,
                "payload": payload,
            },
        )

        self._print(
            "quote",
            {
                "symbol": symbol,
                "bid_price_1": patch.get("bid_price_1"),
                "ask_price_1": patch.get("ask_price_1"),
                "reference_price": patch.get("reference_price"),
                "snapshot_time": patch.get("snapshot_time"),
            },
        )

    def write_ohlc(self, data: Any) -> None:
        raw = to_plain_dict(data)
        symbol = str(raw.get("symbol") or "").strip().upper()
        resolution = str(raw.get("resolution") or "").strip()

        if not symbol or not resolution:
            return

        payload = {
            "symbol": symbol,
            "resolution": resolution,
            "type": raw.get("type"),
            "time": self._safe_int(raw.get("time")),
            "open": self._safe_float(raw.get("open")),
            "high": self._safe_float(raw.get("high")),
            "low": self._safe_float(raw.get("low")),
            "close": self._safe_float(raw.get("close")),
            "volume": self._safe_int(raw.get("volume")),
            "last_updated": self._safe_int(raw.get("lastUpdated")),
            "snapshot_time": self._parse_time(
                raw.get("lastUpdated") or raw.get("receivedAt") or raw.get("time")
            ),
            "updated_at": now_iso(),
            "source": "dnse_ohlc_ws",
        }

        key = f"dc:ohlc_live:{symbol}:{resolution}"

        if not self._dedupe(
            key,
            {
                "time": payload.get("time"),
                "open": payload.get("open"),
                "high": payload.get("high"),
                "low": payload.get("low"),
                "close": payload.get("close"),
                "volume": payload.get("volume"),
                "last_updated": payload.get("last_updated"),
            },
        ):
            return

        self._set_json(key, payload)
        self._set_json(
            f"dc:audit:dnse:ohlc:{symbol}:{resolution}",
            {
                "raw": raw,
                "payload": payload,
            },
        )

        self._print(
            "ohlc",
            {
                "symbol": symbol,
                "resolution": resolution,
                "close": payload.get("close"),
                "volume": payload.get("volume"),
                "snapshot_time": payload.get("snapshot_time"),
            },
        )


def safe_callback(name: str, writer: DatcapDnseWriter):
    def _inner(data: Any) -> None:
        writer.write(name, data)

    return _inner


async def main() -> None:
    parser = argparse.ArgumentParser(description="Datcap DNSE market stream v2")
    parser.add_argument("--symbols", default="FPT,HPG,SSI,VIX,MBB,TCB,VND,VIC")
    parser.add_argument("--ohlc-symbols", default="FPT,HPG,VN30,VN30F1M")
    parser.add_argument("--indices", default="VNINDEX,VN30,HNX,UPCOM")
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--encoding", default="")
    parser.add_argument("--board-id", default="G1")
    parser.add_argument("--resolution", default="1")
    parser.add_argument("--ttl", type=int, default=300)
    parser.add_argument("--secdef-ttl", type=int, default=36 * 60 * 60)

    parser.add_argument("--no-sec-def", action="store_true")
    parser.add_argument("--no-trade", action="store_true")
    parser.add_argument("--trade-extra", action="store_true")
    parser.add_argument("--no-quote", action="store_true")
    parser.add_argument("--no-ohlc", action="store_true")
    parser.add_argument("--no-index", action="store_true")
    args = parser.parse_args()

    load_env()

    api_key = os.getenv("DNSE_API_KEY")
    api_secret = os.getenv("DNSE_API_SECRET")
    ws_url = os.getenv("DNSE_WS_URL", "wss://ws-openapi.dnse.com.vn")
    encoding = args.encoding or os.getenv("DNSE_WS_ENCODING", "msgpack")

    if not api_key or not api_secret:
        raise RuntimeError("Missing DNSE_API_KEY or DNSE_API_SECRET in backend/.env")

    symbols = parse_csv(args.symbols)
    ohlc_symbols = parse_csv(args.ohlc_symbols)
    indices = parse_csv(args.indices)

    writer = DatcapDnseWriter(ttl=args.ttl, secdef_ttl=args.secdef_ttl)

    client = TradingClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url=ws_url,
        encoding=encoding,
    )

    stop_event = asyncio.Event()

    def stop() -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop)
        except NotImplementedError:
            pass

    print(
        {
            "provider": "dnse",
            "service": "market_stream_v2",
            "ws_url": ws_url,
            "encoding": encoding,
            "symbols": symbols,
            "symbol_count": len(symbols),
            "ohlc_symbols": ohlc_symbols,
            "indices": indices,
            "board_id": args.board_id,
            "resolution": args.resolution,
            "seconds": args.seconds,
            "started_at": now_iso(),
        },
        flush=True,
    )

    await client.connect()
    print({"provider": "dnse", "status": "connected"}, flush=True)

    if not args.no_sec_def and symbols:
        print({"provider": "dnse", "subscribe": "sec_def", "symbols": symbols}, flush=True)
        await client.subscribe_sec_def(
            symbols,
            on_sec_def=safe_callback("sec_def", writer),
            encoding=encoding,
            board_id=args.board_id,
        )

    if not args.no_trade and symbols:
        print({"provider": "dnse", "subscribe": "trade", "symbols": symbols}, flush=True)
        await client.subscribe_trades(
            symbols,
            on_trade=safe_callback("trade", writer),
            encoding=encoding,
            board_id=args.board_id,
        )

    if args.trade_extra and symbols:
        print({"provider": "dnse", "subscribe": "trade_extra", "symbols": symbols}, flush=True)
        await client.subscribe_trade_extra(
            symbols,
            on_trade_extra=safe_callback("trade_extra", writer),
            encoding=encoding,
            board_id=args.board_id,
        )

    if not args.no_quote and symbols:
        print({"provider": "dnse", "subscribe": "quote", "symbols": symbols}, flush=True)
        await client.subscribe_quotes(
            symbols,
            on_quote=safe_callback("quote", writer),
            encoding=encoding,
            board_id=args.board_id,
        )

    if not args.no_ohlc and ohlc_symbols:
        print(
            {
                "provider": "dnse",
                "subscribe": "ohlc",
                "symbols": ohlc_symbols,
                "resolution": args.resolution,
            },
            flush=True,
        )
        await client.subscribe_ohlc(
            ohlc_symbols,
            resolution=args.resolution,
            on_ohlc=safe_callback("ohlc", writer),
            encoding=encoding,
        )

    if not args.no_index and indices:
        for index_name in indices:
            print(
                {
                    "provider": "dnse",
                    "subscribe": "market_index",
                    "symbol": index_name,
                },
                flush=True,
            )
            await client.subscribe_market_index(
                market_index=index_name,
                on_market_index=safe_callback("market_index", writer),
                encoding=encoding,
            )

    try:
        if args.seconds and args.seconds > 0:
            await asyncio.wait_for(stop_event.wait(), timeout=args.seconds)
        else:
            while not stop_event.is_set():
                await asyncio.sleep(1)
    except asyncio.TimeoutError:
        pass
    finally:
        print(
            {
                "provider": "dnse",
                "status": "disconnecting",
                "counts": writer.counts,
                "stopped_at": now_iso(),
            },
            flush=True,
        )
        await client.disconnect()
        print({"provider": "dnse", "status": "disconnected"}, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
