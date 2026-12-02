"""UC11 / UC27 vouchers: AC-VOU-01/04/06/07/08, BR-VOU-02/04/06/09/11/14/15, free-shipping threshold after discount."""
import datetime as dt
import time

import httpx

from tests.p604.conftest import _db, add, available, body_from, cfg, parallel, place, post_order, preview, wait_until


def _now():
    return dt.datetime.now(dt.timezone.utc)


def test_vnpay_expiry_releases_voucher_and_late_querydr_creates_one_refund(
        gw, admin, shopper, make_book, make_voucher, order_db, vnpay_callback_builder):
    first, second = shopper(), shopper()
    book = make_book(stock=6)
    voucher = make_voucher(usage_limit_total=1)["code"]
    add(gw, first, book["id"], 1)
    created, _ = place(gw, first, method="VNPAY", voucher=voucher)
    assert created.status_code == 201
    order = created.json()
    oid = order["order_id"]
    proof = vnpay_callback_builder(order["payment_url"], "00", "00")
    uncertain = vnpay_callback_builder(order["payment_url"], "07", "07")
    assert gw.get("/api/v1/payments/vnpay/ipn", params=uncertain).json()["RspCode"] == "00"
    pay_db = _db("PAYMENT_DB_NAME", "payment_db")
    aid = pay_db.one("SELECT id FROM payment_attempts WHERE order_id=%(o)s", {"o": oid})[0]
    order_db.all("UPDATE orders SET payment_deadline_at=now()-interval '6 minutes' WHERE id=%(o)s RETURNING id", {"o": oid})
    assert wait_until(lambda: order_db.one("SELECT status,cancel_reason_code FROM orders WHERE id=%(o)s", {"o": oid})
                      == ("CANCELLED", "PAYMENT_UNCONFIRMED"))
    assert order_db.one("SELECT status FROM voucher_redemptions WHERE order_id=%(o)s", {"o": oid}) == ("RELEASED",)
    assert wait_until(lambda: available(gw, book["id"]) == 6)

    add(gw, second, book["id"], 1)
    after, _ = place(gw, second, voucher=voucher)
    assert after.status_code == 201 and after.json()["discount_amount"] == order["discount_amount"] > 0
    assert available(gw, book["id"]) == 5

    fields = {key: proof[key] for key in ("vnp_TransactionNo", "vnp_PayDate", "vnp_Amount",
                                           "vnp_ResponseCode", "vnp_TransactionStatus")}
    fields["vnp_TransactionType"] = "01"
    with httpx.Client(base_url=cfg("QUERY_MOCK_URL"), timeout=5) as mock:
        assert mock.put(f"/cases/{proof['vnp_TxnRef']}", json={"fields": fields}).status_code == 200
    pay_db.all("""UPDATE payment_attempts SET last_query_at=now()-interval '1 minute',next_query_at=NULL
                   WHERE id=%(a)s RETURNING id""", {"a": aid})
    assert gw.post(f"/api/v1/admin/payments/attempts/{aid}/reconcile", headers=admin).status_code == 200
    assert wait_until(lambda: pay_db.all("SELECT reason,amount FROM refunds WHERE attempt_id=%(a)s", {"a": aid})
                      == [("LATE_PAYMENT", order["total"])])
    assert gw.get("/api/v1/payments/vnpay/ipn", params=proof).json()["RspCode"] == "02"
    assert order_db.one("SELECT status,payment_status FROM orders WHERE id=%(o)s", {"o": oid}) == ("CANCELLED", "REFUND_PENDING")
    assert order_db.one("""SELECT count(*) FROM outbox_events WHERE aggregate_id=%(o)s AND event_type='RELEASE_RESERVATION'""",
                        {"o": oid}) == (1,)
    assert available(gw, book["id"]) == 5


