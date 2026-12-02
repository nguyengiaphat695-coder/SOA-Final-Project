"""UC18/UC19 + internal S1/S2/A2 (BR-INV-01…16). Internal calls go to the catalog port published by the TEST override."""
import datetime as dt
import uuid

import pytest

from .conftest import available, parallel


def reserve(internal, order_id, lines):
    return internal.post("/internal/reservations", json={"order_id": str(order_id), "items": [{"book_id": b, "quantity": q} for b, q in lines]})


def release(internal, order_id, reason="TEST"):
    return internal.post(f"/internal/reservations/{order_id}/release", json={"reason": reason})


# ------------------------------------------------------------------ UC18 / UC19
def test_receipt_requires_document_and_is_logged(gw, admin, make_book, cat_db):
    """AC-INV-10."""
    book = make_book()
    r = gw.post("/api/v1/admin/inventory/receipts", headers=admin, json={"book_id": book["id"], "quantity": 20})
    assert r.status_code == 422
    r = gw.post("/api/v1/admin/inventory/receipts", headers=admin, json={"book_id": book["id"], "quantity": 20, "document_no": "  "})
    assert r.status_code == 422
    r = gw.post("/api/v1/admin/inventory/receipts", headers=admin, json={"book_id": book["id"], "quantity": 20, "document_no": "PN-2026-001"})
    assert r.status_code == 201 and r.json()["available_after"] == 20 and available(gw, book["id"]) == 20
    row = cat_db.one("SELECT movement_type, quantity, document_no, actor_type, actor_id IS NOT NULL FROM inventory_logs WHERE book_id = %(b)s",
                     {"b": book["id"]})
    assert row == ("RECEIPT", 20, "PN-2026-001", "ADMIN", True)


def test_adjustment_rules(gw, admin, make_book):
    book = make_book(stock=3)
    base = {"book_id": book["id"], "reason_code": "DAMAGED", "note": "Rách bìa"}
    r = gw.post("/api/v1/admin/inventory/adjustments", headers=admin, json={**base, "change": -4})
    assert r.status_code == 422 and r.json()["error"]["code"] == "NEGATIVE_STOCK" and available(gw, book["id"]) == 3
    assert gw.post("/api/v1/admin/inventory/adjustments", headers=admin, json={**base, "change": -1, "note": " "}).status_code == 422
    assert gw.post("/api/v1/admin/inventory/adjustments", headers=admin, json={**base, "change": -1, "reason_code": "KIEM_KE"}).status_code == 422
    assert gw.post("/api/v1/admin/inventory/adjustments", headers=admin, json={**base, "change": -1, "reason_code": "STOCKTAKE"}).status_code == 422
    assert gw.post("/api/v1/admin/inventory/adjustments", headers=admin, json={**base, "change": 0}).status_code == 422
    r = gw.post("/api/v1/admin/inventory/adjustments", headers=admin, json={**base, "change": -3})
    assert r.status_code == 201 and r.json()["available_after"] == 0


def test_stocktake_counts_held_stock(gw, admin, internal, make_book, cat_db):
    """BR-INV-05 / AC-INV-05: difference = counted - (available + held); counted < held refused."""
    book = make_book(stock=10)
    assert reserve(internal, uuid.uuid4(), [(book["id"], 4)]).status_code == 201          # available 6, held 4
    st = lambda n: gw.post("/api/v1/admin/inventory/stocktakes", headers=admin, json={"book_id": book["id"], "counted_on_hand": n, "note": "Kiểm kê"})
    r = st(3)
    assert r.status_code == 422 and r.json()["error"]["code"] == "BELOW_HELD"
    r = st(10)
    assert r.status_code == 201 and r.json()["difference"] == 0 and r.json()["movement"] is None
    r = st(8)
    assert r.status_code == 201 and r.json()["difference"] == -2 and r.json()["available_after"] == 4
    assert cat_db.one("SELECT reason_code FROM inventory_logs WHERE book_id = %(b)s AND movement_type = 'ADJUSTMENT'", {"b": book["id"]}) == ("STOCKTAKE",)


