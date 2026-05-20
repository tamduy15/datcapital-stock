from contextlib import contextmanager
from threading import RLock

import duckdb

from app.core.config import get_settings


_DUCKDB_LOCK = RLock()


@contextmanager
def get_duckdb_connection():
    settings = get_settings()

    with _DUCKDB_LOCK:
        con = duckdb.connect(settings.duckdb_path)
        try:
            try:
                con.execute("PRAGMA threads=1")
            except Exception:
                pass

            yield con
        finally:
            con.close()