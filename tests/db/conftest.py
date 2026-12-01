"""Fixtures for P6-00 database verification on a real PostgreSQL 16 server.

TARGET_DB_ADMIN_URL must point to a DISPOSABLE PostgreSQL 16 server (role allowed to CREATE DATABASE),
for example a temporary container: postgresql://bookstore_admin:<pw>@127.0.0.1:55440/postgres
Each test session creates fresh databases named tgt_<db>_<run id> from infra/db/target/*.sql.
Nothing is dropped; never point this at a database that holds real data.
"""
import json
import os
import pathlib
import uuid
from urllib.parse import urlsplit, urlunsplit

import pytest

psycopg = pytest.importorskip("psycopg", reason="psycopg chưa cài (pip install -r infra/db/requirements.txt)")

ROOT = pathlib.Path(__file__).resolve().parents[2]
TARGET_DIR = ROOT / "infra" / "db" / "target"
DATABASES = ["auth_db", "catalog_db", "order_db", "payment_db", "shipping_db", "notification_db"]
EXPECTED = json.loads((TARGET_DIR / "expected_schema.json").read_text(encoding="utf-8"))
CASES = json.loads((TARGET_DIR / "check_cases.json").read_text(encoding="utf-8"))


def db_url(admin_url: str, dbname: str) -> str:
    parts = urlsplit(admin_url.replace("postgresql+psycopg://", "postgresql://"))
    return urlunsplit((parts.scheme, parts.netloc, "/" + dbname, parts.query, parts.fragment))


@pytest.fixture(scope="session")
def admin_url() -> str:
    url = os.getenv("TARGET_DB_ADMIN_URL")
    if not url:
        pytest.skip("TARGET_DB_ADMIN_URL chưa đặt: cần một PostgreSQL 16 tạm có quyền tạo database")
    return url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture(scope="session")
def target_dbs(admin_url):
    run = uuid.uuid4().hex[:8]
    urls = {}
    with psycopg.connect(admin_url, autocommit=True) as conn:
        for db in DATABASES:
            name = f"tgt_{db}_{run}"
            conn.execute(f'CREATE DATABASE "{name}"')
            urls[db] = db_url(admin_url, name)
    for db, url in urls.items():
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute((TARGET_DIR / f"{db}.sql").read_text(encoding="utf-8"))
    return urls


@pytest.fixture
def tx(target_dbs):
    """Connection factory; every connection is rolled back at the end of the test."""
    opened = []

    def _open(db):
        conn = psycopg.connect(target_dbs[db])
        opened.append(conn)
        return conn.cursor()

    yield _open
    for conn in opened:
        conn.rollback()
        conn.close()
