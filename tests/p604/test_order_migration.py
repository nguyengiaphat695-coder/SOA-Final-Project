"""order_db 0003_contract (Backfill + Contract, N-09) on a DISPOSABLE PostgreSQL 16 (TARGET_DB_ADMIN_URL), plus the read-only
legacy reservation reconciliation. Never runs against a stack volume."""
import csv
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
sys.path.insert(0, str(ROOT / "shared"))
from schema_fingerprint import compare  # noqa: E402

from bookstore_shared.contracts import LEGACY_RESERVATION_NS, legacy_reservation_id  # noqa: E402

ORD = ROOT / "services" / "order-service"
DEPRECATED = {('orders', 'district'), ('orders', 'cancel_reason'), ('orders', 'inventory_released'),
              ('order_items', 'book_title_snapshot'), ('order_items', 'book_isbn_snapshot'), ('order_items', 'book_cover_snapshot')}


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
    return subprocess.run([sys.executable, "-m", "alembic", "-c", str(ORD / "alembic.ini"), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)


def q(url, sql, params=None):
    with psycopg.connect(url, autocommit=True) as c:
        cur = c.execute(sql, params)
        return cur.fetchall() if cur.description else cur.rowcount


def legacy_order(url, code, status, method, pay, *, email="khach@test.bookstore3p.vn", delivered=False, cancel_reason=None,
                 lines=((100000, 2),), fee=18000, district="Quận 1"):
    oid, uid = str(uuid.uuid4()), str(uuid.uuid4())
    sub = sum(p * n for p, n in lines)
    q(url, """INSERT INTO orders (id, order_code, user_id, status, payment_method, payment_status, subtotal, shipping_fee, total_amount,
                                  recipient_name, recipient_phone, province, district, ward, street_address, cancel_reason, inventory_released,
                                  created_at, updated_at, customer_email, delivered_at)
              VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Nguyễn Văn A', '0901234567', 'TP. Hồ Chí Minh', %s, 'Phường Bến Nghé',
                      '1 Lê Lợi', %s, false, now() - interval '2 days', now(), %s, CASE WHEN %s THEN now() - interval '1 day' END)""",
      (oid, code, uid, status, method, pay, sub, fee, sub + fee, district, cancel_reason, email, delivered))
    for price, n in lines:
        q(url, """INSERT INTO order_items (id, order_id, book_id, book_title_snapshot, book_isbn_snapshot, book_cover_snapshot, unit_price,
                                           quantity, line_total) VALUES (gen_random_uuid(), %s, gen_random_uuid(), 'Mắt biếc', '9786041005143',
                                           '/c.svg', %s, %s, %s)""", (oid, price, n, price * n))
    return oid, uid


FINGER = "SELECT count(*), md5(string_agg(concat_ws('|', id, order_code, subtotal, shipping_fee, total_amount, recipient_name, province), ',' ORDER BY id)) FROM orders"
ITEMS = "SELECT count(*), md5(string_agg(concat_ws('|', order_id, unit_price, quantity, line_total, book_title_snapshot, book_isbn_snapshot), ',' ORDER BY order_id, unit_price)) FROM order_items"


def test_new_database_matches_target_except_deprecated_columns(admin_url):
    url = new_db(admin_url, "p604_new")
    r = alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    target = new_db(admin_url, "p604_tgt")
    q(target, (ROOT / "infra/db/target/order_db.sql").read_text(encoding="utf-8"))
    diffs = compare(url, target)
    assert len(diffs) == len(DEPRECATED) and all(any(f'"{t}"' in d and f'"{c}"' in d for t, c in DEPRECATED) for d in diffs), diffs
    assert alembic(url, "downgrade", "0002_expand").returncode == 0 and alembic(url, "upgrade", "head").returncode == 0


def test_valid_legacy_dataset_is_preserved_and_backfilled(admin_url):
    url = new_db(admin_url, "p604_leg")
    assert alembic(url, "upgrade", "0002_expand").returncode == 0
    confirmed, uid = legacy_order(url, "BK3P-OK-CONF", "CONFIRMED", "COD", "UNPAID", lines=((100000, 2), (50000, 1)))
    cancelled, _ = legacy_order(url, "BK3P-OK-CANC", "CANCELLED", "COD", "CANCELLED", cancel_reason="Khách đổi ý")
    delivered, _ = legacy_order(url, "BK3P-OK-DELI", "DELIVERED", "COD", "PAID", delivered=True)
    waiting, _ = legacy_order(url, "BK3P-OK-VNPW", "PENDING_PAYMENT", "VNPAY", "UNPAID")
    cart = str(uuid.uuid4())
    q(url, "INSERT INTO carts (id, user_id, created_at, updated_at) VALUES (%s, %s, now(), now())", (cart, uid))
    q(url, "INSERT INTO cart_items (id, cart_id, book_id, quantity, created_at, updated_at) VALUES (gen_random_uuid(), %s, gen_random_uuid(), 3, now(), now())", (cart,))
    q(url, """INSERT INTO idempotency_keys (id, user_id, idempotency_key, request_hash, status, order_id, response_status, response_body, created_at, expires_at)
              VALUES (gen_random_uuid(), %s, 'legacy-key-1', %s, 'COMPLETED', %s, 201, '{"id": "x"}', now(), now() + interval '1 day')""",
      (uid, "a" * 64, confirmed))
    before_o, before_i = q(url, FINGER), q(url, ITEMS)
    r = alembic(url, "upgrade", "head")
    assert r.returncode == 0, r.stderr
    assert q(url, FINGER) == before_o and q(url, ITEMS) == before_i                       # ids, codes, amounts, snapshots preserved
    rows = {r[0]: r[1:] for r in q(url, """SELECT order_code, status, payment_status, discount_amount, legacy_district, cancel_reason_code,
                                                 cancel_note, payment_deadline_at IS NOT NULL FROM orders""")}
    assert rows["BK3P-OK-CONF"] == ("CONFIRMED", "UNPAID", 0, "Quận 1", None, None, False)
    assert rows["BK3P-OK-CANC"] == ("CANCELLED", "VOID", 0, "Quận 1", "LEGACY_UNKNOWN", "Khách đổi ý", False)   # actor never guessed
    assert rows["BK3P-OK-DELI"][:2] == ("DELIVERED", "PAID")
    assert rows["BK3P-OK-VNPW"][0:2] == ("PENDING_PAYMENT", "UNPAID")
    assert q(url, """SELECT payment_deadline_at = created_at + interval '30 minutes', payment_deadline_at < now()
                       FROM orders WHERE id = %s""", (waiting,)) == [(True, True)]
    assert q(url, "SELECT count(*) FROM order_status_history WHERE reason LIKE 'MIGRATION%%' AND from_status IS NULL") == [(4,)]
    assert q(url, "SELECT count(*) FROM order_items WHERE title_snapshot = book_title_snapshot AND isbn_snapshot = book_isbn_snapshot") == [(5,)]   # 2+1+1+1 lines
    assert q(url, "SELECT data_type FROM information_schema.columns WHERE table_name = 'orders' AND column_name = 'total_amount'") == [("bigint",)]
    assert q(url, "SELECT quantity FROM cart_items") == [(3,)]
    assert q(url, "SELECT status, updated_at IS NOT NULL FROM idempotency_keys") == [("COMPLETED", True)]
    # a migrated order is released/consumed under uuid5(order_code), never under its order id (no second reservation)
    assert str(legacy_reservation_id("BK3P-OK-CONF")) == str(uuid.uuid5(LEGACY_RESERVATION_NS, "BK3P-OK-CONF")) != confirmed


@pytest.mark.parametrize("case", ["no_email", "delivered_no_time", "vnpay_paid", "cod_paid_before_delivery", "amount", "dup_line"])
def test_contract_stops_on_unproven_data_without_change(admin_url, case):
    url = new_db(admin_url, "p604_stop")
    assert alembic(url, "upgrade", "0002_expand").returncode == 0
    legacy_order(url, "BK3P-GOOD", "CONFIRMED", "COD", "UNPAID")
    if case == "no_email":
        legacy_order(url, "BK3P-BAD", "CONFIRMED", "COD", "UNPAID", email=None)
    elif case == "delivered_no_time":
        legacy_order(url, "BK3P-BAD", "DELIVERED", "COD", "PAID", delivered=False)
    elif case == "vnpay_paid":                                                             # needs payment evidence (P6-05)
        legacy_order(url, "BK3P-BAD", "CONFIRMED", "VNPAY", "PAID")
    elif case == "cod_paid_before_delivery":                                               # REPRO-05
        legacy_order(url, "BK3P-BAD", "CONFIRMED", "COD", "PAID")
    elif case == "amount":
        oid, _ = legacy_order(url, "BK3P-BAD", "CONFIRMED", "COD", "UNPAID")
        q(url, "UPDATE orders SET total_amount = total_amount + 1 WHERE id = %s", (oid,))
    elif case == "dup_line":
        oid, _ = legacy_order(url, "BK3P-BAD", "CONFIRMED", "COD", "UNPAID")
        q(url, """INSERT INTO order_items (id, order_id, book_id, book_title_snapshot, book_isbn_snapshot, unit_price, quantity, line_total)
                  SELECT gen_random_uuid(), order_id, book_id, book_title_snapshot, book_isbn_snapshot, unit_price, quantity, line_total
                    FROM order_items WHERE order_id = %s""", (oid,))
    before_o, before_i = q(url, FINGER), q(url, ITEMS)
    r = alembic(url, "upgrade", "head")
    assert r.returncode != 0 and "order_db contract stopped (no change made)" in r.stderr
    assert q(url, "SELECT version_num FROM alembic_version") == [("0002_expand",)]
    assert q(url, FINGER) == before_o and q(url, ITEMS) == before_i
    assert q(url, "SELECT count(*) FROM order_status_history") == [(0,)]


def test_startup_migrator_refuses_unstamped_baseline(admin_url):
    url = new_db(admin_url, "p604_unst")
    assert alembic(url, "upgrade", "0001_baseline").returncode == 0
    q(url, "DROP TABLE alembic_version")
    env = dict(os.environ, DATABASE_URL=url.replace("postgresql://", "postgresql+asyncpg://"), PYTHONPATH=str(ROOT / "shared"))
    env.pop("MIGRATION_DATABASE_URL", None)
    r = subprocess.run([sys.executable, "-m", "app.migrate"], cwd=str(ORD), env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3 and "REFUSED" in r.stderr


# ------------------------------------------------------------------ read-only reconciliation (ERD 10.4 step 0)
def _write(d: pathlib.Path, name: str, header: list[str], rows: list[list]):
    with open(d / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def test_reconciliation_classifies_without_writing(tmp_path):
    book, orphan_book = str(uuid.uuid4()), str(uuid.uuid4())
    orders = {"HELD-1": ("CONFIRMED", 2), "DELI-OK": ("DELIVERED", 1), "DELI-NOEV": ("DELIVERED", 1), "CANC-OK": ("CANCELLED", 1),
              "CANC-NOREL": ("CANCELLED", 1), "SHIP-CONFLICT": ("CONFIRMED", 1)}
    ids = {c: str(uuid.uuid4()) for c in orders}
    _write(tmp_path, "catalog_books", ["id", "title", "stock_quantity"], [[book, "Mắt biếc", 3], [orphan_book, "Sách mồ côi", 9]])
    _write(tmp_path, "order_orders", ["id", "order_code", "user_id", "status", "payment_method", "payment_status", "inventory_released",
                                      "total_amount", "created_at"],
           [[ids[c], c, str(uuid.uuid4()), st, "COD", "UNPAID", "f", 100000, "2026-11-30"] for c, (st, _) in orders.items()])
    _write(tmp_path, "order_items", ["order_id", "book_id", "quantity"], [[ids[c], book, n] for c, (_, n) in orders.items()])
    logs, stock = [], 10
    for c, (st, n) in orders.items():
        logs.append([c, book, -n, "RESERVE", stock, stock - n, f"2026-11-30T10:0{len(logs)}"])
        stock -= n
        if c == "CANC-OK":
            logs.append([c, book, n, "RELEASE", stock, stock + n, f"2026-11-30T10:1{len(logs)}"])
            stock += n
    logs.append(["NO-SUCH-ORDER", orphan_book, 1, "RELEASE", 8, 9, "2026-11-30T11:00"])
    _write(tmp_path, "catalog_inventory_logs", ["reference_code", "book_id", "change_amount", "action_type", "stock_before", "stock_after", "created_at"], logs)
    _write(tmp_path, "shipping_shipments", ["order_id", "order_code", "status", "picked_up_at", "delivered_at", "cancelled_at", "is_tombstone"],
           [[ids["DELI-OK"], "DELI-OK", "DELIVERED", "", "2026-11-30 12:00:00+00", "", ""],
            [ids["DELI-NOEV"], "DELI-NOEV", "READY_TO_SHIP", "", "", "", ""],
            [ids["SHIP-CONFLICT"], "SHIP-CONFLICT", "IN_TRANSIT", "", "", "", ""]])
    files_before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    out = tmp_path / "report.md"
    r = subprocess.run([sys.executable, str(ROOT / "infra/db/reconcile_reservations.py"), str(tmp_path), str(out)], capture_output=True,
                       text=True, encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    assert r.returncode == 0, r.stderr
    assert {p: b for p, b in files_before.items()} == {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.name != "report.md"}
    rep = out.read_text(encoding="utf-8")
    verdict = {line.split("|")[1].strip(" `"): line.split("|")[5].strip(" *") for line in rep.splitlines() if line.startswith("| `")}
    assert verdict == {"HELD-1": "Đủ bằng chứng", "DELI-OK": "Đủ bằng chứng", "DELI-NOEV": "Danh sách thủ công", "CANC-OK": "Đủ bằng chứng",
                       "CANC-NOREL": "Danh sách thủ công", "SHIP-CONFLICT": "Danh sách thủ công", "NO-SUCH-ORDER": "Danh sách thủ công"}
    assert str(uuid.uuid5(LEGACY_RESERVATION_NS, "HELD-1")) in rep