def test_low_stock_list(gw, admin, make_book):
    """AC-INV-11."""
    low, out = make_book(stock=3), make_book(stock=0)
    items = {b["id"]: b for b in gw.get("/api/v1/admin/inventory/low-stock", headers=admin).json()["items"]}
    assert low["id"] in items and not items[low["id"]]["out_of_stock"]
    assert items[out["id"]]["out_of_stock"] is True


def test_ledger_is_append_only(make_book, cat_db):
    book = make_book(stock=1)
    with pytest.raises(Exception, match="append-only"):
        cat_db.all("UPDATE inventory_logs SET quantity = 99 WHERE book_id = %(b)s", {"b": book["id"]})
    with pytest.raises(Exception, match="append-only"):
        cat_db.all("DELETE FROM inventory_logs WHERE book_id = %(b)s", {"b": book["id"]})


# ------------------------------------------------------------------ S1 lookup + callers
def test_lookup_and_internal_callers(gw, internal, make_book):
    book = make_book(stock=2)
    r = internal.post("/internal/books/lookup", json={"book_ids": [book["id"]]})
    assert r.status_code == 200
    got = r.json()["books"][0]
    assert {k: got[k] for k in ("id", "isbn13", "available", "is_active")} == {"id": book["id"], "isbn13": book["isbn13"], "available": 2, "is_active": True}
    assert got["authors"] and got["sale_price"] == book["sale_price"]
    bad = internal.post("/internal/books/lookup", json={"book_ids": [book["id"]]}, headers={"X-Service-Name": "catalog-service"})
    assert bad.status_code == 403
    assert gw.post("/internal/books/lookup", json={"book_ids": [book["id"]]}).status_code == 403          # Gateway


# ------------------------------------------------------------------ S2 / A2
def test_repro_09(gw, internal, make_book):
    """REPRO-09: stock sequence [10, 8, 8, 8, 10] (baseline gave [10, 8, 6, 11, 61])."""
    book = make_book(stock=10)
    seq = [available(gw, book["id"])]
    order = uuid.uuid4()
    assert reserve(internal, order, [(book["id"], 2)]).status_code == 201
    seq.append(available(gw, book["id"]))
    assert reserve(internal, order, [(book["id"], 2)]).status_code == 200                    # same order, same content
    seq.append(available(gw, book["id"]))
    for _ in range(5):
        assert release(internal, uuid.uuid4()).status_code == 200                           # never reserved -> tombstones
    seq.append(available(gw, book["id"]))
    for _ in range(50):
        assert release(internal, order).status_code == 200
    seq.append(available(gw, book["id"]))
    assert seq == [10, 8, 8, 8, 10]


def test_reserve_same_order_different_content_and_all_or_nothing(gw, internal, make_book, cat_db):
    a, b = make_book(stock=5), make_book(stock=1)
    order = uuid.uuid4()
    assert reserve(internal, order, [(a["id"], 1)]).status_code == 201
    r = reserve(internal, order, [(a["id"], 2)])
    assert r.status_code == 409 and r.json()["error"]["code"] == "RESERVATION_MISMATCH"
    other = uuid.uuid4()
    r = reserve(internal, other, [(a["id"], 2), (b["id"], 2)])                               # b short -> nothing held
    assert r.status_code == 409 and r.json()["error"]["code"] == "INSUFFICIENT_STOCK"
    assert available(gw, a["id"]) == 4 and available(gw, b["id"]) == 1
    assert cat_db.one("SELECT count(*) FROM stock_reservations WHERE order_id = %(o)s", {"o": str(other)})[0] == 0


def test_release_before_reserve_leaves_tombstone(gw, internal, make_book):
    """AC-INV-02 + AC-INV-07 (Catalog side): late reserve after release refused, stock unchanged."""
    book = make_book(stock=4)
    order = uuid.uuid4()
    r = release(internal, order)
    assert r.status_code == 200 and r.json()["tombstone"] is True
    r = reserve(internal, order, [(book["id"], 1)])
    assert r.status_code == 409 and r.json()["error"]["code"] == "RESERVATION_CLOSED" and available(gw, book["id"]) == 4


