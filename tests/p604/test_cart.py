"""UC09 cart: AC-CART-01/02, REPRO-01, REPRO-02, BR-CART-04 (cart edited while a checkout is running)."""
from concurrent.futures import ThreadPoolExecutor

import psycopg

from tests.p604.conftest import add, available, body_from, place, post_order, preview, wait_until


def test_ac_cart_02_auth_validation_and_accumulation(gw, shopper, make_book, set_active):
    s = shopper()
    book = make_book(stock=5)
    off = make_book(stock=5)
    set_active(off["id"], False)
    assert gw.get("/api/v1/cart").status_code == 401
    assert gw.post("/api/v1/cart/items", json={"book_id": book["id"], "quantity": 1}).status_code == 401
    r = add(gw, s, off["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "BOOK_INACTIVE"
    for bad in (0, 100):
        assert add(gw, s, book["id"], bad).status_code == 422
    r = add(gw, s, book["id"], 6)
    assert r.status_code == 409 and r.json()["error"]["code"] == "INSUFFICIENT_STOCK" and r.json()["error"]["details"]["max"] == 5
    assert add(gw, s, book["id"], 2).status_code == 200
    r = add(gw, s, book["id"], 2)                                         # accumulates and is re-checked
    assert r.status_code == 200 and r.json()["items"][0]["quantity"] == 4
    r = add(gw, s, book["id"], 2)
    assert r.status_code == 409 and r.json()["error"]["details"]["max"] == 5
    assert gw.put(f"/api/v1/cart/items/{book['id']}", headers=s.headers, json={"quantity": 3}).status_code == 200
    cart = gw.get("/api/v1/cart", headers=s.headers).json()
    assert cart["items"][0]["quantity"] == 3 and cart["subtotal"] == 3 * book["sale_price"]
    assert gw.delete(f"/api/v1/cart/items/{book['id']}", headers=s.headers).status_code == 204
    assert gw.delete(f"/api/v1/cart/items/{book['id']}", headers=s.headers).status_code == 404


def test_cart_is_per_customer(gw, shopper, make_book):
    a, b = shopper(), shopper()
    book = make_book(stock=5)
    add(gw, a, book["id"], 2)
    assert gw.get("/api/v1/cart", headers=b.headers).json()["items"] == []
    assert gw.delete(f"/api/v1/cart/items/{book['id']}", headers=b.headers).status_code == 404
    assert gw.get("/api/v1/cart", headers=a.headers).json()["items"][0]["quantity"] == 2


def test_repro_02_inactive_line_stays_visible_and_blocks_checkout(gw, shopper, make_book, set_active):
    """AC-CART-01: the line stays with INACTIVE, is not counted, and checkout is blocked until the customer removes it."""
    s = shopper()
    keep, stop = make_book(stock=5, price=100000), make_book(stock=5, price=50000)
    add(gw, s, keep["id"], 1)
    add(gw, s, stop["id"], 2)
    set_active(stop["id"], False)
    cart = gw.get("/api/v1/cart", headers=s.headers).json()
    status = {i["book_id"]: i["line_status"] for i in cart["items"]}
    assert status == {keep["id"]: "OK", stop["id"]: "INACTIVE"}
    assert cart["subtotal"] == 100000 and cart["checkout_ready"] is False
    pv = preview(gw, s)
    assert pv.status_code == 409 and pv.json()["error"]["code"] == "CART_NOT_READY"
    assert [x["book_id"] for x in pv.json()["error"]["details"]["lines"]] == [stop["id"]]
    assert gw.delete(f"/api/v1/cart/items/{stop['id']}", headers=s.headers).status_code == 204
    r, _ = place(gw, s)
    assert r.status_code == 201 and r.json()["subtotal"] == 100000


def test_out_of_stock_and_insufficient_line_status(gw, shopper, make_book):
    a, b = shopper(), shopper()
    book = make_book(stock=3)
    add(gw, a, book["id"], 2)
    add(gw, b, book["id"], 2)
    assert place(gw, b)[0].status_code == 201                              # 1 left, A wants 2
    line = gw.get("/api/v1/cart", headers=a.headers).json()["items"][0]
    assert line["line_status"] == "INSUFFICIENT" and line["available"] == 1
    c = shopper()
    add(gw, c, book["id"], 1)
    assert place(gw, c)[0].status_code == 201                              # 0 left
    cart = gw.get("/api/v1/cart", headers=a.headers).json()
    assert cart["items"][0]["line_status"] == "OUT_OF_STOCK" and cart["checkout_ready"] is False


def test_repro_01_price_up_and_down_need_reconfirmation(gw, shopper, make_book, set_price, order_db):
    """REPRO-01 / AC-CHK-03: the customer saw 100.000; the order never silently uses another price (up OR down)."""
    s = shopper()
    book = make_book(stock=10, price=100000)
    add(gw, s, book["id"], 1)
    seen = preview(gw, s).json()
    assert seen["subtotal"] == 100000
    set_price(book, 180000)
    r = post_order(gw, s, body_from(s, seen))
    assert r.status_code == 409 and r.json()["error"]["code"] == "CHECKOUT_CHANGED"
    det = r.json()["error"]["details"]
    assert det["changes"] == ["price"] and det["lines"][0]["unit_price"] == 180000 and det["lines"][0]["seen_unit_price"] == 100000
    assert det["subtotal"] == 180000 and det["total"] == 180000 + det["shipping_fee"]
    assert wait_until(lambda: available(gw, book["id"]) == 10)               # TX-F released the hold
    assert gw.get("/api/v1/orders", headers=s.headers).json()["total"] == 0  # FAILED is hidden (BR-CHK-08)
    cart = gw.get("/api/v1/cart", headers=s.headers).json()
    assert cart["items"][0]["quantity"] == 1                                 # cart kept on failure
    assert order_db.one("SELECT checkout_order_id FROM carts WHERE user_id = %(u)s", {"u": s.user_id}) == (None,)

    set_price(book, 90000)                                                   # decrease while the customer re-reads
    stale = preview(gw, s).json()
    set_price(book, 85000)
    r = post_order(gw, s, body_from(s, stale))
    assert r.status_code == 409 and r.json()["error"]["details"]["lines"][0]["unit_price"] == 85000

    r, p = place(gw, s)
    assert r.status_code == 201 and r.json()["subtotal"] == 85000 == p["subtotal"]


def test_cart_edit_during_checkout_keeps_new_lines(gw, shopper, make_book, order_db):
    """BR-CART-04: only what was ordered leaves the cart; lines added or raised during the Saga stay."""
    s = shopper()
    b1, b2 = make_book(stock=10), make_book(stock=10)
    add(gw, s, b1["id"], 1)
    pv = preview(gw, s).json()
    with ThreadPoolExecutor(max_workers=1) as tasks, psycopg.connect(order_db.url) as gate:
        result = tasks.submit(post_order, gw, s, body_from(s, pv), fault="delay_before_tx2:3")
        with gate.transaction():
            # Wait for TX1 to publish its order, then keep TX2 from finishing until both edits return.
            creating = wait_until(lambda: gate.execute("SELECT id FROM orders WHERE user_id = %s AND status = 'CREATING' FOR UPDATE",
                                                       (s.user_id,)).fetchone(), 12, 0.1)
            assert creating, "TX1 must finish before the cart edits"
            added = add(gw, s, b2["id"], 1)
            assert added.status_code == 200, added.text
            edited = gw.put(f"/api/v1/cart/items/{b1['id']}", headers=s.headers, json={"quantity": 2})
            assert edited.status_code == 200, edited.text
        placed = result.result()
    assert placed.status_code == 201, placed.text
    cart = {i["book_id"]: i["quantity"] for i in gw.get("/api/v1/cart", headers=s.headers).json()["items"]}
    assert cart == {b1["id"]: 1, b2["id"]: 1}
    assert available(gw, b1["id"]) == 9


def test_preview_holds_nothing(gw, shopper, make_book, make_voucher):
    s = shopper()
    book = make_book(stock=4)
    v = make_voucher(usage_limit_total=1)
    add(gw, s, book["id"], 4)
    for _ in range(3):
        assert preview(gw, s, v["code"]).status_code == 200
    assert available(gw, book["id"]) == 4
    other = shopper()
    add(gw, other, book["id"], 4)
    r = place(gw, other, voucher=v["code"])[0]
    assert r.status_code == 201, r.text
