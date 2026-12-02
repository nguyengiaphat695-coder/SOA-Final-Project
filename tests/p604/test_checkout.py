"""UC10 checkout: S9 profile (AC-CHK-01/05), legacy provinces, re-confirmation of fee/price (AC-CHK-03), client prices
never trusted, BR-CHK-09 payment methods (AC-CHK-04), BIGINT money."""
import json
import os
import pathlib
import subprocess
import sys

from tests.p604.conftest import add, body_from, place, post_order, preview

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_ac_chk_01_unverified_email(gw, shopper, make_book):
    s = shopper(verified=False)
    add(gw, s, make_book(stock=5)["id"], 1)
    r = preview(gw, s)
    assert r.status_code == 403 and r.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"
    body = {"address_id": s.address_id, "address_version": "2026-01-01T00:00:00+00:00", "payment_method": "COD",
            "seen": {"lines": [{"book_id": gw.get("/api/v1/cart", headers=s.headers).json()["items"][0]["book_id"], "quantity": 1,
                                "unit_price": 100000}], "discount": 0, "shipping_fee": 18000}}
    r = post_order(gw, s, body)
    assert r.status_code == 403 and r.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


def test_ac_chk_05_address_and_account_checks(gw, shopper, make_book, auth_db, order_db):
    a, b = shopper(), shopper()
    book = make_book(stock=10)
    add(gw, a, book["id"], 1)
    # (a) another customer's address
    r = preview(gw, a, address_id=b.address_id)
    assert r.status_code == 422 and r.json()["error"]["code"] == "ADDRESS_NOT_FOUND"
    # (b) address edited after the preview
    p = preview(gw, a).json()
    upd = gw.put(f"/api/v1/users/me/addresses/{a.address_id}", headers=a.headers, json={
        "recipient_name": "Khách P6-04", "recipient_phone": "0912345678", "province": "Thành phố Hà Nội",
        "ward": "Phường Hoàn Kiếm", "street_address": "99 Tràng Tiền"})
    assert upd.status_code == 200, upd.text
    r = post_order(gw, a, body_from(a, p))
    assert r.status_code == 409 and r.json()["error"]["code"] == "CHECKOUT_CHANGED"
    assert r.json()["error"]["details"]["changes"] == ["address"] and r.json()["error"]["details"]["address"]["street_address"] == "99 Tràng Tiền"
    # snapshot comes from the address book, never from the browser
    p = preview(gw, a).json()
    forged = {**body_from(a, p), "recipient_name": "Kẻ Gian", "shipping_address": {"province": "Hà Giang", "street_address": "x"}}
    r = post_order(gw, a, forged)
    assert r.status_code == 201, r.text
    snap = order_db.one("SELECT recipient_name, province, street_address FROM orders WHERE id = %(o)s", {"o": r.json()["order_id"]})
    assert snap == ("Khách P6-04", "Thành phố Hà Nội", "99 Tràng Tiền")
    # (c) deleted address
    add(gw, a, book["id"], 1)
    p = preview(gw, a).json()
    assert gw.delete(f"/api/v1/users/me/addresses/{a.address_id}", headers=a.headers).status_code == 204
    r = post_order(gw, a, body_from(a, p))
    assert r.status_code == 422 and r.json()["error"]["code"] == "ADDRESS_NOT_FOUND"
    # (d) account locked after login (no admin user-management API in scope: set by SQL on the TEST stack)
    add(gw, b, book["id"], 1)
    p = preview(gw, b).json()
    auth_db.all("UPDATE users SET is_active = false WHERE id = %(u)s RETURNING id", {"u": b.user_id})
    try:
        r = post_order(gw, b, body_from(b, p))
        assert r.status_code == 403 and r.json()["error"]["code"] == "ACCOUNT_LOCKED"
    finally:
        auth_db.all("UPDATE users SET is_active = true WHERE id = %(u)s RETURNING id", {"u": b.user_id})


def test_legacy_province_is_refused_not_guessed(gw, shopper, make_book, auth_db):
    """A migrated address with a pre-2025 province name (e.g. "Bình Dương") must be updated by the customer."""
    s = shopper(with_address=False)
    add(gw, s, make_book(stock=5)["id"], 1)
    aid = auth_db.one("""INSERT INTO addresses (user_id, recipient_name, recipient_phone, province, ward, street_address, legacy_district, is_default)
                         VALUES (%(u)s, 'Khách Cũ', '0912345678', 'Bình Dương', 'Phường Phú Cường', '5 Yersin', 'TP. Thủ Dầu Một', true)
                         RETURNING id""", {"u": s.user_id})[0]
    r = preview(gw, s, address_id=str(aid))
    assert r.status_code == 422 and r.json()["error"]["code"] == "ADDRESS_NEEDS_UPDATE"
    q = gw.get("/api/v1/shipping/quote", params={"province": "Bình Dương", "item_count": 1, "subtotal_after_discount": 100000})
    assert q.status_code == 422 and q.json()["error"]["code"] == "PROVINCE_UNKNOWN"


