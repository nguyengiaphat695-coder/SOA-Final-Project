"""catalog_db 0003_contract on a DISPOSABLE PostgreSQL 16 (TARGET_DB_ADMIN_URL)."""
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

CAT = ROOT / "services" / "catalog-service"


@pytest.fixture(scope="module")
def admin_url():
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
    return subprocess.run([sys.executable, "-m", "alembic", "-c", str(CAT / "alembic.ini"), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)


def q(url, sql, params=None):
    with psycopg.connect(url, autocommit=True) as c:
        cur = c.execute(sql, params)
        return cur.fetchall() if cur.description else cur.rowcount


def legacy_rows(url, books):
    """Baseline-shaped rows at 0002 (the baseline code wrote isbn/author strings and INTEGER prices)."""
    cat, pub = str(uuid.uuid4()), str(uuid.uuid4())
    q(url, "INSERT INTO categories (id, name, slug, created_at) VALUES (%s, 'Văn học', 'van-hoc', now())", (cat,))
    q(url, "INSERT INTO publishers (id, name, slug, country, created_at) VALUES (%s, 'NXB Trẻ', 'nxb-tre', 'Việt Nam', now())", (pub,))
    ids = []
    for isbn, title, author, stock in books:
        bid = str(uuid.uuid4())
        ids.append(bid)
        q(url, """INSERT INTO books (id, isbn, title, slug, author, category_id, publisher_id, publish_year, pages, weight_grams, original_price,
                                     sale_price, stock_quantity, cover_url, is_featured, is_active, created_at, updated_at)
                  VALUES (%s, %s, %s, %s, %s, %s, %s, 2020, 200, 250, 100000, 80000, %s, '/c.svg', false, true, now(), now())""",
          (bid, isbn, title, f"slug-{bid[:8]}", author, cat, pub, stock))
    return ids


def test_new_database_matches_target_except_deprecated_columns(admin_url):
    url = new_db(admin_url, "p603_new")
    r = alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    target = new_db(admin_url, "p603_tgt")
    q(target, (ROOT / "infra/db/target/catalog_db.sql").read_text(encoding="utf-8"))
    diffs = compare(url, target)
    assert len(diffs) == 2 and all("books" in d and ('"isbn"' in d or '"author"' in d) for d in diffs), diffs
    assert alembic(url, "downgrade", "0002_expand").returncode == 0 and alembic(url, "upgrade", "head").returncode == 0


def test_clean_legacy_data_backfilled(admin_url):
    url = new_db(admin_url, "p603_leg")
    assert alembic(url, "upgrade", "0002_expand").returncode == 0
    ids = legacy_rows(url, [("978-604-1-00514-3", "Mắt biếc", "Nguyễn Nhật Ánh", 12),
                            ("0306406152", "Sách ISBN-10", "Tác Giả Chung", 0),
                            ("9780132350884", "Clean Code", "Tác Giả Chung", 5)])
    r = alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    rows = {r[0]: r[1:] for r in q(url, "SELECT id::text, isbn13, slug, isbn, stock_quantity FROM books")}
    assert rows[ids[0]][0] == "9786041005143" and rows[ids[0]][1] == "mat-biec-9786041005143" and rows[ids[0]][2] == "978-604-1-00514-3"
    assert rows[ids[1]][0] == "9780306406157"                                                  # ISBN-10 converted
    # one author record per legacy occurrence: the two "Tác Giả Chung" are NOT merged (could be different people)
    assert q(url, "SELECT count(*) FROM authors WHERE display_name = 'Tác Giả Chung'")[0][0] == 2
    assert q(url, "SELECT count(*) FROM book_authors")[0][0] == 3
    opening = q(url, "SELECT book_id::text, quantity, document_no, actor_type FROM inventory_logs ORDER BY quantity")
    assert opening == [(ids[2], 5, "MIGRATION-OPENING-BALANCE", "SYSTEM"), (ids[0], 12, "MIGRATION-OPENING-BALANCE", "SYSTEM")]
    assert q(url, "SELECT data_type FROM information_schema.columns WHERE table_name = 'books' AND column_name = 'sale_price'") == [("bigint",)]
    assert "mat biec" in q(url, "SELECT search_text FROM books WHERE id = %s", (ids[0],))[0][0]


@pytest.mark.parametrize("case", ["bad_isbn", "dup_isbn", "legacy_movement", "dup_category"])
def test_contract_stops_without_change(admin_url, case):
    url = new_db(admin_url, "p603_stop")
    assert alembic(url, "upgrade", "0002_expand").returncode == 0
    books = [("9786041005143", "Mắt biếc", "Nguyễn Nhật Ánh", 3)]
    if case == "bad_isbn":
        books.append(("9786043234561", "Nhà Giả Kim", "Paulo Coelho", 2))       # checksum fails (legacy demo value)
    if case == "dup_isbn":
        books.append(("978-6041005143", "Mắt biếc (bản trùng)", "Nguyễn Nhật Ánh", 1))
    ids = legacy_rows(url, books)
    if case == "legacy_movement":
        q(url, """INSERT INTO inventory_logs (id, book_id, reference_code, change_amount, action_type, stock_before, stock_after, created_at)
                  VALUES (gen_random_uuid(), %s, 'KIEM_KE', -1, 'ADMIN_ADJUST', 4, 3, now())""", (ids[0],))
    if case == "dup_category":
        q(url, "INSERT INTO categories (id, name, slug, created_at) VALUES (gen_random_uuid(), 'VĂN HỌC', 'van-hoc-2', now())")
    before = q(url, "SELECT count(*), md5(string_agg(concat_ws('|', id, isbn, slug, author, stock_quantity), ',' ORDER BY id)) FROM books")
    r = alembic(url, "upgrade", "head")
    assert r.returncode != 0 and "catalog_db contract stopped" in r.stderr
    assert q(url, "SELECT version_num FROM alembic_version") == [("0002_expand",)]
    assert q(url, "SELECT count(*), md5(string_agg(concat_ws('|', id, isbn, slug, author, stock_quantity), ',' ORDER BY id)) FROM books") == before
    assert q(url, "SELECT count(*) FROM authors")[0][0] == 0


def test_startup_migrator_refuses_unstamped_baseline(admin_url):
    url = new_db(admin_url, "p603_unst")
    assert alembic(url, "upgrade", "0001_baseline").returncode == 0
    q(url, "DROP TABLE alembic_version")
    env = dict(os.environ, DATABASE_URL=url.replace("postgresql://", "postgresql+asyncpg://"), PYTHONPATH=str(ROOT / "shared"))
    env.pop("MIGRATION_DATABASE_URL", None)
    r = subprocess.run([sys.executable, "-m", "app.migrate"], cwd=str(CAT), env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3 and "REFUSED" in r.stderr