def test_consume_delivered_and_no_release_after_consume(gw, internal, make_book, cat_db):
    """AC-INV-06 / AC-INV-03 (Catalog side): hand-over does not change available; release after consume refused."""
    book = make_book(stock=5)
    order = uuid.uuid4()
    assert internal.post(f"/internal/reservations/{order}/consume").json()["error"]["code"] == "NOT_READY"
    reserve(internal, order, [(book["id"], 2)])
    assert internal.post(f"/internal/reservations/{order}/delivered", json={"delivered_at": dt.datetime.now(dt.timezone.utc).isoformat()}).status_code == 409
    assert internal.post(f"/internal/reservations/{order}/consume").status_code == 200
    assert internal.post(f"/internal/reservations/{order}/consume").json()["already_consumed"] is True
    assert available(gw, book["id"]) == 3
    r = release(internal, order)
    assert r.status_code == 409 and r.json()["error"]["code"] == "RESERVATION_CONSUMED" and available(gw, book["id"]) == 3
    assert reserve(internal, order, [(book["id"], 2)]).json()["error"]["code"] == "RESERVATION_CLOSED"
    rows = cat_db.all("SELECT movement_type, quantity, available_change FROM inventory_logs WHERE order_id = %(o)s ORDER BY created_at", {"o": str(order)})
    assert rows == [("RESERVE", 2, -2), ("CONSUME", 2, 0)]                                  # deducted once
    first = dt.datetime(2026, 11, 30, 10, 0, tzinfo=dt.timezone.utc)
    assert internal.post(f"/internal/reservations/{order}/delivered", json={"delivered_at": first.isoformat()}).status_code == 200
    late = internal.post(f"/internal/reservations/{order}/delivered", json={"delivered_at": (first + dt.timedelta(days=1)).isoformat()})
    assert late.status_code == 200 and late.json()["already_recorded"] is True
    assert cat_db.one("SELECT delivered_at FROM stock_reservations WHERE order_id = %(o)s", {"o": str(order)})[0] == first


def test_return_inspection(gw, internal, make_book, cat_db):
    """AC-INV-04 (Catalog side): 2 sellable + 1 damaged -> +2; once per line; never more than consumed."""
    book = make_book(stock=5)
    order = uuid.uuid4()
    reserve(internal, order, [(book["id"], 3)])
    early = internal.post(f"/internal/reservations/{order}/return-inspection", json={"lines": [{"book_id": book["id"], "restock_qty": 3, "write_off_qty": 0}]})
    assert early.status_code == 409                                                           # not handed over yet
    internal.post(f"/internal/reservations/{order}/consume")
    url = f"/internal/reservations/{order}/return-inspection"
    assert internal.post(url, json={"lines": [{"book_id": book["id"], "restock_qty": 3, "write_off_qty": 1}]}).status_code == 422
    assert internal.post(url, json={"lines": [{"book_id": book["id"], "restock_qty": 2, "write_off_qty": 1}]}).status_code == 200
    assert available(gw, book["id"]) == 4
    again = internal.post(url, json={"lines": [{"book_id": book["id"], "restock_qty": 2, "write_off_qty": 1}]})
    assert again.status_code == 200 and again.json()["already_inspected"] == [book["id"]] and available(gw, book["id"]) == 4
    assert internal.post(url, json={"lines": [{"book_id": book["id"], "restock_qty": 3, "write_off_qty": 0}]}).status_code == 409
    rows = cat_db.all("SELECT movement_type, quantity, available_change FROM inventory_logs WHERE order_id = %(o)s AND movement_type LIKE 'RETURN%%' ORDER BY movement_type",
                      {"o": str(order)})
    assert rows == [("RETURN_RESTOCK", 2, 2), ("RETURN_WRITE_OFF", 1, 0)]
    when = dt.datetime.now(dt.timezone.utc).isoformat()
    assert internal.post(f"/internal/reservations/{order}/delivered", json={"delivered_at": when}).status_code == 409   # returned != delivered