def test_legacy_ward_checkout_snapshot_survives_address_update(gw, shopper, make_book, auth_db, order_db):
    customer = shopper()
    add(gw, customer, make_book(stock=5, price=100000)["id"], 1)
    auth_db.all("UPDATE addresses SET ward = 'Phường Tân Phong' WHERE id = %(id)s RETURNING id",
                {"id": customer.address_id})
    ordered, before = place(gw, customer)
    assert ordered.status_code == 201
    assert before["shipping_fee"] == 18000 and before["address"]["ward"] == "Phường Tân Phong"
    saved = gw.put(f"/api/v1/users/me/addresses/{customer.address_id}", headers=customer.headers, json={
        "recipient_name": "Khách P6-04", "recipient_phone": "0912345678", "province": "Thành phố Hồ Chí Minh",
        "ward": "Phường Tân Mỹ", "street_address": "19 Nguyễn Hữu Thọ"})
    assert saved.status_code == 200 and saved.json()["ward"] == "Phường Tân Mỹ"
    assert order_db.one("SELECT ward, shipping_fee FROM orders WHERE id = %(id)s", {"id": ordered.json()["order_id"]}) == (
        "Phường Tân Phong", 18000)


def test_current_city_names_keep_approved_shipping_zones(gw):
    for old, new, fee in [("Đồng Nai", "Thành phố Đồng Nai", 28000),
                          ("Bắc Ninh", "Thành phố Bắc Ninh", 28000),
                          ("Quảng Ninh", "Thành phố Quảng Ninh", 35000)]:
        params = {"item_count": 1, "subtotal_after_discount": 100000}
        previous = gw.get("/api/v1/shipping/quote", params={**params, "province": old})
        current = gw.get("/api/v1/shipping/quote", params={**params, "province": new})
        assert previous.status_code == current.status_code == 200
        assert previous.json() == current.json() and current.json()["fee"] == fee


def test_fee_change_and_price_change_reported_together(gw, shopper, make_book, set_price):
    s = shopper()
    book = make_book(stock=5, price=310000)
    add(gw, s, book["id"], 1)
    p = preview(gw, s).json()
    assert p["shipping_fee"] == 0
    set_price(book, 290000)
    r = post_order(gw, s, body_from(s, p))
    assert r.status_code == 409
    d = r.json()["error"]["details"]
    assert d["changes"] == ["price", "shipping_fee"] and d["shipping_fee"] == 18000 and d["total"] == 308000


def test_client_prices_are_never_used(gw, shopper, make_book):
    s = shopper()
    book = make_book(stock=5, price=100000)
    add(gw, s, book["id"], 2)
    p = preview(gw, s).json()
    cheat = body_from(s, p)
    cheat["seen"]["lines"][0]["unit_price"] = 1000
    cheat["seen"]["shipping_fee"] = 0
    cheat["total"] = 2000
    r = post_order(gw, s, cheat)
    assert r.status_code == 409 and r.json()["error"]["code"] == "CHECKOUT_CHANGED"
    assert set(r.json()["error"]["details"]["changes"]) == {"price", "shipping_fee"}
    cheat_qty = body_from(s, p)
    cheat_qty["seen"]["lines"][0]["quantity"] = 1                     # differs from the server-side cart
    r = post_order(gw, s, cheat_qty)
    assert r.status_code == 409 and r.json()["error"]["details"]["changes"] == ["cart"]
    r, _ = place(gw, s)
    assert r.status_code == 201 and r.json()["subtotal"] == 200000


def test_money_columns_are_bigint(order_db):
    rows = dict(order_db.all("""SELECT table_name || '.' || column_name, data_type FROM information_schema.columns
                                 WHERE table_schema = 'public' AND column_name IN ('subtotal','discount_amount','shipping_fee','total_amount',
                                       'unit_price','line_total','amount','discount_value','max_discount','min_order_amount')"""))
    assert rows and set(rows.values()) == {"bigint"}, rows


def _rule(env: dict, totals: list[int]) -> list[dict]:
    code = ("import json,sys; from app.saga import allowed_methods; "
            "print(json.dumps([allowed_methods(t)[1] for t in json.loads(sys.argv[1])]))")
    e = {**os.environ, "DATABASE_URL": "postgresql+asyncpg://u:p@127.0.0.1:1/x", "JWT_SECRET_KEY": "x" * 40,
         "INTERNAL_SERVICE_TOKEN": "y" * 40, "PYTHONPATH": str(ROOT / "shared"), **env}
    out = subprocess.run([sys.executable, "-c", code, json.dumps(totals)], cwd=ROOT / "services/order-service", env=e,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_ac_chk_04_vnpay_minimum_and_availability_rule():
    """Unit level: with the approved fee table (min 18.000, free only from 300.000) a real total < 5.000 cannot occur,
    so BR-CHK-09 is checked on the rule the Saga and the preview both call (plus ck_orders_* in the schema)."""
    below, at = _rule({"VNPAY_CHECKOUT_ENABLED": "true"}, [4000, 5000])
    assert below["allowed"] is False and below["reason"] == "BELOW_MINIMUM" and at["allowed"] is True
    off = _rule({"VNPAY_CHECKOUT_ENABLED": "false"}, [500000])[0]
    assert off["allowed"] is False and off["reason"] == "VNPAY_NOT_AVAILABLE"


def test_preview_lists_methods_for_the_current_total(gw, shopper, make_book):
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    methods = {m["method"]: m["allowed"] for m in preview(gw, s).json()["allowed_methods"]}
    assert methods == {"COD": True, "VNPAY": True}                     # test stack: VNPAY_CHECKOUT_ENABLED=true
