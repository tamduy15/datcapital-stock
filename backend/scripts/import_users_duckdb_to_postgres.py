from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

from app.db.duckdb import get_duckdb_connection
from app.db.repos.user_postgres_repo import upsert_user


CANDIDATE_TABLES = [
    "users",
    "user",
    "auth_users",
    "app_users",
]


def _safe_text(value: Any) -> str | None:
    if value is None:
        return None

    text_value = str(value).strip()
    return text_value or None


def _safe_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default

    if isinstance(value, bool):
        return value

    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "active"}

    return bool(value)


def _table_exists(con, table_name: str) -> bool:
    row = con.execute(
        """
        SELECT COUNT(*)
        FROM information_schema.tables
        WHERE table_name = ?
        """,
        [table_name],
    ).fetchone()

    return bool(row and row[0])


def _get_columns(con, table_name: str) -> list[str]:
    rows = con.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = ?
        ORDER BY ordinal_position
        """,
        [table_name],
    ).fetchall()

    return [str(row[0]) for row in rows]


def _pick(row: dict[str, Any], names: list[str]) -> Any:
    for name in names:
        if name in row and row.get(name) is not None:
            return row.get(name)
    return None


def load_users_from_duckdb() -> tuple[str | None, list[dict[str, Any]]]:
    with get_duckdb_connection() as con:
        for table_name in CANDIDATE_TABLES:
            if not _table_exists(con, table_name):
                continue

            columns = _get_columns(con, table_name)
            print(f"Found table: {table_name}")
            print(f"Columns: {columns}")

            result = con.execute(f"SELECT * FROM {table_name}")
            result_columns = [desc[0] for desc in result.description]
            raw_rows = [dict(zip(result_columns, row)) for row in result.fetchall()]

            users: list[dict[str, Any]] = []

            for raw in raw_rows:
                username = _safe_text(_pick(raw, ["username", "user_name", "login"]))
                password_hash = _safe_text(
                    _pick(raw, ["password_hash", "hashed_password", "password"])
                )

                if not username or not password_hash:
                    continue

                user_id = _safe_text(_pick(raw, ["id", "user_id"])) or str(uuid4())

                users.append(
                    {
                        "user_id": user_id,
                        "username": username,
                        "password_hash": password_hash,
                        "full_name": _safe_text(_pick(raw, ["full_name", "name", "display_name"])),
                        "phone": _safe_text(_pick(raw, ["phone", "phone_number", "mobile"])),
                        "email": _safe_text(_pick(raw, ["email"])),
                        "role": _safe_text(_pick(raw, ["role"])) or "customer",
                        "expires_at": _pick(raw, ["expires_at", "expired_at", "expiry_date"]),
                        "is_active": _safe_bool(_pick(raw, ["is_active", "active"]), default=True),
                    }
                )

            return table_name, users

    return None, []


async def main() -> None:
    table_name, users = load_users_from_duckdb()

    if not table_name:
        print("No user table found in DuckDB")
        return

    imported = 0

    for user in users:
        await upsert_user(
            user_id=user["user_id"],
            username=user["username"],
            password_hash=user["password_hash"],
            full_name=user["full_name"],
            phone=user["phone"],
            email=user["email"],
            role=user["role"],
            expires_at=user["expires_at"],
            is_active=user["is_active"],
        )
        imported += 1

    print(f"Source table: {table_name}")
    print(f"Users built: {len(users)}")
    print(f"Users imported: {imported}")


if __name__ == "__main__":
    asyncio.run(main())