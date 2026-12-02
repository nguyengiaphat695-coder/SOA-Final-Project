"""Verify the current target schema directly on PostgreSQL 16."""
import re
import uuid

import pytest

from .conftest import CASES, DATABASES, EXPECTED, psycopg

TYPE_MAP = {"UUID": "uuid", "TEXT": "text", "BIGINT": "bigint", "INTEGER": "integer", "SMALLINT": "smallint", "BOOLEAN": "boolean",
            "TIMESTAMPTZ": "timestamp with time zone", "DATE": "date", "JSONB": "jsonb"}


def pg_type(t: str) -> str:
    if t.startswith("BIGINT GENERATED"):
        return "bigint"
    m = re.fullmatch(r"(VARCHAR|CHAR)\((\d+)\)", t)
    if m:
        return ("character varying" if m.group(1) == "VARCHAR" else "character") + f"({m.group(2)})"
    return TYPE_MAP[t]


def rows(cur, sql, params=None):
    cur.execute(sql, params)
    return cur.fetchall()


# ------------------------------------------------------------------ structure
def test_server_is_postgresql_16(tx):
    cur = tx("auth_db")
    assert 160000 <= int(rows(cur, "show server_version_num")[0][0]) < 170000


def test_target_business_and_archive_table_totals(tx):
    business, archive = 0, 0
    for db in DATABASES:
        names = {r[0] for r in rows(tx(db), "select tablename from pg_tables where schemaname = 'public'")}
        assert names == set(EXPECTED["databases"][db]["tables"]), db
        archive_count = sum(t.get("archive", False) for t in EXPECTED["databases"][db]["tables"].values())
        business += len(names) - archive_count
        archive += archive_count
    assert business == 35 == EXPECTED["summary"]["tables"]
    assert archive == 2 == EXPECTED["summary"]["archive_tables"]


@pytest.mark.parametrize("db", DATABASES)
def test_columns_types_nullability_defaults_identity(tx, db):
    cur = tx(db)
    actual = {(t, c): (typ, nn, ident, has_def) for t, c, typ, nn, ident, has_def in rows(cur, """
        select c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, a.attidentity, d.adbin is not null
        from pg_attribute a join pg_class c on c.oid = a.attrelid join pg_namespace n on n.oid = c.relnamespace
        left join pg_attrdef d on d.adrelid = a.attrelid and d.adnum = a.attnum
        where n.nspname = 'public' and c.relkind = 'r' and a.attnum > 0 and not a.attisdropped""")}
    expected = {(t, c): v for t, spec in EXPECTED["databases"][db]["tables"].items() for c, v in spec["columns"].items()}
    assert set(actual) == set(expected)
    for key, v in expected.items():
        typ, nn, ident, has_def = actual[key]
        pk = key[1] in EXPECTED["databases"][db]["tables"][key[0]]["pk"]
        assert typ == pg_type(v["type"]), key
        assert nn == (v["not_null"] or pk), key
        if "IDENTITY" in v["type"]:
            assert ident == "d", key
        else:
            assert has_def == bool(v["default"]), key


def constraints(cur, contype):
    return rows(cur, """select cl.relname, co.conname, co.convalidated, pg_get_constraintdef(co.oid)
        from pg_constraint co join pg_class cl on cl.oid = co.conrelid join pg_namespace n on n.oid = co.connamespace
        where n.nspname = 'public' and co.contype = %s""", (contype,))


@pytest.mark.parametrize("db", DATABASES)
def test_primary_keys(tx, db):
    # PostgreSQL quotes keyword-like column names (book_authors."position") when deparsing; compare unquoted
    got = {(t, name): d.replace('"', "") for t, name, _, d in constraints(tx(db), "p")}
    for t, spec in EXPECTED["databases"][db]["tables"].items():
        assert got[t, spec.get("pk_name", f"pk_{t}")] == f"PRIMARY KEY ({', '.join(spec['pk'])})", t


