import pytest
from pathlib import Path
import tempfile

from job_bot.db import init_schema, get_connection


@pytest.fixture
def tmp_db(tmp_path):
    db_path = tmp_path / "test.db"
    init_schema(db_path)
    return db_path


@pytest.fixture
def db_conn(tmp_db):
    with get_connection(tmp_db) as conn:
        yield conn
