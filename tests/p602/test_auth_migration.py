"""auth_db 0003_contract (Backfill + Contract, N-09) on a DISPOSABLE PostgreSQL 16 (TARGET_DB_ADMIN_URL).

- new database: 0001 -> 0003 equals the target schema except the deprecated nullable addresses.district column;
- legacy-shaped data at 0002: backfills, keeps history, never marks an account verified, one default per address book;
- dirty legacy data stops the contract with an explicit error and nothing changes (one transaction);
- the service start-up migrator refuses a baseline database that was never stamped.
"""
import os
import pathlib
import subprocess
import sys
import uuid
from urllib.parse import urlsplit, urlunsplit

import pytest

psycopg = pytest.importorskip("psycopg")
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "infra" / "db"))
from schema_fingerprint import compare  # noqa: E402

AUTH = ROOT / "services" / "auth-service"


@pytest.fixture(scope="module")
def admin():
    url = os.getenv("TARGET_DB_ADMIN_URL")
    if not url:
        pytest.skip("TARGET_DB_ADMIN_URL chưa đặt")
    return url.replace("postgresql+psycopg://", "postgresql://")


def new_db(admin, prefix):
    name = f"{prefix}_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    p = urlsplit(admin)
    return urlunsplit((p.scheme, p.netloc, "/" + name, "", ""))


def alembic(url, *args):
    env = dict(os.environ, MIGRATION_DATABASE_URL=url.replace("postgresql://", "postgresql+psycopg://"))
    env.pop("MIGRATION_EXPECTED_DB", None)
    return subprocess.run([sys.executable, "-m", "alembic", "-c", str(AUTH / "alembic.ini"), *args],
                          capture_output=True, text=True, encoding="utf-8", env=env)


def q(url, sql, params=None):
    with psycopg.connect(url, autocommit=True) as c:
        cur = c.execute(sql, params or {})
        return cur.fetchall() if cur.description else cur.rowcount


def test_new_database_matches_target_except_deprecated_district(admin):
    url = new_db(admin, "p602_new")
    assert alembic(url, "upgrade", "head").returncode == 0
    target = new_db(admin, "p602_tgt")
    q(target, (ROOT / "infra/db/target/auth_db.sql").read_text(encoding="utf-8"))
    diffs = compare(url, target)
    assert diffs and all("district" in d and "legacy_district" not in d for d in diffs), diffs
    assert q(url, "SELECT is_nullable FROM information_schema.columns WHERE table_name = 'addresses' AND column_name = 'district'") == [("YES",)]


def _legacy(url):
    """Baseline-shaped rows written at 0002 (as the baseline code would have)."""
    users = {k: str(uuid.uuid4()) for k in ("two_defaults", "no_default", "no_address", "admin")}
    for i, (k, uid) in enumerate(users.items()):
        q(url, """INSERT INTO users (id, email, password_hash, full_name, phone, role, is_active, created_at, updated_at)
                  VALUES (%(id)s, %(e)s, '$2b$12$legacyhashlegacyhashlegacyhashlegacyhashlegacyhash12', 'Legacy', '0901000002',
                          %(r)s, true, now() - make_interval(days => %(d)s), now())""",
          {"id": uid, "e": f"{k}@legacy.bookstore3p.vn", "r": "admin" if k == "admin" else "customer", "d": 30 + i})
    addrs = []
    for k, n, defaults in (("two_defaults", 3, {0, 1}), ("no_default", 2, set())):
        for j in range(n):
            aid = str(uuid.uuid4())
            addrs.append((k, j, aid))
            q(url, """INSERT INTO addresses (id, user_id, recipient_name, recipient_phone, province, district, ward, street_address,
                                             is_default, created_at, updated_at)
                      VALUES (%(id)s, %(u)s, 'Người nhận', '0909123456', 'TP. Hồ Chí Minh', %(d)s, 'Phường 1', %(s)s, %(def)s,
                              now() - make_interval(days => %(age)s), now())""",
              {"id": aid, "u": users[k], "d": f"Quận {j + 1}", "s": f"{j} Lê Lợi", "def": j in defaults, "age": 10 - j})
    return users, addrs


def test_legacy_shaped_data_backfilled_and_contracted(admin):
    url = new_db(admin, "p602_leg")
    assert alembic(url, "upgrade", "0002_expand").returncode == 0
    users, addrs = _legacy(url)
    before = q(url, "SELECT count(*) FROM users")[0][0], q(url, "SELECT count(*) FROM addresses")[0][0]
    r = alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    assert (q(url, "SELECT count(*) FROM users")[0][0], q(url, "SELECT count(*) FROM addresses")[0][0]) == before
    assert q(url, "SELECT count(*) FROM users WHERE email_verified_at IS NOT NULL")[0][0] == 0           # never auto-verified
    assert q(url, "SELECT count(*) FROM users WHERE password_changed_at <> created_at")[0][0] == 0
    assert q(url, "SELECT count(*) FROM addresses WHERE legacy_district IS DISTINCT FROM district")[0][0] == 0   # history kept
    newest = {k: max((j, a) for kk, j, a in addrs if kk == k)[1] for k in ("two_defaults", "no_default")}
    two = q(url, "SELECT id FROM addresses WHERE user_id = %(u)s AND is_default", {"u": users["two_defaults"]})
    # two defaults (index 0, 1): keep the newest default (index 1, created later), not the newest address overall
    assert [str(x[0]) for x in two] == [next(a for k, j, a in addrs if k == "two_defaults" and j == 1)]
    nod = q(url, "SELECT id FROM addresses WHERE user_id = %(u)s AND is_default", {"u": users["no_default"]})
    assert [str(x[0]) for x in nod] == [newest["no_default"]]
    assert q(url, "SELECT count(*) FROM addresses WHERE user_id = %(u)s", {"u": users["no_address"]})[0][0] == 0
    with pytest.raises(psycopg.errors.UniqueViolation):
        q(url, "UPDATE addresses SET is_default = true WHERE user_id = %(u)s", {"u": users["no_default"]})
    with pytest.raises(psycopg.errors.CheckViolation):
        q(url, "UPDATE users SET email = 'UPPER@legacy.bookstore3p.vn' WHERE id = %(u)s", {"u": users["admin"]})
    assert alembic(url, "downgrade", "0002_expand").returncode == 0                                   # reversible
    assert alembic(url, "upgrade", "head").returncode == 0