def test_foreign_keys_physical_and_validated(tx):
    total = 0
    for db in DATABASES:
        fks = constraints(tx(db), "f")
        assert all(valid for _, _, valid, _ in fks), db
        got = {(t, n) for t, n, _, _ in fks}
        exp = {(t, n) for t, spec in EXPECTED["databases"][db]["tables"].items() for n in spec["foreign_keys"]}
        assert got == exp, db
        total += sum(not EXPECTED["databases"][db]["tables"][table].get("archive") for table, _ in got)
    assert total == 28 == EXPECTED["summary"]["foreign_keys_physical"]
    defs = {n: d for t, n, _, d in constraints(tx("payment_db"), "f")}
    assert defs["fk_refunds_attempt_amount"] == "FOREIGN KEY (attempt_id, amount) REFERENCES payment_attempts(id, amount)"
    assert defs["fk_par_order_attempt"] == "FOREIGN KEY (order_id, attempt_id) REFERENCES payment_attempts(order_id, id) ON DELETE RESTRICT"


@pytest.mark.parametrize("db", DATABASES)
def test_unique_constraints_and_unique_indexes(tx, db):
    cur = tx(db)
    got_cons = {(t, n) for t, n, _, _ in constraints(cur, "u")}
    idx = {name: (pred, expr, nnd) for name, pred, expr, nnd in rows(cur, """
        select ic.relname, i.indpred is not null, i.indexprs is not null, i.indnullsnotdistinct
        from pg_index i join pg_class ic on ic.oid = i.indexrelid join pg_namespace n on n.oid = ic.relnamespace
        where n.nspname = 'public' and i.indisunique and not i.indisprimary
          and not exists (select 1 from pg_constraint c where c.conindid = i.indexrelid)""")}
    exp_cons, exp_idx = set(), set()
    for t, spec in EXPECTED["databases"][db]["tables"].items():
        exp_cons |= {(t, n) for n in spec["unique_constraints"]}
        exp_idx |= set(spec["unique_indexes"])
    assert got_cons == exp_cons
    assert set(idx) == exp_idx
    archive_idx = {name for spec in EXPECTED["databases"][db]["tables"].values()
                   if spec.get("archive") for name in spec["unique_indexes"]}
    for name in exp_idx - archive_idx:
        pred, expr, _ = idx[name]
        assert pred or expr, f"{name} must be partial or expression index"
    if db == "catalog_db":
        assert idx["uq_categories_name_ci"][1] and idx["uq_publishers_name_ci"][1]
    if db == "shipping_db":
        nnd = rows(cur, "select i.indnullsnotdistinct from pg_index i join pg_constraint c on c.conindid = i.indexrelid where c.conname = 'uq_tracking_once'")
        assert nnd == [(True,)]


def test_check_constraints_names_and_count(tx):
    total, names = 0, set()
    for db in DATABASES:
        got = {(t, n) for t, n, valid, _ in constraints(tx(db), "c")}
        exp = {(t, n) for t, spec in EXPECTED["databases"][db]["tables"].items() for n in spec["checks"]}
        assert got == exp, db
        business = {n for table, n in got if not EXPECTED["databases"][db]["tables"][table].get("archive")}
        total += len(business)
        names |= business
    assert (total, len(names)) == (124, 114) == (EXPECTED["summary"]["checks"], EXPECTED["summary"]["check_names_distinct"])


@pytest.mark.parametrize("db", DATABASES)
def test_indexes_triggers_functions(tx, db):
    cur = tx(db)
    idx = {r[0] for r in rows(cur, "select indexname from pg_indexes where schemaname = 'public'")}
    trg = {(r[0], r[1]) for r in rows(cur, "select c.relname, t.tgname from pg_trigger t join pg_class c on c.oid = t.tgrelid where not t.tgisinternal")}
    fns = {r[0] for r in rows(cur, "select p.proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public'")}
    for t, spec in EXPECTED["databases"][db]["tables"].items():
        assert set(spec["indexes"]) <= idx, t
        assert {(t, x) for x in spec["triggers"]} <= trg, t
    assert set(EXPECTED["databases"][db]["functions"]) == fns


