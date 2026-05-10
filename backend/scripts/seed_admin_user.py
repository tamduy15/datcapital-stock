from __future__ import annotations

import uuid

from app.core.security import hash_password
from app.db.duckdb import get_duckdb_connection


def main():
    with get_duckdb_connection() as con:
        existing = con.execute(
            "SELECT id FROM users WHERE lower(username) = 'admin' LIMIT 1"
        ).fetchone()

        if existing:
            print("admin already exists")
            return

        con.execute(
            """
            INSERT INTO users (
              id, full_name, phone, username, password_hash,
              role, expires_at, is_active, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, current_timestamp, current_timestamp)
            """,
            [
                str(uuid.uuid4()),
                "Administrator",
                None,
                "admin",
                hash_password("123456"),
                "admin",
                None,
                True,
            ],
        )
        con.commit()

    print("seeded admin / 123456")


if __name__ == "__main__":
    main()