@pytest.mark.parametrize("dirty", ["UPPER@legacy.bookstore3p.vn", "phone"])
def test_dirty_legacy_data_stops_contract_without_change(admin, dirty):
    url = new_db(admin, "p602_dirty")
    assert alembic(url, "upgrade", "0002_expand").returncode == 0
    q(url, """INSERT INTO users (id, email, password_hash, full_name, phone, role, is_active, created_at, updated_at)
              VALUES (gen_random_uuid(), %(e)s, 'x', 'Legacy', %(p)s, 'customer', true, now(), now())""",
      {"e": dirty if "@" in dirty else "ok@legacy.bookstore3p.vn", "p": "12345" if dirty == "phone" else "0901000002"})
    r = alembic(url, "upgrade", "head")
    assert r.returncode != 0 and "auth_db contract stopped" in r.stderr
    assert q(url, "SELECT version_num FROM alembic_version") == [("0002_expand",)]
    assert q(url, "SELECT count(*) FROM users WHERE password_changed_at IS NOT NULL")[0][0] == 0       # backfill rolled back


def test_startup_migrator_refuses_unstamped_baseline(admin):
    url = new_db(admin, "p602_unst")
    assert alembic(url, "upgrade", "0001_baseline").returncode == 0
    q(url, "DROP TABLE alembic_version")                                   # = a database made by the old create_all
    env = dict(os.environ, DATABASE_URL=url.replace("postgresql://", "postgresql+asyncpg://"),
               PYTHONPATH=str(ROOT / "shared"))
    env.pop("MIGRATION_DATABASE_URL", None)
    r = subprocess.run([sys.executable, "-m", "app.migrate"], cwd=str(AUTH), env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3 and "REFUSED" in r.stderr
    assert q(url, "SELECT count(*) FROM pg_tables WHERE tablename = 'alembic_version'")[0][0] == 0


SEED_RUN = ("import asyncio\nfrom app.database import AsyncSessionLocal, engine\nfrom app.seed import seed_auth_data\n"
            "async def m():\n    async with AsyncSessionLocal() as s:\n        await seed_auth_data(s)\n    await engine.dispose()\n"
            "asyncio.run(m())\n")


def _seed(url):
    env = dict(os.environ, DATABASE_URL=url.replace("postgresql://", "postgresql+asyncpg://"), PYTHONPATH=str(ROOT / "shared"),
               JWT_SECRET_KEY="j" * 40, INTERNAL_SERVICE_TOKEN="t" * 40, SEED_ADMIN_PASSWORD="SeedAdminTest123",
               SEED_CUSTOMER_PASSWORD="SeedCustomerTest123")
    r = subprocess.run([sys.executable, "-c", SEED_RUN], cwd=str(AUTH), env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r.stderr


def test_seed_never_verifies_or_elevates_a_registered_seed_email(admin):
    """P6-02 closure: a person who registered a reserved seed e-mail is not verified and not made admin by the seed."""
    url = new_db(admin, "p602_seed")
    assert alembic(url, "upgrade", "head").returncode == 0
    q(url, """INSERT INTO users (email, password_hash, full_name, phone, role)
              VALUES ('admin@bookstore3p.vn', '$2b$12$abcdefghijklmnopqrstuuJ8m0yJcZ9yq1Z7bKX0zC7xHnq6Wl0a', 'Người lạ', '0901000009', 'customer'),
                     ('khachhang@bookstore3p.vn', '$2b$12$abcdefghijklmnopqrstuuJ8m0yJcZ9yq1Z7bKX0zC7xHnq6Wl0a', 'Người lạ', '0901000008', 'customer')""")
    log = _seed(url)
    rows = q(url, "SELECT email, role, email_verified_at FROM users ORDER BY email")
    assert rows == [("admin@bookstore3p.vn", "customer", None), ("khachhang@bookstore3p.vn", "customer", None)]
    assert "not the seed account" in log and "@" not in log.split("not the seed account")[1]
    assert q(url, "SELECT count(*) FROM addresses")[0][0] == 0


def test_seed_creates_verified_demo_accounts_and_marks_genuine_legacy_seed(admin):
    url = new_db(admin, "p602_seed2")
    assert alembic(url, "upgrade", "head").returncode == 0
    _seed(url)
    assert q(url, "SELECT email, role, email_verified_at IS NOT NULL FROM users ORDER BY email") == \
        [("admin@bookstore3p.vn", "admin", True), ("khachhang@bookstore3p.vn", "customer", True)]
    q(url, "UPDATE users SET email_verified_at = NULL")                  # = baseline seed rows, never verified
    _seed(url)
    assert q(url, "SELECT count(*) FROM users WHERE email_verified_at IS NOT NULL")[0][0] == 2
    assert q(url, "SELECT count(*) FROM addresses")[0][0] == 2          # idempotent
