"""UC13 / UC14 / UC21 (part): history, list visibility, cancellation matrix, refund REQUEST (never a refund done)."""
from tests.conftest import get_config, parse_vnpay_payment_url
from tests.p604.conftest import (add, available, body_from, docker, outbox, place, post_order, preview, reservation,
                                 wait_healthy, wait_until)


def test_ac_ord_01_02_history_list_and_failed_hidden(gw, admin, shopper, make_book, set_price):
    s, other = shopper(), shopper()
    book = make_book(stock=10, price=100000)
    add(gw, s, book["id"], 1)
    ok, _ = place(gw, s)
    assert ok.status_code == 201
    add(gw, s, book["id"], 1)
    stale = preview(gw, s).json()
    set_price(book, 120000)
    failed = post_order(gw, s, body_from(s, stale))
    assert failed.status_code == 409
    failed_id = gw.get("/api/v1/admin/orders", headers=admin, params={"queue": "failed", "size": 100}).json()["items"]
    mine_failed = [o["id"] for o in failed_id if o["user_id"] == s.user_id]
    assert len(mine_failed) == 1

    lst = gw.get("/api/v1/orders", headers=s.headers).json()
    assert [o["id"] for o in lst["items"]] == [ok.json()["order_id"]] and lst["total"] == 1
    assert gw.get(f"/api/v1/orders/{mine_failed[0]}", headers=s.headers).status_code == 404       # BR-CHK-08
    assert gw.get(f"/api/v1/orders/{mine_failed[0]}", headers=other.headers).status_code == 404
    assert gw.get("/api/v1/orders", headers=other.headers).json()["total"] == 0
    assert gw.get("/api/v1/orders", headers=s.headers, params={"status": "CANCELLED"}).json()["total"] == 0

    fd = gw.get(f"/api/v1/admin/orders/{mine_failed[0]}", headers=admin).json()
    assert [(h["from_status"], h["to_status"], h["actor_type"], h["reason"]) for h in fd["history"]] == [
        (None, "CREATING", "CUSTOMER", "Bắt đầu đặt hàng"), ("CREATING", "FAILED", "SYSTEM", "CHECKOUT_CHANGED")]
    assert [e["event_type"] for e in fd["outbox"]] == ["RELEASE_RESERVATION"]                     # no ORDER_PLACED mail

    oid = ok.json()["order_id"]
    sp = gw.post(f"/api/v1/admin/orders/{oid}/start-processing", headers=admin)
    assert sp.status_code == 200 and sp.json()["status"] == "PROCESSING"
    assert gw.post(f"/api/v1/admin/orders/{oid}/start-processing", headers=admin).status_code == 409
    d = gw.get(f"/api/v1/orders/{oid}", headers=s.headers).json()
    assert [(h["to_status"], h["actor_type"]) for h in d["history"]] == [("CREATING", "CUSTOMER"), ("CONFIRMED", "SYSTEM"),
                                                                         ("PROCESSING", "ADMIN")]
    assert all(h["created_at"] for h in d["history"])
    assert "outbox" not in d                                                                       # admin-only


