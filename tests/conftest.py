import os
from pathlib import Path

import psycopg
import pytest


@pytest.fixture
def conn():
    # A separate database: the tests truncate tables.
    url = os.environ["DATABASE_URL"]
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS retail_test WITH (FORCE)")
        admin.execute("CREATE DATABASE retail_test")
    with psycopg.connect(url, dbname="retail_test") as connection:
        connection.execute(Path("sql/001_raw.sql").read_text())
        connection.commit()
        yield connection
