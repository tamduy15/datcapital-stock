from __future__ import annotations

import json
from pathlib import Path

from app.core.config import get_settings
from app.db.duckdb import get_duckdb_connection


def main() -> None:
    settings = get_settings()
    out_path = Path(settings.duckdb_path).parent / "watchlists.local.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if out_path.exists():
        with out_path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
    else:
        payload = {"users": {}}

    payload.setdefault("users", {})

    with get_duckdb_connection() as con:
        rows = con.execute("""
            SELECT user_id, symbol, created_at
            FROM watchlists
            ORDER BY user_id, created_at DESC, symbol ASC
        """).fetchall()

    for user_id, symbol, _created_at in rows:
        uid = str(user_id)
        clean_symbol = str(symbol or "").strip().upper()
        if not clean_symbol:
            continue

        user = payload["users"].setdefault(uid, {})
        symbols = user.setdefault("symbols", [])

        if clean_symbol not in symbols:
            symbols.append(clean_symbol)

    tmp_path = out_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)

    tmp_path.replace(out_path)

    print(f"Imported {len(rows)} rows into {out_path}")
    print(f"Users: {len(payload['users'])}")


if __name__ == "__main__":
    main()