def test_ac_can_01_and_admin_cancel_processing(gw, admin, shopper, make_book, order_db):
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    oid = place(gw, s)[0].json()["order_id"]
    assert gw.post(f"/api/v1/admin/orders/{oid}/start-processing", headers=admin).status_code == 200
    r = gw.post(f"/api/v1/orders/{oid}/cancel", headers=s.headers, json={"reason_code": "CHANGED_MIND"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_CANCELLABLE"                 # AC-CAN-01
    assert gw.post(f"/api/v1/admin/orders/{oid}/cancel", headers=admin, json={"reason": "abc"}).status_code == 422
    r = gw.post(f"/api/v1/admin/orders/{oid}/cancel", headers=admin, json={"reason": "Hết hàng thật khi đóng gói"})
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED" and r.json()["payment_status"] == "VOID"
    hist = gw.get(f"/api/v1/admin/orders/{oid}", headers=admin).json()["history"][-1]
    assert (hist["from_status"], hist["to_status"], hist["actor_type"], hist["reason"]) == ("PROCESSING", "CANCELLED", "ADMIN",
                                                                                              "Hết hàng thật khi đóng gói")
    seq = [(e[1], e[2]) for e in outbox(order_db, oid)][3:]
    assert seq == [("RELEASE_RESERVATION", "catalog"), ("CANCEL_SHIPMENT", "shipping"), ("CANCEL_COD", "payment"),
                   ("ORDER_CANCELLED", "notification")]
    assert wait_until(lambda: available(gw, book["id"]) == 5)


def test_ac_ord_03_and_unpaid_vnpay_cancel(gw, admin, shopper, make_book, order_db):
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 1)
    r, _ = place(gw, s, method="VNPAY")
    oid = r.json()["order_id"]
    assert r.json()["status"] == "PENDING_PAYMENT"
    assert parse_vnpay_payment_url(r.json()["payment_url"])["vnp_TxnRef"].startswith("BS3P")
    sp = gw.post(f"/api/v1/admin/orders/{oid}/start-processing", headers=admin)
    assert sp.status_code == 409 and sp.json()["error"]["code"] == "NOT_PAID"                     # AC-ORD-03
    c = gw.post(f"/api/v1/orders/{oid}/cancel", headers=s.headers, json={"reason_code": "OTHER", "note": "đổi phương thức"})
    assert c.status_code == 200 and c.json()["payment_status"] == "VOID"
    assert order_db.one("SELECT count(*) FROM order_refund_requests WHERE order_id = %(o)s", {"o": oid}) == (0,)
    assert [(e[1], e[2]) for e in outbox(order_db, oid)] == [("ORDER_PLACED", "notification"), ("RELEASE_RESERVATION", "catalog"),
                                                             ("ORDER_CANCELLED", "notification")]
    assert order_db.one("SELECT cancel_reason_code, cancel_note FROM orders WHERE id = %(o)s", {"o": oid}) == (
        "CUSTOMER_REQUEST", "Lý do khác: đổi phương thức")


def test_ac_can_02_paid_vnpay_cancel_requests_refund_only(gw, shopper, make_book, make_voucher, order_db, vnpay_callback_builder):
    """The cancellation records a refund obligation and dispatches it to Payment."""
    s = shopper()
    book = make_book(stock=5, price=200000)
    add(gw, s, book["id"], 1)
    v = make_voucher(discount_type="FIXED", discount_value=20000, min_order_amount=100000)
    r, _ = place(gw, s, method="VNPAY", voucher=v["code"])
    oid, total = r.json()["order_id"], r.json()["total"]
    assert total == 200000 - 20000 + 18000
    paid = vnpay_callback_builder(r.json()["payment_url"], "00", "00")
    assert gw.get("/api/v1/payments/vnpay/ipn", params=paid).json()["RspCode"] == "00"
    assert wait_until(lambda: order_db.one("SELECT payment_status FROM orders WHERE id=%(o)s", {"o": oid}) == ("PAID",))
    c = gw.post(f"/api/v1/orders/{oid}/cancel", headers=s.headers, json={"reason_code": "CHANGED_MIND"})
    assert c.status_code == 200 and c.json()["status"] == "CANCELLED" and c.json()["payment_status"] == "REFUND_PENDING"
    req = order_db.all("SELECT attempt_role, reason, amount, status, completed_at FROM order_refund_requests WHERE order_id = %(o)s", {"o": oid})
    assert len(req) == 1 and req[0][2] == total and req[0][3] == "REQUESTED" and req[0][4] is None   # AC-VOU-05: amount after discount
    assert order_db.one("SELECT status FROM voucher_redemptions WHERE order_id = %(o)s", {"o": oid}) == ("RELEASED",)
    assert wait_until(lambda: next(e for e in outbox(order_db, oid) if e[1] == "REQUEST_REFUND")[3] == "DISPATCHED")
    assert wait_until(lambda: available(gw, book["id"]) == 5)
    d = gw.get(f"/api/v1/orders/{oid}", headers=s.headers).json()
    assert d["refund_requests"][0]["status"] == "REQUESTED"


def test_admin_summary_shows_parked_backlog(gw, admin, shopper, make_book, order_db):
    customer = shopper()
    add(gw, customer, make_book(stock=3)["id"], 1)
    placed, _ = place(gw, customer)
    assert placed.status_code == 201
    order_id = placed.json()["order_id"]
    r = gw.get("/api/v1/admin/orders/summary", headers=admin)
    assert r.status_code == 200
    assert r.json()["orders_by_status"].get("CONFIRMED", 0) >= 1
    assert gw.get("/api/v1/admin/orders/summary", headers=customer.headers).status_code == 403

    project = get_config("TEST_STACK_PREFIX", "")
    if project != "bs3p-p610-qa":
        assert r.json()["outbox_pending"]["shipping"]["count"] >= 1
        return

    def event_status(kind):
        return next((row[3] for row in outbox(order_db, order_id) if row[1] == kind), None)

    assert wait_until(lambda: event_status("CREATE_SHIPMENT") == "DISPATCHED", 45)
    shipping = f"{project}-shipping-service"
    docker("stop", shipping)
    try:
        cancelled = gw.post(f"/api/v1/orders/{order_id}/cancel", headers=customer.headers,
                            json={"reason_code": "CHANGE_ADDRESS"})
        assert cancelled.status_code == 200
        assert event_status("CANCEL_SHIPMENT") == "PENDING"
        pending = gw.get("/api/v1/admin/orders/summary", headers=admin)
        assert pending.status_code == 200 and pending.json()["outbox_pending"]["shipping"]["count"] >= 1
    finally:
        docker("start", shipping)
        wait_healthy(shipping)
    assert wait_until(lambda: event_status("CANCEL_SHIPMENT") == "DISPATCHED", 90)


def test_migrated_order_keeps_its_uuid5_reservation_key(gw, admin, shopper, make_book, order_db, cat_db, catalog_internal):
    """UUID5(order_code) -> order_id transition: a baseline order (identified by its MIGRATION history row) is released
    under uuid5(order_code), the key its reservation was created with; no second reservation under its order id."""
    import uuid as _uuid
    from bookstore_shared.contracts import legacy_reservation_id
    s = shopper()
    book = make_book(stock=6, price=100000)
    oid, code = str(_uuid.uuid4()), f"BK3P-MIG-{_uuid.uuid4().hex[:6].upper()}"
    key = str(legacy_reservation_id(code))
    assert catalog_internal.post("/internal/reservations", json={"order_id": key, "items": [{"book_id": book["id"], "quantity": 2}]}).status_code in (200, 201)
    order_db.all("""INSERT INTO orders (id, order_code, user_id, customer_email, status, payment_method, payment_status, subtotal, discount_amount,
                                        shipping_fee, total_amount, recipient_name, recipient_phone, province, ward, street_address, legacy_district)
                    VALUES (%(o)s, %(c)s, %(u)s, %(e)s, 'CONFIRMED', 'COD', 'UNPAID', 200000, 0, 18000, 218000, 'Khách Cũ', '0912345678',
                            'TP. Hồ Chí Minh', 'Phường Bến Nghé', '1 Lê Lợi', 'Quận 1') RETURNING id""",
                 {"o": oid, "c": code, "u": s.user_id, "e": s.email})
    order_db.all("""INSERT INTO order_items (order_id, book_id, title_snapshot, isbn_snapshot, unit_price, quantity, line_total)
                    VALUES (%(o)s, %(b)s, 'Sách cũ', %(i)s, 100000, 2, 200000) RETURNING order_id""", {"o": oid, "b": book["id"], "i": book["isbn13"]})
    order_db.all("""INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, reason)
                    VALUES (%(o)s, NULL, 'CONFIRMED', 'SYSTEM', 'MIGRATION: test') RETURNING id""", {"o": oid})
    assert available(gw, book["id"]) == 4
    r = gw.post(f"/api/v1/admin/orders/{oid}/cancel", headers=admin, json={"reason": "Hủy đơn chuyển đổi (kiểm thử)"})
    assert r.status_code == 200, r.text
    assert wait_until(lambda: reservation(cat_db, key) == ("RELEASED", False))
    assert available(gw, book["id"]) == 6
    assert reservation(cat_db, oid) is None                                     # never a reservation under the order id
    payload = order_db.one("SELECT payload->>'reservation_id' FROM outbox_events WHERE aggregate_id = %(o)s AND event_type = 'RELEASE_RESERVATION'", {"o": oid})
    assert payload == (key,)
