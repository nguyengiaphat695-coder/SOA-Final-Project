"""P6-05 against a dedicated Gateway, PostgreSQL, Mailpit and signed QueryDR mock."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest

from tests.conftest import parse_vnpay_payment_url, sign_vnpay_params
from tests.p603.conftest import cfg
from tests.p604.conftest import _db, docker, wait_healthy, wait_until

IPN = "/api/v1/payments/vnpay/ipn"
RETURN = "/api/v1/payments/vnpay/return"
ADMIN = "/api/v1/admin/payments/attempts"
S4 = "/internal/payment-attempts"


@pytest.fixture(scope="session")
def pay_db():
    return _db("PAYMENT_DB_NAME", "payment_db")


@pytest.fixture(scope="session")
def orders_db():
    return _db("ORDER_DB_NAME", "order_db")


@pytest.fixture(scope="session")
def ntf_db():
    return _db("NOTIFICATION_DB_NAME", "notification_db")


@pytest.fixture
def internal():
    headers = {"X-Internal-Token": cfg("INTERNAL_SERVICE_TOKEN"), "X-Service-Name": "order-service"}
    with httpx.Client(base_url=cfg("PAYMENT_INTERNAL_URL"), headers=headers, timeout=15) as c:
        yield c


@pytest.fixture
def query_mock():
    with httpx.Client(base_url=cfg("QUERY_MOCK_URL"), timeout=3) as c:
        yield c


@pytest.fixture
def checkout(customer_factory, book_factory, vnpay_order_factory):
    def make():
        customer = customer_factory()
        book = book_factory(stock_quantity=6)
        order = vnpay_order_factory(customer, book["id"], 1)
        return customer, book, order
    return make


def signed(params, secret):
    return {**params, "vnp_SecureHash": sign_vnpay_params(params, secret)}


def code(c, params, **kwargs):
    return c.get(IPN, params=params, **kwargs).json()["RspCode"]


def attempt(db, payment_url):
    ref = parse_vnpay_payment_url(payment_url)["vnp_TxnRef"]
    return db.one("SELECT id::text,status,txn_ref,amount FROM payment_attempts WHERE txn_ref=%(r)s", {"r": ref})


def retry(c, order, customer, key):
    return c.post(f"/api/v1/orders/{order['id']}/payments", headers={**customer[1], "Idempotency-Key": key})


def order_state(db, order_id):
    return db.one("SELECT status,payment_status,cancel_reason_code FROM orders WHERE id=%(o)s", {"o": order_id})


def available(c, book):
    return c.get(f"/api/v1/books/{book['id']}").json()["available"]


def concurrent(*calls):
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return [job.result() for job in [pool.submit(call) for call in calls]]


@pytest.mark.parametrize("state", ["FAILED", "EXPIRED", "PAID", "REFUND_PENDING", "REFUNDED"])
def test_s4_replay_current_state_without_link(internal, pay_db, state):
    order_id = str(uuid4())
    body = {"order_id": order_id, "order_code": "BS-test", "user_id": str(uuid4()), "amount": 5000, "request_key": "request-key-replay",
            "client_ip": "127.0.0.1", "order_deadline_at": (datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat()}
    first, second = concurrent(lambda: internal.post(S4, json=body), lambda: internal.post(S4, json=body))
    assert sorted([first.status_code, second.status_code]) == [200, 201]
    aid = first.json()["attempt_id"]
    assert aid == second.json()["attempt_id"]
    assert parse_vnpay_payment_url(first.json()["payment_url"])["vnp_TxnRef"] == "BS3P" + aid.replace("-", "")
    other = internal.post(S4, json=body | {"request_key": "new-other-key"})
    assert other.status_code == 200 and other.json()["attempt_id"] == aid
    assert internal.post(S4, json=body | {"amount": 5001}).json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert internal.post(S4, json=body | {"order_open": False}).json()["payment_url"] is None
    if state in {"PAID", "REFUND_PENDING", "REFUNDED"}:
        pay_db.all("""UPDATE payment_attempts SET status=%(s)s,vnp_transaction_no=%(n)s,paid_at=now() WHERE id=%(a)s RETURNING id""",
                   {"s": state, "n": str(uuid4().int % 10**18+1), "a": aid})
    else:
        pay_db.all("UPDATE payment_attempts SET status=%(s)s WHERE id=%(a)s RETURNING id", {"s": state, "a": aid})
    for key in (body["request_key"], "new-other-key"):
        answer = internal.post(S4, json=body | {"request_key": key})
        assert answer.status_code == 200 and answer.json()["replayed"]
        assert (answer.json()["attempt_id"], answer.json()["status"], answer.json()["payment_url"]) == (aid, state, None)
    assert pay_db.one("SELECT count(*) FROM payment_attempts WHERE order_id=%(o)s", {"o": order_id}) == (1,)
    if state in {"PAID", "REFUND_PENDING", "REFUNDED"}:
        assert internal.post(S4, json=body | {"request_key": "brand-new-key"}).json()["error"]["code"] == "PAYMENT_ALREADY_RECEIVED"


def test_ipn_validation_read_only_and_idor(http_client, pay_db, checkout, customer_factory, vnpay_callback_builder, vnpay_secret):
    owner, book, order = checkout()
    other = customer_factory()
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    aid, _, _, _ = attempt(pay_db, order["payment_url"])
    for bad, expected in [
        ({**params, "vnp_SecureHash": "0"*128}, "97"),
        (signed(params | {"vnp_TmnCode": "OTHER000"}, vnpay_secret), "99"),
        (signed(params | {"vnp_TxnRef": "BS3Punknown"}, vnpay_secret), "01"),
        (signed(params | {"vnp_Amount": "1"}, vnpay_secret), "04"),
        (signed({k: v for k, v in params.items() if k != "vnp_TransactionStatus"}, vnpay_secret), "99"),
        (list(params.items())+[("vnp_Amount", "1")], "99"),
    ]:
        assert code(http_client, bad) == expected
    assert http_client.get(RETURN, params=params).json()["status"] == "PENDING"
    assert http_client.get(RETURN, params=list(params.items())+[("vnp_Amount", "1")]).status_code == 400
    assert attempt(pay_db, order["payment_url"])[1] == "PENDING" and available(http_client, book) == 5
    assert retry(http_client, order, other, "other-owner-key").status_code == 404
    for path in (f"/api/v1/payments/attempts/{aid}", f"/api/v1/payments/orders/{order['id']}"):
        assert http_client.get(path, headers=other[1]).status_code == 404
    for path in (S4, S4 + "/reconcile", "/internal/refunds", "/internal/cod-records", f"/internal/orders/{order['id']}/payment-events"):
        assert http_client.post(path, headers={"X-Internal-Token": cfg("INTERNAL_SERVICE_TOKEN")}).status_code == 403
    incomplete = signed(params | {"vnp_PayDate": ""}, vnpay_secret)
    assert code(http_client, incomplete) == "99" == code(http_client, incomplete)
    assert attempt(pay_db, order["payment_url"])[1] == "UNCERTAIN"
    assert pay_db.one("SELECT paid_at FROM payment_attempts WHERE id=%(a)s", {"a": aid}) == (None,)
    assert pay_db.one("SELECT count(*) FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='ATTEMPT_PAID'", {"o": order["id"]}) == (0,)


def test_concurrent_ipn_one_transaction_number_then_query_and_admin_conflicts(
        http_client, admin_headers, checkout, pay_db, query_mock, vnpay_callback_builder, vnpay_secret):
    _, _, a = checkout()
    _, _, b = checkout()
    for order in (a, b):
        pay_db.all("UPDATE payment_attempts SET next_query_at=now()+interval '5 minutes' WHERE order_id=%(o)s RETURNING id",
                   {"o": order["id"]})
    fields = vnpay_callback_builder(a["payment_url"], "00", "00")
    duplicate = vnpay_callback_builder(b["payment_url"], "00", "00")
    duplicate = signed(duplicate | {"vnp_TransactionNo": fields["vnp_TransactionNo"]}, vnpay_secret)
    assert sorted(concurrent(lambda: code(http_client, fields), lambda: code(http_client, duplicate))) == ["00", "99"]
    aa, bb = [attempt(pay_db, o["payment_url"]) for o in (a, b)]
    loser = next(row for row in (aa, bb) if row[1] == "UNCERTAIN")
    aid, _, ref, amount = loser
    provider = {"vnp_ResponseCode": "00", "vnp_TransactionType": "01", "vnp_TransactionStatus": "00",
                "vnp_Amount": str(amount*100), "vnp_PayDate": fields["vnp_PayDate"], "vnp_TransactionNo": fields["vnp_TransactionNo"]}
    assert query_mock.put(f"/cases/{ref}", json={"fields": provider}).status_code == 200
    pay_db.all("UPDATE payment_attempts SET next_query_at=NULL WHERE id=%(a)s RETURNING id", {"a": aid})
    assert http_client.post(f"{ADMIN}/{aid}/reconcile", headers=admin_headers).status_code in (200, 502)
    assert wait_until(lambda: pay_db.one("""SELECT status FROM payment_attempts a WHERE a.id=%(a)s AND EXISTS
        (SELECT FROM payment_logs l WHERE l.attempt_id=a.id AND l.event_type='QUERYDR' AND l.signature_valid)""",
                                        {"a": aid}) == ("UNCERTAIN",))
    aged = {"a": aid}
    pay_db.all("UPDATE payment_attempts SET created_at=now()-interval '8 days' WHERE id=%(a)s RETURNING id", aged)
    body = {"result": "PAID", "evidence": {"reference": "sandbox-test", "txn_ref": ref, "amount": amount,
                                           "paid_at": datetime.now(timezone.utc).isoformat(), "transaction_no": fields["vnp_TransactionNo"]}}
    conflict = http_client.post(f"{ADMIN}/{aid}/resolve", headers=admin_headers, json=body)
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "TRANSACTION_CONFLICT"
    assert pay_db.one("SELECT status,review_flag FROM payment_attempts WHERE id=%(a)s", aged) == ("UNCERTAIN", "CONFLICT")
    assert pay_db.one("SELECT count(*) FROM payment_attempts WHERE vnp_transaction_no=%(n)s",
                      {"n": fields["vnp_TransactionNo"]}) == (1,)


def test_late_incomplete_old_attempt_keeps_open_unique_and_never_replays_link(
        http_client, checkout, pay_db, vnpay_callback_builder, vnpay_secret):
    owner, _, order = checkout()
    first = retry(http_client, order, owner, "active-key-001")
    assert first.status_code == 200
    fail = vnpay_callback_builder(order["payment_url"], "24", "02")
    assert code(http_client, fail) == "00"
    second = retry(http_client, order, owner, "active-key-002")
    assert second.status_code == 201
    pending = vnpay_callback_builder(order["payment_url"], "00", "00")
    assert code(http_client, signed(pending | {"vnp_PayDate": ""}, vnpay_secret)) == "99"
    assert attempt(pay_db, order["payment_url"])[1] == "FAILED"
    assert attempt(pay_db, second.json()["payment_url"])[1] == "PENDING"
    assert retry(http_client, order, owner, "active-key-001").json()["payment_url"] is None
    assert retry(http_client, order, owner, "active-key-002").json()["payment_url"] is None
    assert code(http_client, pending) == "00"
    assert retry(http_client, order, owner, "active-key-002").json()["payment_url"] is None
    assert pay_db.one("SELECT count(*) FROM payment_attempts WHERE order_id=%(o)s", {"o": order["id"]}) == (2,)


def test_query_94_shared_between_result_s5_admin_and_worker(http_client, admin_headers, checkout, internal, pay_db, query_mock):
    owner, _, order = checkout()
    aid, _, ref, amount = attempt(pay_db, order["payment_url"])
    assert query_mock.put(f"/cases/{ref}", json={"fields": {"vnp_ResponseCode": "94", "vnp_Amount": str(amount*100)},
                                                "delay": 0.5}).status_code == 200
    pay_db.all("UPDATE payment_attempts SET expires_at=now()-interval '1 second',created_at=now()-interval '10 minutes' WHERE id=%(a)s RETURNING id", {"a": aid})
    calls = [lambda: http_client.get(f"/api/v1/payments/attempts/{aid}", headers=owner[1]),
             lambda: internal.post(S4+"/reconcile", json={"order_id": order["id"]}),
             lambda: http_client.post(f"{ADMIN}/{aid}/reconcile", headers=admin_headers)]
    replies = concurrent(*calls)
    assert replies[0].status_code == replies[1].status_code == 200
    assert replies[1].json()["open_count"] == 1 and replies[1].json()["paid_attempt_id"] is None
    assert replies[2].status_code in (200, 502)
    assert wait_until(lambda: pay_db.one("SELECT status,next_query_at > now()+interval '4 minutes' FROM payment_attempts WHERE id=%(a)s",
                                         {"a": aid}) == ("UNCERTAIN", True))
    concurrent(*calls)
    assert query_mock.get(f"/cases/{ref}").json()["requests"] == 1


@pytest.mark.parametrize("reply,signature,expected", [("91", True, "EXPIRED"), ("91", False, "UNCERTAIN"), ("99", True, "UNCERTAIN")])
def test_expired_query_requires_signed_bound_91(http_client, checkout, internal, pay_db, query_mock, reply, signature, expected):
    _, _, order = checkout()
    aid, _, ref, amount = attempt(pay_db, order["payment_url"])
    assert query_mock.put(f"/cases/{ref}", json={"fields": {"vnp_ResponseCode": reply, "vnp_Amount": str(amount*100)},
                                                "signed": signature}).status_code == 200
    pay_db.all("UPDATE payment_attempts SET expires_at=now()-interval '1 second',created_at=now()-interval '10 minutes' WHERE id=%(a)s RETURNING id",
               {"a": aid})
    s5 = internal.post(S4+"/reconcile", json={"order_id": order["id"]})
    assert s5.status_code == 200 and s5.json()["attempts"][0]["countable"] is False
    assert wait_until(lambda: attempt(pay_db, order["payment_url"])[1] == expected)


def test_query_uses_server_ip_and_discards_unsigned_error(http_client, checkout, pay_db, query_mock):
    owner, _, order = checkout()
    attempt_id, _, ref, _ = attempt(pay_db, order["payment_url"])
    assert query_mock.put(f"/cases/{ref}", json={"unsigned_error": True}).status_code == 200
    reply = http_client.get(f"/api/v1/payments/attempts/{attempt_id}", headers=owner[1])
    assert reply.status_code == 200 and reply.json()["status"] == "PENDING"
    assert query_mock.get(f"/cases/{ref}").json() == {
        "requests": 1, "last_ip": cfg("VNPAY_QUERYDR_IP_ADDR", "127.0.0.1"),
    }
    assert pay_db.one("""SELECT signature_valid, response_code, note, raw_payload
                         FROM payment_logs WHERE attempt_id=%(a)s AND event_type='QUERYDR'""",
                      {"a": attempt_id}) == (False, None, "UNVERIFIED", {})


def test_query_negative_arrives_after_ipn(http_client, admin_headers, checkout, pay_db, query_mock, vnpay_callback_builder):
    _, _, order = checkout()
    aid, _, ref, amount = attempt(pay_db, order["payment_url"])
    fields = {"vnp_ResponseCode": "00", "vnp_TransactionType": "01", "vnp_TransactionStatus": "01", "vnp_Amount": str(amount*100)}
    assert query_mock.put(f"/cases/{ref}", json={"fields": fields, "hold": True}).status_code == 200
    with ThreadPoolExecutor(max_workers=1) as pool:
        query = pool.submit(http_client.post, f"{ADMIN}/{aid}/reconcile", headers=admin_headers)
        try:
            assert wait_until(lambda: query_mock.get(f"/cases/{ref}").json()["requests"] == 1, 4, .1)
            assert code(http_client, vnpay_callback_builder(order["payment_url"], "00", "00")) == "00"
        finally:
            assert query_mock.post(f"/cases/{ref}/release").status_code == 200
        assert query.result().status_code == 502
    assert attempt(pay_db, order["payment_url"])[1] == "PAID"
    assert pay_db.one("SELECT note FROM payment_logs WHERE attempt_id=%(a)s AND event_type='QUERYDR' ORDER BY id DESC LIMIT 1",
                      {"a": aid}) == ("STALE_RESULT",)


def test_repro_06_late_receipt_refunds_once_and_keeps_inventory_released(
        http_client, checkout, pay_db, orders_db, ntf_db, vnpay_callback_builder):
    owner, book, order = checkout()
    oid = order["id"]
    assert available(http_client, book) == 5
    cancelled = http_client.post(f"/api/v1/orders/{oid}/cancel", headers=owner[1], json={"reason_code": "OTHER"})
    assert cancelled.status_code == 200
    assert wait_until(lambda: available(http_client, book) == 6)
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    assert sorted(concurrent(*(lambda: code(http_client, params) for _ in range(10)))) == ["00"]+["02"]*9
    aid, _, _, amount = attempt(pay_db, order["payment_url"])
    assert wait_until(lambda: attempt(pay_db, order["payment_url"])[1] == "REFUND_PENDING")
    assert order_state(orders_db, oid)[:2] == ("CANCELLED", "REFUND_PENDING")
    assert pay_db.all("SELECT reason,amount,status FROM refunds WHERE attempt_id=%(a)s", {"a": aid}) == [("LATE_PAYMENT", amount, "REQUESTED")]
    assert orders_db.all("SELECT reason,amount,status FROM order_refund_requests WHERE order_id=%(o)s", {"o": oid}) == [
        ("LATE_PAYMENT", amount, "REQUESTED")]
    assert wait_until(lambda: ntf_db.all("SELECT status FROM notifications WHERE event_key=%(k)s",
                                        {"k": f"REFUND_REQUESTED:{order['order_code']}:{aid}"}) == [("SENT",)])
    assert available(http_client, book) == 6
    assert orders_db.one("SELECT count(*) FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='CREATE_SHIPMENT'", {"o": oid}) == (0,)


def test_repro_12_repayment_window_and_expiry(http_client, checkout, orders_db, pay_db, vnpay_callback_builder):
    owner, book, order = checkout()
    oid = order["id"]
    assert code(http_client, vnpay_callback_builder(order["payment_url"], "24", "02")) == "00"
    assert retry(http_client, order, owner, "retry-repro-12").status_code == 201
    assert http_client.get("/js/orders.js").status_code == 200
    orders_db.all("UPDATE orders SET payment_deadline_at=now()+interval '1 minute' WHERE id=%(o)s RETURNING id", {"o": oid})
    too_late = retry(http_client, order, owner, "retry-after-window")
    assert too_late.status_code == 409 and too_late.json()["error"]["code"] == "PAYMENT_WINDOW_CLOSED"
    pay_db.all("UPDATE payment_attempts SET status='EXPIRED' WHERE order_id=%(o)s AND status='PENDING' RETURNING id", {"o": oid})
    orders_db.all("UPDATE orders SET payment_deadline_at=now()-interval '6 minutes' WHERE id=%(o)s RETURNING id", {"o": oid})
    assert wait_until(lambda: order_state(orders_db, oid) == ("CANCELLED", "VOID", "PAYMENT_EXPIRED"))
    assert wait_until(lambda: available(http_client, book) == 6)
    assert orders_db.one("""SELECT count(*) FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='RELEASE_RESERVATION'""",
                         {"o": oid}) == (1,)


def test_order_unavailable_after_ipn_and_recovers(http_client, checkout, pay_db, orders_db, vnpay_callback_builder):
    _, _, order = checkout()
    container = f"{cfg('TEST_STACK_PREFIX', 'bs3p-p605')}-order-service"
    docker("stop", container)
    try:
        assert code(http_client, vnpay_callback_builder(order["payment_url"], "00", "00")) == "00"
        assert attempt(pay_db, order["payment_url"])[1] == "PAID"
        assert order_state(orders_db, order["id"])[:2] == ("PENDING_PAYMENT", "UNPAID")
        assert pay_db.one("SELECT status FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='ATTEMPT_PAID'",
                          {"o": order["id"]}) == ("PENDING",)
    finally:
        docker("start", container)
        wait_healthy(container)
    assert wait_until(lambda: order_state(orders_db, order["id"])[:2] == ("CONFIRMED", "PAID"), 45)


def test_payment_process_dies_after_ipn_commit(http_client, internal, checkout, pay_db, orders_db, vnpay_callback_builder):
    _, _, order = checkout()
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    container = f"{cfg('TEST_STACK_PREFIX', 'bs3p-p605')}-payment-service"
    with pytest.raises(httpx.TransportError):
        internal.get(IPN, params=params, headers={"X-Request-ID": "test-payment-ipn-after-commit"})
    wait_healthy(container)
    assert code(http_client, params) == "02"
    assert pay_db.one("SELECT count(*) FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='ATTEMPT_PAID'",
                      {"o": order["id"]}) == (1,)
    assert wait_until(lambda: order_state(orders_db, order["id"])[:2] == ("CONFIRMED", "PAID"), 45)


def test_payment_outbox_crash_after_http_replays_without_double_count(http_client, checkout, pay_db, orders_db,
                                                                   vnpay_callback_builder):
    _, _, order = checkout()
    oid = order["id"]
    container = f"{cfg('TEST_STACK_PREFIX', 'bs3p-p605')}-payment-service"
    restarts = int(docker("inspect", "-f", "{{.RestartCount}}", container))
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    assert code(http_client, params, headers={"X-Request-ID": "test-payment-outbox-after-send"}) == "00"
    assert wait_until(lambda: int(docker("inspect", "-f", "{{.RestartCount}}", container)) > restarts, 30)
    assert order_state(orders_db, oid)[:2] == ("CONFIRMED", "PAID")
    assert wait_until(lambda: pay_db.one("""SELECT status,attempts,claim_token IS NULL FROM outbox_events
                                         WHERE aggregate_id=%(o)s AND event_type='ATTEMPT_PAID'""",
                                        {"o": oid}) == ("DISPATCHED", 2, True), 60)
    assert orders_db.one("""SELECT count(*) FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='PAYMENT_CONFIRMED'""",
                         {"o": oid}) == (1,)


def test_cod_tombstone_and_enabled_payment_backoff_blocks_fifo(http_client, internal, customer_factory,
                                                               book_factory, place_order, pay_db, orders_db):
    oid = str(uuid4())
    tomb = internal.post(f"/internal/cod-records/{oid}/cancel", json={"reason": "ORDER_CANCELLED"})
    body = {"order_id": oid, "order_code": "BS-tombstone", "user_id": str(uuid4()), "amount": 9000}
    delayed = internal.post("/internal/cod-records", json=body)
    assert tomb.status_code == delayed.status_code == 200
    assert tomb.json() == delayed.json() and delayed.json()["status"] == "CANCELLED"
    assert pay_db.one("SELECT is_tombstone,amount,user_id FROM cod_records WHERE order_id=%(o)s", {"o": oid}) == (True, None, None)

    owner = customer_factory()
    book = book_factory(stock_quantity=6)
    assert http_client.post("/api/v1/cart/items", headers=owner[1], json={"book_id": book["id"], "quantity": 1}).status_code == 200
    container = f"{cfg('TEST_STACK_PREFIX', 'bs3p-p605')}-payment-service"
    docker("stop", container)
    try:
        placed, _ = place_order(owner[1], owner[0]["address_id"], "COD")
        assert placed.status_code == 201
        oid = placed.json()["order_id"]
        assert http_client.post(f"/api/v1/orders/{oid}/cancel", headers=owner[1], json={"reason_code": "OTHER"}).status_code == 200
        def events():
            return dict(orders_db.all("SELECT event_type,ARRAY[status,attempts::text] FROM outbox_events WHERE aggregate_id=%(o)s", {"o": oid}))
        assert wait_until(lambda: int(events()["CREATE_COD"][1]) > 0)
        assert events()["ORDER_PLACED"] == events()["RELEASE_RESERVATION"] == events()["CANCEL_COD"] == ["PENDING", "0"]
        assert events()["CREATE_SHIPMENT"] == events()["CANCEL_SHIPMENT"] == ["PENDING", "0"]
        assert available(http_client, book) == 5
    finally:
        docker("start", container)
        wait_healthy(container)
    assert wait_until(lambda: events()["ORDER_CANCELLED"][0] == "DISPATCHED", 60)
    assert events()["CREATE_COD"][0] == events()["CANCEL_COD"][0] == "DISPATCHED"
    if cfg("TEST_STACK_PREFIX", "") == "bs3p-p610-qa":
        assert wait_until(lambda: {value[0] for value in events().values()} == {"DISPATCHED"}, 60)
        assert _db("SHIPPING_DB_NAME", "shipping_db").one(
            "SELECT count(*) FROM shipments WHERE order_id=%(o)s AND status='CANCELLED'", {"o": oid}
        ) == (1,)
    else:
        assert events()["CREATE_SHIPMENT"] == events()["CANCEL_SHIPMENT"] == ["PENDING", "0"]
    assert pay_db.one("SELECT status,is_tombstone FROM cod_records WHERE order_id=%(o)s", {"o": oid}) == ("CANCELLED", False)
    assert available(http_client, book) == 6


def test_s5_refunding_attempt_is_never_countable(http_client, internal, checkout, pay_db, orders_db):
    _, book, order = checkout()
    oid = order["id"]
    aid, _, _, _ = attempt(pay_db, order["payment_url"])
    pay_db.all("""UPDATE payment_attempts SET status='REFUND_PENDING',paid_at=now(),vnp_transaction_no=%(n)s
                   WHERE id=%(a)s RETURNING id""", {"a": aid, "n": str(uuid4().int % 10**18+1)})
    read = internal.post(S4+"/reconcile", json={"order_id": oid}).json()
    assert read["has_paid"] and read["paid_attempt_id"] is None and read["open_count"] == 0
    assert len(read["attempts"]) == 1 and read["attempts"][0]["countable"] is False
    orders_db.all("UPDATE orders SET payment_deadline_at=now()-interval '6 minutes' WHERE id=%(o)s RETURNING id", {"o": oid})
    assert wait_until(lambda: order_state(orders_db, oid) == ("CANCELLED", "VOID", "PAYMENT_UNCONFIRMED"))
    assert wait_until(lambda: available(http_client, book) == 6)


def test_s5_unavailable_grace_then_expiry_and_late_money(http_client, checkout, pay_db, orders_db, vnpay_callback_builder):
    _, book, order = checkout()
    oid = order["id"]
    container = f"{cfg('TEST_STACK_PREFIX', 'bs3p-p605')}-payment-service"
    order_container = f"{cfg('TEST_STACK_PREFIX', 'bs3p-p605')}-order-service"
    docker("stop", container)
    try:
        orders_db.all("UPDATE orders SET payment_deadline_at=now()-interval '1 minute' WHERE id=%(o)s RETURNING id", {"o": oid})
        assert wait_until(lambda: oid in docker("logs", "--since", "25s", order_container), 20, .5)
        assert order_state(orders_db, oid) == ("PENDING_PAYMENT", "UNPAID", None)
        orders_db.all("UPDATE orders SET payment_deadline_at=now()-interval '6 minutes' WHERE id=%(o)s RETURNING id", {"o": oid})
        assert wait_until(lambda: order_state(orders_db, oid) == ("CANCELLED", "VOID", "PAYMENT_UNCONFIRMED"))
        assert wait_until(lambda: available(http_client, book) == 6)
    finally:
        docker("start", container)
        wait_healthy(container)
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    assert code(http_client, params) == "00" and code(http_client, params) == "02"
    assert wait_until(lambda: attempt(pay_db, order["payment_url"])[1] == "REFUND_PENDING")
    assert order_state(orders_db, oid) == ("CANCELLED", "REFUND_PENDING", "PAYMENT_UNCONFIRMED")
    assert orders_db.one("SELECT count(*) FROM order_refund_requests WHERE order_id=%(o)s", {"o": oid}) == (1,)


def test_vnpay_logs_exclude_request_signature_and_secrets(http_client, checkout, vnpay_callback_builder, vnpay_secret):
    _, _, order = checkout()
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    assert code(http_client, params) == "00"
    prefix = cfg("TEST_STACK_PREFIX", "bs3p-p605")
    for service in ("api-gateway", "payment-service", "order-service"):
        logs = docker("logs", f"{prefix}-{service}")
        for value in (vnpay_secret, cfg("INTERNAL_SERVICE_TOKEN"), params["vnp_SecureHash"], "vnp_SecureHash=", "@test.bookstore3p.vn"):
            assert value not in logs, f"Unexpected payment material in {service} logs"


def test_three_verified_money_sources_race_for_same_number(
        http_client, admin_headers, checkout, pay_db, query_mock, vnpay_callback_builder):
    _, _, ipn_order = checkout()
    _, _, query_order = checkout()
    _, _, admin_order = checkout()
    query_id, _, query_ref, query_amount = attempt(pay_db, query_order["payment_url"])
    admin_id, _, admin_ref, admin_amount = attempt(pay_db, admin_order["payment_url"])
    assert code(http_client, vnpay_callback_builder(admin_order["payment_url"], "07", "07")) == "00"
    pay_db.all("""UPDATE payment_attempts SET created_at=now()-interval '8 days',next_query_at=now()+interval '1 hour'
                   WHERE id=%(a)s RETURNING id""", {"a": admin_id})
    params = vnpay_callback_builder(ipn_order["payment_url"], "00", "00")
    query_fields = {"vnp_TransactionNo": params["vnp_TransactionNo"], "vnp_PayDate": params["vnp_PayDate"],
                    "vnp_ResponseCode": "00", "vnp_TransactionStatus": "00", "vnp_TransactionType": "01",
                    "vnp_Amount": str(query_amount*100)}
    assert query_mock.put(f"/cases/{query_ref}", json={"fields": query_fields}).status_code == 200
    evidence = {"reference": "approved-test-evidence", "txn_ref": admin_ref, "amount": admin_amount,
                "paid_at": datetime.now(timezone.utc).isoformat(), "transaction_no": params["vnp_TransactionNo"]}
    ipn, query, manual = concurrent(
        lambda: code(http_client, params),
        lambda: http_client.post(f"{ADMIN}/{query_id}/reconcile", headers=admin_headers),
        lambda: http_client.post(f"{ADMIN}/{admin_id}/resolve", headers=admin_headers, json={"result": "PAID", "evidence": evidence}),
    )
    assert ipn in ("00", "99") and query.status_code in (200, 502) and manual.status_code in (200, 409)
    assert sum((ipn == "00", query.status_code == 200, manual.status_code == 200)) == 1
    assert pay_db.one("SELECT count(*) FROM payment_attempts WHERE vnp_transaction_no=%(n)s", {"n": params["vnp_TransactionNo"]}) == (1,)


def test_s5_paid_reply_after_order_cancel_keeps_late_refund_semantics(
        http_client, checkout, pay_db, orders_db, query_mock, vnpay_callback_builder):
    owner, book, order = checkout()
    oid = order["id"]
    aid, _, ref, amount = attempt(pay_db, order["payment_url"])
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    fields = {key: params[key] for key in ("vnp_TransactionNo", "vnp_PayDate")}
    fields |= {"vnp_ResponseCode": "00", "vnp_TransactionStatus": "00", "vnp_TransactionType": "01", "vnp_Amount": str(amount*100)}
    assert query_mock.put(f"/cases/{ref}", json={"fields": fields, "hold": True}).status_code == 200
    orders_db.all("UPDATE orders SET payment_deadline_at=now()-interval '6 minutes' WHERE id=%(o)s RETURNING id", {"o": oid})
    try:
        assert wait_until(lambda: query_mock.get(f"/cases/{ref}").json()["requests"] == 1, 15, .15)
        cancelled = http_client.post(f"/api/v1/orders/{oid}/cancel", headers=owner[1], json={"reason_code": "OTHER"})
        assert cancelled.status_code == 200
    finally:
        assert query_mock.post(f"/cases/{ref}/release").status_code == 200
    assert wait_until(lambda: order_state(orders_db, oid)[:2] == ("CANCELLED", "REFUND_PENDING"), 25)
    assert wait_until(lambda: pay_db.all("SELECT reason,amount,status FROM refunds WHERE attempt_id=%(a)s", {"a": aid})
                      == [("LATE_PAYMENT", amount, "REQUESTED")])
    assert wait_until(lambda: available(http_client, book) == 6)
    assert orders_db.one("""SELECT count(*) FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='CREATE_SHIPMENT'""",
                         {"o": oid}) == (0,)


def test_payment_outage_preserves_new_orders_and_blocks_refund_followers(
        http_client, checkout, customer_factory, book_factory, place_order, orders_db, pay_db, vnpay_callback_builder):
    owner, book, paid_order = checkout()
    oid = paid_order["id"]
    assert code(http_client, vnpay_callback_builder(paid_order["payment_url"], "00", "00")) == "00"
    assert wait_until(lambda: order_state(orders_db, oid)[:2] == ("CONFIRMED", "PAID"))
    other = customer_factory()
    reserve = book_factory(stock_quantity=6)
    assert http_client.post("/api/v1/cart/items", headers=other[1], json={"book_id": reserve["id"], "quantity": 1}).status_code == 200
    container = f"{cfg('TEST_STACK_PREFIX', 'bs3p-p605')}-payment-service"
    docker("stop", container)
    try:
        cancel = http_client.post(f"/api/v1/orders/{oid}/cancel", headers=owner[1], json={"reason_code": "OTHER"})
        assert cancel.status_code == 200 and cancel.json()["payment_status"] == "REFUND_PENDING"
        result, _ = place_order(other[1], other[0]["address_id"], "VNPAY")
        assert result.status_code == 201
        new_order = result.json()
        new_order["id"] = new_order["order_id"]
        assert new_order["status"] == "PENDING_PAYMENT" and new_order["payment_url"] is None
        missing = retry(http_client, new_order, other, "payment-recovery-key")
        assert missing.status_code == 503 and missing.json()["error"]["code"] == "PAYMENT_UNAVAILABLE"
        assert pay_db.one("SELECT count(*) FROM payment_attempts WHERE order_id=%(o)s", {"o": new_order["id"]}) == (0,)
        def status_of(kind):
            return orders_db.one("SELECT status,attempts FROM outbox_events WHERE aggregate_id=%(o)s AND event_type=%(kind)s",
                                 {"o": oid, "kind": kind})
        assert wait_until(lambda: status_of("REQUEST_REFUND")[1] > 0)
        assert status_of("REFUND_REQUESTED") == status_of("ORDER_CANCELLED") == ("PENDING", 0)
        assert wait_until(lambda: available(http_client, book) == 6)
        assert available(http_client, reserve) == 5
    finally:
        docker("start", container)
        wait_healthy(container)
    replay = retry(http_client, new_order, other, "payment-recovery-key")
    assert replay.status_code == 201 and replay.json()["status"] == "PENDING"
    assert wait_until(lambda: status_of("ORDER_CANCELLED")[0] == "DISPATCHED", 60)
    aid, _, _, amount = attempt(pay_db, paid_order["payment_url"])
    assert pay_db.all("SELECT amount,status FROM refunds WHERE attempt_id=%(a)s", {"a": aid}) == [(amount, "REQUESTED")]
    assert available(http_client, book) == 6 and available(http_client, reserve) == 5