def test_bestsellers_count_only_delivery_in_the_last_thirty_days(gw, internal, make_book):
    """BR-SRC-06 / BR-INV-16: rank consumed, delivered quantities in the delivery-time window."""
    first, second, outside, returned, cancelled = [make_book(stock=30) for _ in range(5)]
    now = dt.datetime.now(dt.timezone.utc)
    sample = [
        (first, 8, now - dt.timedelta(days=29, hours=23)),
        (second, 4, now),
        (outside, 16, now - dt.timedelta(days=30, hours=1)),
        (returned, 16, None),
        (cancelled, 16, None),
    ]
    for book, amount, when in sample:
        oid = uuid.uuid4()
        assert reserve(internal, oid, [(book["id"], amount)]).status_code == 201
        if book == cancelled:
            assert release(internal, oid).status_code == 200
            continue
        assert internal.post(f"/internal/reservations/{oid}/consume").status_code == 200
        if book == returned:
            lines = [{"book_id": book["id"], "restock_qty": amount, "write_off_qty": 0}]
            assert internal.post(f"/internal/reservations/{oid}/return-inspection", json={"lines": lines}).status_code == 200
        else:
            assert internal.post(f"/internal/reservations/{oid}/delivered",
                                 json={"delivered_at": when.isoformat()}).status_code == 200
    response = gw.get("/api/v1/books/home")
    assert response.status_code == 200
    cohort = {book["id"] for book, _, _ in sample}
    ranked = [book["id"] for book in response.json()["bestsellers"] if book["id"] in cohort]
    assert ranked == [first["id"], second["id"]]


# ------------------------------------------------------------------ concurrency
def test_20_concurrent_reserves_on_stock_5(gw, internal, make_book, cat_db):
    book = make_book(stock=5)
    codes = parallel(20, lambda i: reserve(internal, uuid.uuid4(), [(book["id"], 1)]).status_code)
    assert sorted(codes) == [201] * 5 + [409] * 15, codes
    assert available(gw, book["id"]) == 0
    assert cat_db.one("SELECT count(*) FROM inventory_logs WHERE book_id = %(b)s AND movement_type = 'RESERVE'", {"b": book["id"]})[0] == 5


def test_same_order_reserved_concurrently_counts_once(gw, internal, make_book):
    book = make_book(stock=10)
    order = uuid.uuid4()
    codes = parallel(8, lambda i: reserve(internal, order, [(book["id"], 3)]).status_code)
    assert sorted(codes) == [200] * 7 + [201] and available(gw, book["id"]) == 7


def test_reserve_release_consume_race_on_one_order(gw, internal, make_book, cat_db):
    """Whatever wins, the reservation ends in a legal state and stock matches it (no double release/consume)."""
    for _ in range(6):
        book = make_book(stock=6)
        order = uuid.uuid4()
        ops = [lambda: reserve(internal, order, [(book["id"], 2)]), lambda: release(internal, order),
               lambda: internal.post(f"/internal/reservations/{order}/consume"), lambda: reserve(internal, order, [(book["id"], 2)]),
               lambda: release(internal, order), lambda: internal.post(f"/internal/reservations/{order}/consume")]
        parallel(len(ops), lambda i: ops[i]().status_code)
        status = cat_db.one("SELECT status FROM stock_reservations WHERE order_id = %(o)s", {"o": str(order)})[0]
        expected = {"HELD": 4, "CONSUMED": 4, "RELEASED": 6}[status]
        assert available(gw, book["id"]) == expected, status
        moves = dict(cat_db.all("SELECT movement_type, count(*) FROM inventory_logs WHERE order_id = %(o)s GROUP BY 1", {"o": str(order)}))
        assert all(n == 1 for n in moves.values()), moves


def test_adjustments_concurrent_with_reservations(gw, admin, internal, make_book):
    book = make_book(stock=10)

    def op(i):
        if i % 3 == 0:
            return ("adj", gw.post("/api/v1/admin/inventory/adjustments", headers=admin,
                                   json={"book_id": book["id"], "change": -1, "reason_code": "LOST", "note": "Thất lạc"}).status_code)
        return ("res", reserve(internal, uuid.uuid4(), [(book["id"], 1)]).status_code)
    results = parallel(15, op)
    ok = sum(1 for kind, code in results if code in (200, 201))
    assert all(code in (201, 409, 422) for _, code in results)
    assert ok == 10 and available(gw, book["id"]) == 0                                      # never negative, nothing lost