def test_isbn13_checksum_function(tx):
    cur = tx("catalog_db")
    got = rows(cur, "select is_valid_isbn13(x) from unnest(array['9786041145672','9786041145673','9780306406157','978030640615','1234567890123']) x")
    assert [r[0] for r in got] == [True, False, True, False, False]


# ------------------------------------------------------------------ 42 CHECK cases on the deployed definitions
def _find_check(target_dbs, name):
    for db in DATABASES:
        with psycopg.connect(target_dbs[db]) as conn:
            r = conn.execute("""select cl.relname, pg_get_constraintdef(co.oid) from pg_constraint co join pg_class cl on cl.oid = co.conrelid
                                where co.conname = %s and co.contype = 'c' limit 1""", (name,)).fetchone()
            if r:
                return db, r[0], r[1]
    raise AssertionError(f"CHECK {name} not deployed")


@pytest.mark.parametrize("case", CASES, ids=[f"{i:02d}-{c['check']}" for i, c in enumerate(CASES, 1)])
def test_check_case_on_postgresql(target_dbs, case):
    db, table, definition = _find_check(target_dbs, case["check"])
    expr = re.fullmatch(r"CHECK \((.*)\)", definition, re.S).group(1)
    with psycopg.connect(target_dbs[db]) as conn:
        types = dict(conn.execute("""select a.attname, format_type(a.atttypid, a.atttypmod) from pg_attribute a
                                     where a.attrelid = %s::regclass and a.attnum > 0""", (table,)).fetchall())
        cols, vals = [], []
        for k, v in case["params"].items():
            if types[k] == "boolean" and v is not None:
                v = bool(v)
            if types[k] == "uuid" and v is not None:
                # the SQLite cases used placeholders like "a"/"u"/"c" (= some non-NULL id); PostgreSQL needs a real UUID
                v = str(uuid.uuid5(uuid.NAMESPACE_OID, str(v)))
            cols.append(f"%s::{types[k]} AS {k}")
            vals.append(v)
        result = conn.execute(f"SELECT ({expr}) FROM (SELECT {', '.join(cols)}) AS t", vals).fetchone()[0]
    accepted = result is not False          # PostgreSQL CHECK rejects only FALSE; NULL (UNKNOWN) passes
    if case["expect_accept"] is not None:
        assert accepted == case["expect_accept"], (case, result)


# ------------------------------------------------------------------ real writes rejected by the database
def expect_error(cur, sql, params, sqlstate, constraint=None):
    cur.execute("SAVEPOINT s")
    with pytest.raises(psycopg.Error) as exc:
        cur.execute(sql, params)
    cur.execute("ROLLBACK TO SAVEPOINT s")
    assert exc.value.sqlstate == sqlstate, exc.value
    if constraint:
        assert exc.value.diag.constraint_name == constraint, exc.value


U = lambda: str(uuid.uuid4())  # noqa: E731


def test_auth_email_lowercase_unique_and_single_default_address(tx):
    cur = tx("auth_db")
    expect_error(cur, "insert into users (email, password_hash, full_name) values ('A@x.vn','h','A')", None, "23514", "ck_users_email_lower")
    uid = rows(cur, "insert into users (email, password_hash, full_name) values ('a@x.vn','h','A') returning id")[0][0]
    expect_error(cur, "insert into users (email, password_hash, full_name) values ('a@x.vn','h','B')", None, "23505", "uq_users_email")
    addr = "insert into addresses (user_id, recipient_name, recipient_phone, province, ward, street_address, is_default) values (%s,'A',%s,'P','W','S',true)"
    cur.execute(addr, (uid, "0912345678"))
    expect_error(cur, addr, (uid, "0912345678"), "23505", "uq_addresses_one_default")
    expect_error(cur, addr.replace("true)", "false)"), (uid, "912345678"), "23514", "ck_addresses_phone")


