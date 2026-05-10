from pathlib import Path
from app.db.duckdb import get_duckdb_connection

SCHEMA_PATH = Path("app/db/schema.sql")


def main() -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_duckdb_connection() as con:
        con.execute(sql)
    print("Initialized DuckDB schema successfully.")


if __name__ == "__main__":
    main()