def test_ac_vou_06_admin_validation_and_locking(gw, admin, make_voucher, shopper, make_book):
    base = {"name": "Kiểm tra", "starts_at": _now().isoformat(), "ends_at": (_now() + dt.timedelta(days=1)).isoformat()}
    r = gw.post("/api/v1/admin/vouchers", headers=admin, json={**base, "code": "FIX50K", "discount_type": "FIXED",
                                                               "discount_value": 50000, "min_order_amount": 50000})
    assert r.status_code == 422                                                       # AC-VOU-06
    for bad in ({"discount_type": "PERCENT", "discount_value": 95}, {"discount_type": "PERCENT", "discount_value": 0},
                {"discount_type": "FIXED", "discount_value": 10000, "min_order_amount": 50000, "max_discount": 5000},
                {"discount_type": "PERCENT", "discount_value": 10, "ends_at": (_now() - dt.timedelta(days=1)).isoformat()}):
        assert gw.post("/api/v1/admin/vouchers", headers=admin, json={**base, "code": "BADVOUCHER", **bad}).status_code == 422
    v = make_voucher(discount_value=10, usage_limit_total=5)
    dup = gw.post("/api/v1/admin/vouchers", headers=admin, json={**base, "code": v["code"], "discount_type": "PERCENT", "discount_value": 5})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "CODE_EXISTS"
    customer = gw.get("/api/v1/admin/vouchers", headers={"Authorization": "Bearer x"})
    assert customer.status_code == 401

    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    assert place(gw, s, voucher=v["code"])[0].status_code == 201
    upd = {k: v[k] for k in ("code", "name", "description", "discount_type", "discount_value", "max_discount", "min_order_amount",
                             "starts_at", "ends_at", "usage_limit_total", "usage_limit_per_user", "is_active")}
    r = gw.put(f"/api/v1/admin/vouchers/{v['id']}", headers=admin, json={**upd, "discount_value": 20})
    assert r.status_code == 409 and r.json()["error"]["code"] == "VOUCHER_IN_USE"     # BR-VOU-15
    r = gw.put(f"/api/v1/admin/vouchers/{v['id']}", headers=admin, json={**upd, "usage_limit_total": 1, "name": "Đổi tên"})
    assert r.status_code == 200 and r.json()["name"] == "Đổi tên"                      # limit = used is allowed
    r = gw.put(f"/api/v1/admin/vouchers/{v['id']}", headers=admin, json={**upd, "is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False


def test_ac_vou_04_percent_with_cap_and_never_on_shipping(gw, shopper, make_book, make_voucher):
    s = shopper()
    add(gw, s, make_book(stock=5, price=250000)["id"], 2)                               # 500.000
    v = make_voucher(discount_value=10, max_discount=30000)
    p = preview(gw, s, v["code"]).json()
    assert (p["subtotal"], p["discount"], p["shipping_fee"], p["total"]) == (500000, 30000, 0, 470000)
    r, _ = place(gw, s, voucher=v["code"])
    assert r.status_code == 201 and r.json()["total"] == 470000 and r.json()["discount_amount"] == 30000

    s2 = shopper()
    add(gw, s2, make_book(stock=5, price=100000)["id"], 1)
    half = make_voucher(discount_value=50)
    p = preview(gw, s2, half["code"]).json()
    # 50% of goods only; the 18.000 fee is computed on the discounted goods and never discounted
    assert (p["subtotal"], p["discount"], p["shipping_fee"], p["total"]) == (100000, 50000, 18000, 68000)


def test_free_shipping_threshold_uses_amount_after_discount(gw, shopper, make_book, make_voucher):
    s = shopper()
    add(gw, s, make_book(stock=5, price=320000)["id"], 1)
    assert preview(gw, s).json()["shipping_fee"] == 0                                    # 320.000 >= 300.000
    v = make_voucher(discount_type="FIXED", discount_value=30000, min_order_amount=100000)
    p = preview(gw, s, v["code"]).json()
    assert (p["discount"], p["shipping_fee"], p["total"]) == (30000, 18000, 308000)      # 290.000 < 300.000


def test_invalid_vouchers_in_preview(gw, admin, shopper, make_book, make_voucher):
    s = shopper()
    add(gw, s, make_book(stock=5, price=100000)["id"], 1)
    cases = {
        "NOT_FOUND": {"code": "KHONGCOMA"},
        "INACTIVE": {"code": make_voucher(is_active=False)["code"]},
        "NOT_STARTED": {"code": make_voucher(starts_at=(_now() + dt.timedelta(days=1)).isoformat(),
                                             ends_at=(_now() + dt.timedelta(days=2)).isoformat())["code"]},
        "MIN_ORDER_NOT_MET": {"code": make_voucher(min_order_amount=200000)["code"]},
    }
    expired = make_voucher(ends_at=(_now() + dt.timedelta(seconds=2)).isoformat())
    time.sleep(2.5)
    cases["EXPIRED"] = {"code": expired["code"]}
    for reason, c in cases.items():
        r = preview(gw, s, c["code"])
        assert r.status_code == 422 and r.json()["error"]["code"] == "VOUCHER_INVALID" and r.json()["error"]["details"]["reason"] == reason, (reason, r.text)


def test_voucher_expires_between_preview_and_order(gw, shopper, make_book, make_voucher, order_db):
    """BR-VOU-14: 409 VOUCHER_INVALID, no order, stock given back, cart kept."""
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    v = make_voucher(ends_at=(_now() + dt.timedelta(seconds=3)).isoformat())
    p = preview(gw, s, v["code"]).json()
    assert p["discount"] == 20000
    time.sleep(3.5)
    r = post_order(gw, s, body_from(s, p, voucher=v["code"]))
    assert r.status_code == 409 and r.json()["error"]["code"] == "VOUCHER_INVALID" and r.json()["error"]["details"]["reason"] == "EXPIRED"
    assert wait_until(lambda: available(gw, book["id"]) == 5)
    assert gw.get("/api/v1/cart", headers=s.headers).json()["total_items"] == 2
    assert order_db.one("SELECT redeemed_count FROM vouchers WHERE id = %(v)s", {"v": v["id"]}) == (0,)


def test_ac_vou_01_last_slot_race(gw, shopper, make_book, make_voucher, order_db):
    """5 customers race for the last slot: exactly one order uses it; the others get 409 and their stock back."""
    book = make_book(stock=20)
    v = make_voucher(usage_limit_total=1)
    buyers = []
    for _ in range(5):
        s = shopper()
        add(gw, s, book["id"], 2)
        buyers.append((s, preview(gw, s, v["code"]).json()))
    res = parallel(5, lambda i: post_order(gw, buyers[i][0], body_from(buyers[i][0], buyers[i][1], voucher=v["code"])))
    codes = sorted(r.status_code for r in res)
    assert codes == [201, 409, 409, 409, 409], [r.text for r in res]
    assert {r.json()["error"]["details"]["reason"] for r in res if r.status_code == 409} == {"USAGE_LIMIT_REACHED"}
    assert wait_until(lambda: available(gw, book["id"]) == 18)
    assert order_db.one("SELECT redeemed_count FROM vouchers WHERE id = %(v)s", {"v": v["id"]}) == (1,)
    assert order_db.one("SELECT count(*) FROM voucher_redemptions WHERE voucher_id = %(v)s", {"v": v["id"]}) == (1,)


def test_per_user_limit_race_and_reuse(gw, shopper, make_book, make_voucher, order_db):
    """Same customer, same voucher, two concurrent checkouts: the cart lock lets one run (BR-CHK-03); the limit
    is re-checked under the voucher row lock in TX2 (BR-VOU-09); a later order is refused USER_LIMIT_REACHED."""
    s = shopper()
    book = make_book(stock=10)
    v = make_voucher(usage_limit_per_user=1)
    add(gw, s, book["id"], 1)
    p = preview(gw, s, v["code"]).json()
    res = parallel(2, lambda i: post_order(gw, s, body_from(s, p, voucher=v["code"]), fault="delay_before_tx2:1"))
    assert sorted(r.status_code for r in res) == [201, 409]
    assert [r.json()["error"]["code"] for r in res if r.status_code == 409] == ["CHECKOUT_IN_PROGRESS"]
    add(gw, s, book["id"], 1)
    r = preview(gw, s, v["code"])
    assert r.status_code == 422 and r.json()["error"]["details"]["reason"] == "USER_LIMIT_REACHED"
    assert order_db.one("SELECT redeemed_count FROM vouchers WHERE id = %(v)s", {"v": v["id"]}) == (1,)


def test_ac_vou_08_zero_discount_places_order_without_redemption(gw, shopper, make_book, make_voucher, order_db):
    s = shopper()
    add(gw, s, make_book(stock=5, price=90)["id"], 1)                                   # test data: 90 VND
    v = make_voucher(discount_value=1)
    p = preview(gw, s, v["code"])
    assert p.status_code == 200
    assert p.json()["voucher_status"]["applied"] is False and p.json()["voucher_status"]["reason"] == "ZERO_DISCOUNT"
    r, _ = place(gw, s, voucher=v["code"])
    assert r.status_code == 201 and r.json()["discount_amount"] == 0 and r.json()["total"] == 90 + 18000
    assert order_db.one("SELECT count(*) FROM voucher_redemptions WHERE order_id = %(o)s", {"o": r.json()["order_id"]}) == (0,)
    assert order_db.one("SELECT redeemed_count FROM vouchers WHERE id = %(v)s", {"v": v["id"]}) == (0,)


def test_ac_vou_07_cancel_releases_slot_exactly_once(gw, admin, shopper, make_book, make_voucher, order_db):
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    v = make_voucher(usage_limit_total=3)
    r, _ = place(gw, s, voucher=v["code"])
    oid = r.json()["order_id"]
    assert order_db.one("SELECT status FROM voucher_redemptions WHERE order_id = %(o)s", {"o": oid}) == ("USED",)   # COD
    assert gw.post(f"/api/v1/orders/{oid}/cancel", headers=s.headers, json={"reason_code": "CHANGED_MIND"}).status_code == 200
    again = parallel(3, lambda i: gw.post(f"/api/v1/admin/orders/{oid}/cancel", headers=admin, json={"reason": "Hủy lặp kiểm thử"}))
    assert {x.status_code for x in again} == {409}
    assert order_db.one("SELECT status FROM voucher_redemptions WHERE order_id = %(o)s", {"o": oid}) == ("RELEASED",)
    assert order_db.one("SELECT redeemed_count FROM vouchers WHERE id = %(v)s", {"v": v["id"]}) == (0,)


def test_vnpay_order_reserves_voucher_and_cancel_releases(gw, shopper, make_book, make_voucher, order_db):
    """BR-VOU-10/11: VNPay holds the slot as RESERVED; cancelling the unpaid order releases it (deadline expiry: P6-05)."""
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    v = make_voucher(usage_limit_total=1)
    r, _ = place(gw, s, method="VNPAY", voucher=v["code"])
    assert r.status_code == 201 and r.json()["status"] == "PENDING_PAYMENT" and r.json()["payment_deadline_at"]
    oid = r.json()["order_id"]
    assert order_db.one("SELECT status FROM voucher_redemptions WHERE order_id = %(o)s", {"o": oid}) == ("RESERVED",)
    c = gw.post(f"/api/v1/orders/{oid}/cancel", headers=s.headers, json={"reason_code": "ORDERED_BY_MISTAKE"})
    assert c.status_code == 200 and c.json()["payment_status"] == "VOID"
    assert order_db.one("SELECT status FROM voucher_redemptions WHERE order_id = %(o)s", {"o": oid}) == ("RELEASED",)
    other = shopper()
    add(gw, other, make_book(stock=5)["id"], 1)
    assert preview(gw, other, v["code"]).json()["voucher_status"]["applied"] is True        # slot usable again