@pytest.fixture
def catalog(tx):
    cur = tx("catalog_db")
    cat = rows(cur, "insert into categories (name, slug) values ('Kinh Te','kinh-te') returning id")[0][0]
    pub = rows(cur, "insert into publishers (name, slug) values ('NXB Tre','nxb-tre') returning id")[0][0]
    book = rows(cur, """insert into books (isbn13, title, slug, category_id, publisher_id, publish_year, pages, original_price, sale_price, cover_url)
                        values ('9786041145672','Sach A','sach-a',%s,%s,2020,100,100000,90000,'c.jpg') returning id""", (cat, pub))[0][0]
    return cur, cat, pub, book


def test_catalog_isbn_prices_stock_and_case_insensitive_names(catalog):
    cur, cat, pub, book = catalog
    ins = """insert into books (isbn13, title, slug, category_id, publisher_id, publish_year, pages, original_price, sale_price, cover_url)
             values (%s,'Sach B',%s,%s,%s,2020,100,%s,%s,'c.jpg')"""
    expect_error(cur, ins, ("9786041145673", "sach-b", cat, pub, 100000, 90000), "23514", "ck_books_isbn13")
    expect_error(cur, ins, ("9780306406157", "sach-b", cat, pub, 100000, 120000), "23514", "ck_books_prices")
    expect_error(cur, ins, ("9786041145672", "sach-c", cat, pub, 100000, 90000), "23505", "uq_books_isbn13")
    expect_error(cur, "update books set stock_quantity = -1 where id = %s", (book,), "23514", "ck_books_stock")
    expect_error(cur, "insert into categories (name, slug) values ('KINH TE','kinh-te-2')", None, "23505", "uq_categories_name_ci")


def test_inventory_log_balance_and_append_only(catalog):
    cur, _, _, book = catalog
    ins = """insert into inventory_logs (book_id, movement_type, quantity, available_change, available_before, available_after, actor_type, document_no)
             values (%s,'RECEIPT',10,10,0,%s,'SYSTEM','PN-01') returning id"""
    expect_error(cur, ins, (book, 11), "23514", "ck_inv_balance")
    log = rows(cur, ins, (book, 10))[0][0]
    expect_error(cur, "update inventory_logs set quantity = 11 where id = %s", (log,), "23001")
    expect_error(cur, "delete from inventory_logs where id = %s", (log,), "23001")


def test_reservation_cannot_reopen_and_items_unique(catalog):
    cur, _, _, book = catalog
    oid = U()
    cur.execute("insert into stock_reservations (order_id, status, held_at, request_hash) values (%s,'HELD',now(),'h')", (oid,))
    item = "insert into stock_reservation_items (order_id, book_id, quantity, unit_price) values (%s,%s,1,90000)"
    cur.execute(item, (oid, book))
    expect_error(cur, item, (oid, book), "23505", "pk_stock_reservation_items")
    cur.execute("update stock_reservations set status = 'RELEASED', released_at = now() where order_id = %s", (oid,))
    expect_error(cur, "update stock_reservations set status = 'HELD', released_at = null where order_id = %s", (oid,), "23001")


