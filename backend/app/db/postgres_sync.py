from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor


def _load_env() -> None:
    backend_dir = Path(__file__).resolve().parents[2]
    env_path = backend_dir / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    load_dotenv()


def _get_postgres_dsn() -> str:
    _load_env()

    dsn = os.getenv("POSTGRES_DSN")
    if dsn:
        return dsn

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("Missing POSTGRES_DSN or DATABASE_URL")

    return database_url.replace("postgresql+asyncpg://", "postgresql://")


@contextmanager
def get_postgres_connection():
    conn = psycopg2.connect(_get_postgres_dsn(), cursor_factory=RealDictCursor)
    try:
        yield conn
    finally:
        conn.close()