def test_ledger_matches_stock_for_every_book(cat_db):
    """Every book: available == sum of available_change in its ledger; every row balances (CHECK)."""
    rows = cat_db.all("""SELECT b.id, b.stock_quantity, COALESCE(sum(l.available_change), 0) FROM books b
                           LEFT JOIN inventory_logs l ON l.book_id = b.id GROUP BY b.id, b.stock_quantity
                          HAVING b.stock_quantity <> COALESCE(sum(l.available_change), 0)""")
    assert rows == []
    held = cat_db.all("""SELECT r.order_id FROM stock_reservations r JOIN stock_reservation_items i ON i.order_id = r.order_id
                          WHERE r.status = 'HELD' AND NOT EXISTS (SELECT 1 FROM inventory_logs l WHERE l.order_id = r.order_id
                                                                    AND l.book_id = i.book_id AND l.movement_type = 'RESERVE')""")
    assert held == []


def test_bestsellers_count_only_delivered_orders(gw, internal, make_book):
    """AC-SRC-02 (Catalog side only; the DELIVERED event from Order is P6-04/P6-06): A sold 2 in a delivered order;
    B sold 1 delivered, but also 5 in a returned order and 7 in a cancelled one -> A ranks above B."""
    tag = uuid.uuid4().hex[:6]
    a, b = make_book(title=f"Ban Chay A {tag}", stock=20), make_book(title=f"Ban Chay B {tag}", stock=20)
    now = dt.datetime.now(dt.timezone.utc).isoformat()

    def flow(book, qty, end):
        order = uuid.uuid4()
        assert reserve(internal, order, [(book["id"], qty)]).status_code == 201
        if end == "cancelled":
            release(internal, order)
            return
        internal.post(f"/internal/reservations/{order}/consume")
        if end == "delivered":
            assert internal.post(f"/internal/reservations/{order}/delivered", json={"delivered_at": now}).status_code == 200
        else:
            internal.post(f"/internal/reservations/{order}/return-inspection",
                          json={"lines": [{"book_id": book["id"], "restock_qty": qty, "write_off_qty": 0}]})
    flow(a, 2, "delivered")
    flow(b, 1, "delivered")
    flow(b, 5, "returned")
    flow(b, 7, "cancelled")
    ranked = [x["id"] for x in gw.get("/api/v1/books", params={"q": f"ban chay {tag}", "sort": "bestseller"}).json()["items"]]
    assert ranked == [a["id"], b["id"]]
    best = {x["id"] for x in gw.get("/api/v1/books/home").json()["bestsellers"]}
    held_only = make_book(stock=5)
    reserve(internal, uuid.uuid4(), [(held_only["id"], 5)])
    assert held_only["id"] not in {x["id"] for x in gw.get("/api/v1/books/home").json()["bestsellers"]}
    assert a["id"] in best or len(best) == 12


def test_isbn_locked_once_book_was_in_any_order(gw, admin, internal, make_book, cat_db):
    """P6-03 closure: the lock does not depend on a CURRENT held reservation — released and consumed orders count too."""
    from .conftest import isbn13

    def put(book, new_isbn):
        d = gw.get(f"/api/v1/books/{book['id']}").json()
        body = {"isbn": new_isbn, "title": book["title"], "author_ids": [a["id"] for a in d["authors"]],
                "category_id": book["category"]["id"], "publisher_id": book["publisher"]["id"], "publish_year": 2024, "pages": 200,
                "weight_grams": 250, "original_price": book["original_price"], "sale_price": book["sale_price"], "cover_url": book["cover_url"]}
        return gw.put(f"/api/v1/admin/books/{book['id']}", headers=admin, json=body)

    free = make_book(stock=3)
    assert put(free, isbn13()).status_code == 200                                              # never ordered -> editable
    released, consumed = make_book(stock=3), make_book(stock=3)
    o1, o2 = uuid.uuid4(), uuid.uuid4()
    reserve(internal, o1, [(released["id"], 1)])
    release(internal, o1)                                                                     # no HELD reservation any more
    reserve(internal, o2, [(consumed["id"], 1)])
    internal.post(f"/internal/reservations/{o2}/consume")
    for book in (released, consumed):
        r = put(book, isbn13())
        assert r.status_code == 409 and r.json()["error"]["code"] == "ISBN_LOCKED"
    assert put(released, released["isbn13"]).status_code == 200                               # other fields still editable