def test_order_money_and_null_safety(tx):
    cur = tx("order_db")
    base = ("insert into orders (order_code, user_id, customer_email, payment_method, recipient_name, recipient_phone, province, ward, street_address,"
            " status, subtotal, discount_amount, shipping_fee, total_amount, payment_deadline_at) values (%s,%s,'a@x.vn',%s,'A','0912345678','P','W','S',%s,%s,0,%s,%s,%s)")
    cur.execute(base, ("BS-1", U(), "COD", "CREATING", None, None, None, None))
    expect_error(cur, base, ("BS-2", U(), "COD", "CONFIRMED", 100000, 20000, 110000, None), "23514", "ck_orders_total")
    expect_error(cur, base, ("BS-3", U(), "COD", "CONFIRMED", 100000, None, 120000, None), "23514", "ck_orders_amounts_present")
    expect_error(cur, base, ("BS-4", U(), "VNPAY", "CREATING", 4000, 0, 4000, None), "23514", "ck_orders_vnpay_min")
    expect_error(cur, base, ("BS-5", U(), "VNPAY", "PENDING_PAYMENT", 100000, 20000, 120000, None), "23514", "ck_orders_deadline")
    cur.execute(base, ("BS-6", U(), "COD", "CONFIRMED", 100000, 20000, 120000, None))
    expect_error(cur, base, ("BS-6", U(), "COD", "CREATING", None, None, None, None), "23505", "uq_orders_order_code")


def test_order_refund_requests_and_outbox_lease(tx):
    cur = tx("order_db")
    oid = rows(cur, """insert into orders (order_code, user_id, customer_email, payment_method, recipient_name, recipient_phone, province, ward, street_address)
                       values ('BS-9',%s,'a@x.vn','VNPAY','A','0912345678','P','W','S') returning id""", (U(),))[0][0]
    orr = "insert into order_refund_requests (attempt_id, order_id, attempt_role, reason, amount) values (%s,%s,'EXCESS','LATE_PAYMENT',%s)"
    att = U()
    cur.execute(orr, (att, oid, 100000))
    expect_error(cur, orr, (att, oid, 100000), "23505", "pk_order_refund_requests")
    expect_error(cur, orr, (U(), oid, 0), "23514", "ck_orr_amount")
    expect_error(cur, "update order_refund_requests set status = 'COMPLETED' where attempt_id = %s", (att,), "23514", "ck_orr_status")
    ob = ("insert into outbox_events (aggregate_type, aggregate_id, aggregate_seq, event_type, destination, payload, claim_token, locked_until)"
          " values ('ORDER',%s,%s,'X','catalog','{}',%s,%s)")
    agg = U()
    cur.execute(ob, (agg, 1, None, None))
    expect_error(cur, ob, (agg, 1, None, None), "23505", "uq_outbox_aggregate_seq")
    expect_error(cur, ob, (agg, 2, U(), None), "23514", "ck_outbox_lease")
    expect_error(cur, "update outbox_events set status = 'DISPATCHED' where aggregate_id = %s", (agg,), "23514", "ck_outbox_completed")
    cur.execute("update outbox_events set claim_token = gen_random_uuid(), locked_until = now() + interval '30 seconds' where aggregate_id = %s", (agg,))
    expect_error(cur, "update outbox_events set status = 'DISPATCHED', completed_at = now() where aggregate_id = %s", (agg,), "23514", "ck_outbox_lease")


def test_payment_one_open_attempt_refund_amount_fk_and_immutability(tx):
    cur = tx("payment_db")
    oid, uid = U(), U()
    att = ("insert into payment_attempts (order_id, order_code, user_id, txn_ref, amount, vnp_create_date, expires_at)"
           " values (%s,'BS-1',%s,%s,100000,'20261201010101', now() + interval '15 minutes') returning id")
    a1 = rows(cur, att, (oid, uid, "T1"))[0][0]
    expect_error(cur, att, (oid, uid, "T2"), "23505", "uq_attempts_one_open")
    cur.execute("update payment_attempts set status = 'FAILED' where id = %s", (a1,))
    rows(cur, att, (oid, uid, "T3"))
    ref = "insert into refunds (attempt_id, amount, attempt_role, reason, requested_by_type) values (%s,%s,'EXCESS','LATE_PAYMENT','SYSTEM') returning id"
    expect_error(cur, ref, (a1, 90000), "23503", "fk_refunds_attempt_amount")
    r1 = rows(cur, ref, (a1, 100000))[0][0]
    expect_error(cur, ref, (a1, 100000), "23505", "uq_refunds_attempt_id")
    cur.execute("update refunds set status = 'COMPLETED', reference_no = 'R-1', completed_by = %s, completed_at = now() where id = %s", (U(), r1))
    expect_error(cur, "update refunds set reference_no = 'R-2' where id = %s", (r1,), "23001")
    expect_error(cur, "delete from refunds where id = %s", (r1,), "23001")


