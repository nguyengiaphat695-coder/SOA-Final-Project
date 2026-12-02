"""P6-00: Alembic histories — static safety checks and an upgrade/downgrade round trip on real PostgreSQL 16."""
import os
import pathlib
import re
import subprocess
import sys
import uuid

import pytest

from .conftest import ROOT, db_url, psycopg

SERVICES = {"auth-service": "auth_db", "catalog-service": "catalog_db", "order-service": "order_db",
            "payment-service": "payment_db", "shipping-service": "shipping_db", "notification-service": "notification_db"}
HEADS = {s: ("0001_initial" if s == "notification-service" else "0002_expand") for s in SERVICES}
HEADS["auth-service"] = "0003_contract"      # P6-02: Backfill + Contract for auth_db (N-09)
HEADS["catalog-service"] = "0003_contract"   # P6-03: Backfill + Contract for catalog_db (N-09)
HEADS["order-service"] = "0003_contract"     # P6-04: Backfill + Contract for order_db (N-09)
HEADS["payment-service"] = "0003_contract"   # P6-05: Backfill + Contract for payment_db (N-09)
HEADS["shipping-service"] = "0003_contract"  # P6-06: contract on an empty shipping_db


def test_notification_initial_revision_is_the_target_schema():
    rev = (ROOT / "services/notification-service/migrations/sql/0001_initial.sql").read_text(encoding="utf-8")
    assert rev == (ROOT / "infra/db/target/notification_db.sql").read_text(encoding="utf-8")


@pytest.mark.parametrize("svc", [s for s in SERVICES if s != "notification-service"])
def test_expand_revision_is_additive_only(svc):
    sql = (ROOT / f"services/{svc}/migrations/sql/0002_expand.sql").read_text(encoding="utf-8")
    baseline = (ROOT / f"services/{svc}/migrations/sql/0001_baseline.sql").read_text(encoding="utf-8")
    existing = set(re.findall(r"CREATE TABLE public\.(\w+)", baseline))
    body = "\n".join(l for l in sql.splitlines() if not l.startswith("--"))
    statements = [s.strip() for s in re.split(r";\s*\n(?=(?:CREATE|ALTER|COMMENT|DROP|UPDATE|DELETE|INSERT|TRUNCATE)\b|\s*$)", body) if s.strip()]
    for stmt in statements:   # every statement must be additive: CREATE ..., COMMENT ..., ALTER TABLE ... ADD COLUMN
        assert re.match(r"(CREATE (FUNCTION|TABLE|INDEX|UNIQUE INDEX|TRIGGER)|COMMENT ON TABLE|ALTER TABLE \w+ ADD COLUMN)\b", stmt), stmt[:80]
    for table, rest in re.findall(r"ALTER TABLE (\w+) (.*?);", sql):
        assert table in existing and re.fullmatch(r"ADD COLUMN \w+ [\w() ]+", rest), (table, rest)
        assert not re.search(r"\b(NOT NULL|DEFAULT|REFERENCES|CHECK|UNIQUE)\b", rest), rest
    created = set(re.findall(r"CREATE TABLE (\w+) \(", sql))
    assert not created & existing
    for stmt in re.findall(r"CREATE (?:UNIQUE )?INDEX \w+ ON (\w+)|CREATE TRIGGER \w+ .*? ON (\w+)", sql):
        assert (stmt[0] or stmt[1]) in created, "index/trigger on an existing table is a contract step"


def _alembic(svc, url, *args):
    env = dict(os.environ, MIGRATION_DATABASE_URL=url.replace("postgresql://", "postgresql+psycopg://"))
    env.pop("MIGRATION_EXPECTED_DB", None)
    return subprocess.run([sys.executable, "-m", "alembic", "-c", str(ROOT / f"services/{svc}/alembic.ini"), *args],
                          capture_output=True, text=True, encoding="utf-8", env=env)


def _tables(url):
    with psycopg.connect(url) as c:
        return {r[0] for r in c.execute("select tablename from pg_tables where schemaname = 'public' and tablename <> 'alembic_version'")}


@pytest.mark.parametrize("svc", list(SERVICES))
def test_upgrade_downgrade_roundtrip_on_empty_database(admin_url, svc):
    name = f"mig_{SERVICES[svc]}_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin_url, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    url = db_url(admin_url, name)
    r = _alembic(svc, url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    with psycopg.connect(url) as c:
        assert c.execute("select version_num from alembic_version").fetchone()[0] == HEADS[svc]
    full = _tables(url)
    assert full
    r = _alembic(svc, url, "downgrade", "base")
    assert r.returncode == 0, r.stderr
    assert _tables(url) == set()
    r = _alembic(svc, url, "upgrade", "head")
    assert r.returncode == 0 and _tables(url) == full


def test_expected_db_guard_refuses_wrong_database(admin_url):
    name = f"mig_guard_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin_url, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    env = dict(os.environ, MIGRATION_DATABASE_URL=db_url(admin_url, name).replace("postgresql://", "postgresql+psycopg://"),
               MIGRATION_EXPECTED_DB="order_db")
    r = subprocess.run([sys.executable, "-m", "alembic", "-c", str(ROOT / "services/auth-service/alembic.ini"), "upgrade", "head"],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.returncode != 0 and "refusing to migrate" in (r.stdout + r.stderr)
    assert _tables(db_url(admin_url, name)) == set()


def test_shipping_contract_refuses_populated_baseline_without_changes(admin_url):
    name = f"mig_shipping_guard_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}"')
    url = db_url(admin_url, name)
    result = _alembic("shipping-service", url, "upgrade", "0002_expand")
    assert result.returncode == 0, result.stderr
    with psycopg.connect(url) as conn:
        shipment_id = conn.execute("""
            INSERT INTO shipments (id,tracking_code,order_id,order_code,user_id,carrier_name,recipient_name,
                                   recipient_phone,province,full_address,zone,shipping_fee,status,created_at,updated_at)
            VALUES (gen_random_uuid(),'LEGACY-SHIP',gen_random_uuid(),'LEGACY-ORDER',gen_random_uuid(),
                    'Legacy carrier','Legacy fixture','0900000000','Fixture province','Fixture address','LEGACY',
                    18000,'READY_TO_SHIP',now(),now()) RETURNING id
        """).fetchone()[0]
        conn.execute("""
            INSERT INTO tracking_events (id,shipment_id,status,description,created_by,created_at)
            VALUES (gen_random_uuid(),%s,'READY_TO_SHIP','Baseline event','system',now())
        """, (shipment_id,))
        snapshots = [conn.execute(f"SELECT * FROM {table}").fetchall() for table in ("shipments", "tracking_events")]
    result = _alembic("shipping-service", url, "upgrade", "head")
    assert result.returncode != 0 and "approved" in result.stderr
    with psycopg.connect(url) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == ("0002_expand",)
        assert [conn.execute(f"SELECT * FROM {table}").fetchall() for table in ("shipments", "tracking_events")] == snapshots
