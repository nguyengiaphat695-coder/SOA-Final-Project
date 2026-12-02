from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import uuid4

import pytest

from .conftest import db_url, psycopg
from .test_migrations import _alembic


@pytest.fixture
def legacy(admin_url):
    name = f"mig_payment_contract_{uuid4().hex[:8]}"
    with psycopg.connect(admin_url, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    url = db_url(admin_url, name)
    result = _alembic("payment-service", url, "upgrade", "0002_expand")
    assert result.returncode == 0, result.stderr
    return url


def insert_payment(c, method="VNPAY", status="PAID", amount=5000, url=True, txn_no=None, order=None):
    id_, order, user = uuid4(), order or uuid4(), uuid4()
    ref = f"T{id_.hex}"
    args = {
        "vnp_CreateDate": "20261201120000", "vnp_ExpireDate": "20261201121500",
        "vnp_TxnRef": ref, "vnp_Amount": str(amount * 100), "vnp_SecureHash": "a" * 128,
    }
    created = datetime(2026, 12, 1, 5, tzinfo=timezone.utc)
    c.execute("""INSERT INTO payments (id, order_id, order_code, user_id, txn_ref, method, amount, status,
                 payment_url, vnp_transaction_no, created_at, updated_at)
                 VALUES (%s,%s,'BS',%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
              (id_, order, user, ref, method, amount, status,
               "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?" + urlencode(args) if url else None,
               txn_no, created, created))
    return id_, order


def migrate(url, *args):
    return _alembic("payment-service", url, *args)


CREATED = datetime(2026, 12, 1, 5, tzinfo=timezone.utc)


def add_log(c, payment, event, at, payload=None):
    c.execute("""INSERT INTO payment_logs(id,payment_id,event_type,raw_payload,is_valid_signature,created_at)
                 VALUES (%s,%s,%s,%s::jsonb,true,%s)""",
              (uuid4(), payment, event, payload if payload is not None else '{"reason": "order_cancelled"}', at))


def cancelled_cod(c, cancel_at=CREATED + timedelta(milliseconds=3)):
    """Legacy shape: CREATE_URL at creation, then status CANCELLED and one CANCEL log in the same commit."""
    cod, _ = insert_payment(c, method="COD", status="CANCELLED", url=False)
    add_log(c, cod, "CREATE_URL", CREATED, '{}')
    add_log(c, cod, "CANCEL", cancel_at)
    return cod


def test_payment_legacy_archive_matches_before_and_backfill_is_conservative(legacy):
    with psycopg.connect(legacy) as c:
        attempt, _ = insert_payment(c)
        cod = cancelled_cod(c)
        c.execute("""INSERT INTO payment_logs(id,payment_id,event_type,is_valid_signature,created_at,note)
                     VALUES (%s,%s,'RETURN_CALLBACK',true,now(),'kept')""", (uuid4(), attempt))
        before = [c.execute(f"SELECT to_jsonb(t) FROM {table} t ORDER BY id").fetchall()
                  for table in ("payments", "payment_logs")]
    result = migrate(legacy, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    assert "Payment archive before" in result.stderr and "Payment archive after" in result.stderr
    with psycopg.connect(legacy) as c:
        after = [c.execute(f"SELECT to_jsonb(t) FROM {table} t ORDER BY id").fetchall()
                 for table in ("legacy_payments", "legacy_payment_logs")]
        assert before == after
        assert c.execute("SELECT status, paid_at, vnp_transaction_no, payment_url FROM payment_attempts WHERE id=%s",
                         (attempt,)).fetchone() == ("UNCERTAIN", None, None, None)
        assert c.execute("SELECT status, cancelled_at FROM cod_records WHERE id=%s", (cod,)).fetchone() == (
            "CANCELLED", CREATED + timedelta(milliseconds=3))
        assert c.execute("SELECT count(*) FROM outbox_events").fetchone() == (0,)
    result = migrate(legacy, "downgrade", "0002_expand")
    assert result.returncode == 0, result.stderr
    with psycopg.connect(legacy) as c:
        assert c.execute("SELECT count(*) FROM payment_attempts").fetchone() == (0,)
        assert c.execute("SELECT event_type, note FROM payment_logs ORDER BY created_at, event_type").fetchall() == [
            ("CREATE_URL", None), ("CANCEL", None), ("RETURN_CALLBACK", "kept")]


@pytest.mark.parametrize(("data", "reason"), [
    ({"url": False}, "invalid signed PAY date fields"),
    ({"amount": 4999}, "amount below minimum"),
    ({"txn_no": "1" * 21}, "oversized VNPay transaction number"),
    ({"method": "COD"}, "without approved Shipping evidence"),
    ({"status": "COD_PENDING"}, "unsupported legacy method/status"),
])
def test_payment_invalid_legacy_precondition_keeps_expand_state(legacy, data, reason):
    with psycopg.connect(legacy) as c:
        insert_payment(c, **data)
        previous = c.execute("SELECT to_jsonb(p) FROM payments p").fetchall()
    result = migrate(legacy, "upgrade", "head")
    assert result.returncode != 0 and "no change made" in result.stderr and reason in result.stderr
    with psycopg.connect(legacy) as c:
        assert c.execute("SELECT version_num FROM alembic_version").fetchone() == ("0002_expand",)
        assert c.execute("SELECT to_jsonb(p) FROM payments p").fetchall() == previous
        assert c.execute("SELECT count(*) FROM payment_attempts").fetchone() == (0,)


@pytest.mark.parametrize("mutation", [
    "UPDATE payment_attempts SET last_query_at=now()",
    "UPDATE payment_attempts SET status='FAILED'",
    "DELETE FROM payment_attempts",
    "INSERT INTO payment_logs (event_type) VALUES ('IPN')",
    """INSERT INTO payment_attempts (order_id,order_code,user_id,txn_ref,amount,vnp_create_date,expires_at)
       VALUES (gen_random_uuid(),'BS',gen_random_uuid(),'new',5000,'20261201120000',now()+interval '5 min')""",
])
def test_payment_downgrade_refuses_changed_backfill_or_new_data(legacy, mutation):
    with psycopg.connect(legacy) as c:
        insert_payment(c)
    result = migrate(legacy, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    with psycopg.connect(legacy) as c:
        c.execute(mutation)
    result = migrate(legacy, "downgrade", "0002_expand")
    assert result.returncode != 0 and "downgrade refused" in result.stderr
    with psycopg.connect(legacy) as c:
        assert c.execute("SELECT version_num FROM alembic_version").fetchone() == ("0003_contract",)


def test_payment_cod_cancel_time_comes_only_from_verified_legacy_cancel_log(legacy):
    """C03: cancelled_at is the legacy CANCEL log time, never updated_at; downgrade re-derives it from the archive."""
    cancel_at = CREATED + timedelta(seconds=2)
    with psycopg.connect(legacy) as c:
        cod = cancelled_cod(c, cancel_at)
        c.execute("UPDATE payments SET updated_at=%s WHERE id=%s", (cancel_at - timedelta(milliseconds=2), cod))
    result = migrate(legacy, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    with psycopg.connect(legacy) as c:
        assert c.execute("SELECT cancelled_at, cancelled_at <> updated_at FROM cod_records WHERE id=%s",
                         (cod,)).fetchone() == (cancel_at, True)
    result = migrate(legacy, "downgrade", "0002_expand")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("arrange", "reason"), [
    ("missing", "COD CANCELLED without legacy CANCEL evidence"),
    ("only_other_events", "COD CANCELLED without legacy CANCEL evidence"),
    ("duplicate_cancel", "COD CANCELLED with conflicting CANCEL evidence"),
    ("other_reason", "COD CANCELLED with conflicting CANCEL evidence"),
    ("cancel_before_creation", "COD CANCELLED with conflicting CANCEL evidence"),
    ("cod_confirmed", "COD CANCELLED with conflicting CANCEL evidence"),
    ("event_after_cancel", "COD CANCELLED with conflicting CANCEL evidence"),
    ("updated_after_cancel", "COD CANCELLED with conflicting CANCEL evidence"),
    ("cancel_outside_commit", "COD CANCELLED with conflicting CANCEL evidence"),
    ("new_writer_columns", "COD CANCELLED with conflicting CANCEL evidence"),
])
def test_payment_cod_cancel_evidence_missing_or_conflicting_stops_without_change(legacy, arrange, reason):
    ok = CREATED + timedelta(milliseconds=3)
    with psycopg.connect(legacy) as c:
        if arrange in ("missing", "only_other_events"):
            cod, _ = insert_payment(c, method="COD", status="CANCELLED", url=False)
            if arrange == "only_other_events":
                add_log(c, cod, "CREATE_URL", CREATED, '{}')
        else:
            cod = cancelled_cod(c, CREATED - timedelta(seconds=1) if arrange == "cancel_before_creation" else ok)
        if arrange == "duplicate_cancel":
            add_log(c, cod, "CANCEL", ok)
        elif arrange == "other_reason":
            c.execute("UPDATE payment_logs SET raw_payload='{\"reason\": \"manual\"}' WHERE event_type='CANCEL'")
        elif arrange == "cod_confirmed":
            add_log(c, cod, "COD_CONFIRM", CREATED + timedelta(milliseconds=1), '{}')
        elif arrange == "event_after_cancel":
            add_log(c, cod, "SIGNATURE_INVALID", ok + timedelta(minutes=1), '{}')
        elif arrange == "updated_after_cancel":
            c.execute("UPDATE payments SET updated_at=%s WHERE id=%s", (ok + timedelta(minutes=1), cod))
        elif arrange == "cancel_outside_commit":
            c.execute("UPDATE payment_logs SET created_at=%s WHERE event_type='CANCEL'", (CREATED + timedelta(hours=1),))
        elif arrange == "new_writer_columns":
            c.execute("UPDATE payment_logs SET cod_record_id=gen_random_uuid() WHERE event_type='CANCEL'")
        previous = [c.execute(f"SELECT to_jsonb(t) FROM {table} t ORDER BY id").fetchall()
                    for table in ("payments", "payment_logs")]
    result = migrate(legacy, "upgrade", "head")
    assert result.returncode != 0 and "no change made" in result.stderr and reason in result.stderr
    with psycopg.connect(legacy) as c:
        assert c.execute("SELECT version_num FROM alembic_version").fetchone() == ("0002_expand",)
        assert [c.execute(f"SELECT to_jsonb(t) FROM {table} t ORDER BY id").fetchall()
                for table in ("payments", "payment_logs")] == previous
        assert c.execute("SELECT count(*) FROM cod_records").fetchone() == (0,)