def test_cod_record_requires_owner_unless_tombstone(tx):
    cur = tx("payment_db")
    expect_error(cur, "insert into cod_records (order_id, status, order_code, amount) values (%s,'COD_PENDING','BS-1',100000)", (U(),), "23514", "ck_cod_amount")
    cur.execute("insert into cod_records (order_id, status, order_code, amount, user_id) values (%s,'COD_PENDING','BS-1',100000,%s)", (U(), U()))
    cur.execute("insert into cod_records (order_id, status, is_tombstone) values (%s,'CANCELLED',true)", (U(),))


def test_payment_request_order_binding_and_provider_transaction_uniqueness(tx):
    cur = tx("payment_db")
    insert = """insert into payment_attempts (order_id, order_code, user_id, txn_ref, amount, vnp_create_date, expires_at)
                values (%s,'BS',%s,%s,5000,'20261201010101',now()+interval '5 minutes') returning id"""
    first, second, user = U(), U(), U()
    a = rows(cur, insert, (first, user, "A"))[0][0]
    b = rows(cur, insert, (second, user, "B"))[0][0]
    mapping = """insert into payment_attempt_requests (order_id, request_key, request_hash, attempt_id)
                 values (%s,%s,repeat('0',64),%s)"""
    cur.execute(mapping, (first, "request-key-1", a))
    expect_error(cur, mapping, (first, "request-key-2", b), "23503", "fk_par_order_attempt")
    paid = "update payment_attempts set status='PAID',vnp_transaction_no='42',paid_at=now() where id=%s"
    cur.execute(paid, (a,))
    expect_error(cur, paid, (b,), "23505", "uq_attempts_vnp_txn")


@pytest.mark.parametrize("table", ["legacy_payments", "legacy_payment_logs"])
def test_payment_archive_is_read_only(tx, table):
    cur = tx("payment_db")
    for sql in (f"insert into {table} default values", f"update {table} set id=id",
                f"delete from {table}", f"truncate {table} cascade"):
        expect_error(cur, sql, None, "23001")


def test_tracking_nulls_not_distinct_and_append_only(tx):
    cur = tx("shipping_db")
    sid = rows(cur, "insert into shipments (order_id, status, is_tombstone) values (%s,'CANCELLED',true) returning id", (U(),))[0][0]
    ev = "insert into tracking_events (shipment_id, status, public_description, actor_type) values (%s,'IN_TRANSIT','Dang van chuyen','SYSTEM') returning id"
    e1 = rows(cur, ev, (sid,))[0][0]
    expect_error(cur, ev, (sid,), "23505", "uq_tracking_once")
    expect_error(cur, "update tracking_events set public_description = 'x' where id = %s", (e1,), "23001")


def test_notification_secret_link_only_while_pending(tx):
    cur = tx("notification_db")
    ins = ("insert into notifications (event_key, type, source_service, recipient_email, status, secret_link)"
           " values (%s,'EMAIL_VERIFICATION','AUTH','a@x.vn',%s,%s)")
    cur.execute(ins, ("EMAIL_VERIFICATION:1", "PENDING", "https://example.test/verify-email.html#token=t"))
    expect_error(cur, ins, ("EMAIL_VERIFICATION:2", "SENT", "https://example.test/verify-email.html#token=t"), "23514", "ck_ntf_secret_link")
    expect_error(cur, ins, ("EMAIL_VERIFICATION:1", "PENDING", None), "23505", "uq_notifications_event_key")
