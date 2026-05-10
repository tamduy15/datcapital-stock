from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.config import get_settings


def _snapshot_dir() -> Path:
    settings = get_settings()
    base_dir = Path(settings.duckdb_path).parent
    path = base_dir / "snapshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read_json_file(path: Path, fallback: Any) -> Any:
    if not path.exists():
        return fallback

    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return fallback


def _write_json_file(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")

    with tmp_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, separators=(",", ":"))

    tmp_path.replace(path)


def get_dashboard_top_movers_snapshot(
    index: str | None = None,
    limit: int = 8,
) -> dict:
    market_index = (index or "VNINDEX").upper().strip()

    fallback = {
        "index": market_index,
        "limit": limit,
        "gainers": [],
        "losers": [],
        "top_value": [],
        "top_volume": [],
    }

    path = _snapshot_dir() / "dashboard_top_movers.json"
    payload = _read_json_file(path, fallback)

    if not isinstance(payload, dict):
        return fallback

    by_index = payload.get("by_index")
    if isinstance(by_index, dict):
        data = by_index.get(market_index) or by_index.get("VNINDEX")
        if isinstance(data, dict):
            return {
                "index": data.get("index") or market_index,
                "limit": limit,
                "gainers": list(data.get("gainers") or [])[:limit],
                "losers": list(data.get("losers") or [])[:limit],
                "top_value": list(data.get("top_value") or [])[:limit],
                "top_volume": list(data.get("top_volume") or [])[:limit],
            }

    return fallback


def write_dashboard_top_movers_snapshot(payload: dict) -> None:
    path = _snapshot_dir() / "dashboard_top_movers.json"
    _write_json_file(path, payload)
