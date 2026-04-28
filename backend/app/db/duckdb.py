from contextlib import contextmanager
import duckdb
from app.core.config import get_settings


@contextmanager
def get_duckdb_connection():
    settings = get_settings()
    con = duckdb.connect(settings.duckdb_path)
    try:
        yield con
    finally:
        con.close()