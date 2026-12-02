"""Durable Saga (BR-CHK-03…10): TX1 / TX2 / TX-F, REPRO-03, REPRO-04, lost reserve response, Saga losing to recovery,
terminal RESERVATION_CONSUMED. Container-level faults (crash, stop, pause) are in test_zz_faults.py."""
from concurrent.futures import ThreadPoolExecutor
import threading
import time
import uuid

from tests.p604.conftest import (add, available, body_from, order_metric, outbox, parallel, place, post_order, preview,
                                 reservation, wait_until)


def test_tx1_tx2_leave_consistent_state(gw, shopper, make_book, order_db):
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    key = f"k-{uuid.uuid4().hex}"
    r, _ = place(gw, s, key=key)
    oid = r.json()["order_id"]
    idem = order_db.one("SELECT status, order_id::text, response_status FROM idempotency_keys WHERE user_id = %(u)s AND idempotency_key = %(k)s",
                        {"u": s.user_id, "k": key})
    assert idem == ("COMPLETED", oid, 201)
    assert order_db.one("SELECT checkout_order_id FROM carts WHERE user_id = %(u)s", {"u": s.user_id}) == (None,)
    assert order_db.one("SELECT count(*), sum(quantity) FROM order_items WHERE order_id = %(o)s", {"o": oid}) == (1, 2)
    assert [e[1] for e in outbox(order_db, oid)] == ["CREATE_COD", "CREATE_SHIPMENT", "ORDER_PLACED"]


def test_error_after_tx2_preserves_order_and_replays_without_compensation(gw, shopper, make_book, order_db, cat_db):
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    seen = body_from(s, preview(gw, s).json())
    key = f"k-{uuid.uuid4().hex}"
    failed = post_order(gw, s, seen, key, fault="error_after_tx2")
    assert failed.status_code == 500
    oid, stored = order_db.one("SELECT order_id::text, response_body FROM idempotency_keys WHERE user_id = %(u)s AND idempotency_key = %(k)s AND status = 'COMPLETED'",
                               {"u": s.user_id, "k": key})
    assert order_db.one("SELECT status FROM orders WHERE id = %(o)s", {"o": oid}) == ("CONFIRMED",)
    assert reservation(cat_db, oid) == ("HELD", False) and available(gw, book["id"]) == 3
    assert [e[1] for e in outbox(order_db, oid)] == ["CREATE_COD", "CREATE_SHIPMENT", "ORDER_PLACED"]
    replay = post_order(gw, s, seen, key)
    assert replay.status_code == 201 and replay.json() == stored


def test_repro_03_two_checkouts_different_keys(gw, shopper, make_book, order_db):
    """REPRO-03 (baseline: 6/6 rounds created 2 orders): one cart, two concurrent POST /orders with different keys."""
    s = shopper()
    book = make_book(stock=20)
    for rnd in range(6):
        add(gw, s, book["id"], 2)
        p = preview(gw, s).json()
        body = body_from(s, p)
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(post_order, gw, s, body, fault="delay_before_tx2:6")
            assert wait_until(lambda: order_db.one(
                "SELECT checkout_order_id IS NOT NULL FROM carts WHERE user_id=%(u)s",
                {"u": s.user_id}) == (True,), timeout=10, interval=.1)
            second = post_order(gw, s, body)
            res = [first.result(), second]
        codes = sorted((r.status_code, r.json().get("error", {}).get("code")) for r in res)
        assert codes == [(201, None), (409, "CHECKOUT_IN_PROGRESS")], (rnd, [r.text for r in res])
        assert available(gw, book["id"]) == 20 - 2 * (rnd + 1)
    assert gw.get("/api/v1/orders", headers=s.headers).json()["total"] == 6


def test_repro_03_simultaneous_tx1_on_same_cart(gw, shopper, make_book, order_db, cat_db):
    """REPRO-03, true contention: the test holds the cart row lock, waits until BOTH checkouts (different keys) are blocked
    on TX1's `SELECT … FROM carts … FOR UPDATE` (pg_blocking_pids), then releases it so they race for the same row.
    The synchronisation is the database lock, not a sleep. `delay_before_tx2` only keeps the winner's checkout lock
    visible after TX1 so the loser's answer is determined by the committed state it reads."""
    import psycopg
    s = shopper()
    stock, qty, rounds = 12, 2, 3
    book = make_book(stock=stock)
    for rnd in range(rounds):
        add(gw, s, book["id"], qty)
        body = body_from(s, preview(gw, s).json())
        keys = [f"k-{uuid.uuid4().hex}" for _ in range(2)]
        with psycopg.connect(order_db.url) as holder:
            holder.execute("SELECT id FROM carts WHERE user_id = %(u)s FOR UPDATE", {"u": s.user_id})
            holder_pid = holder.info.backend_pid
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(post_order, gw, s, body, k, "delay_before_tx2:3") for k in keys]
                # the first waiter is blocked by the holder, the second queues behind it on the same tuple lock
                blocked = wait_until(lambda: order_db.one(
                    """SELECT count(*), coalesce(bool_or(%(h)s = ANY(pg_blocking_pids(pid))), false)
                         FROM pg_stat_activity
                        WHERE datname = current_database() AND wait_event_type = 'Lock'
                          AND cardinality(pg_blocking_pids(pid)) > 0
                          AND query ILIKE '%%FROM carts WHERE user_id%%FOR UPDATE%%'""", {"h": holder_pid}) == (2, True),
                    timeout=20, interval=.05)
                holder.commit()                       # release before asserting so a failure never strands the requests
                results = [f.result() for f in futures]
        assert blocked, f"round {rnd}: both TX1 were not waiting on the cart row together"
        codes = sorted((r.status_code, r.json().get("error", {}).get("code")) for r in results)
        assert codes == [(201, None), (409, "CHECKOUT_IN_PROGRESS")], (rnd, [r.text for r in results])
        win = next(i for i, r in enumerate(results) if r.status_code == 201)
        oid = results[win].json()["order_id"]
        # winner: one completed idempotency record bound to the order; loser: its TX1 rolled back, so no record at all
        assert order_db.one("SELECT status, order_id::text, response_status FROM idempotency_keys "
                            "WHERE user_id = %(u)s AND idempotency_key = %(k)s", {"u": s.user_id, "k": keys[win]}) == ("COMPLETED", oid, 201)
        assert order_db.one("SELECT count(*) FROM idempotency_keys WHERE user_id = %(u)s AND idempotency_key = %(k)s",
                            {"u": s.user_id, "k": keys[1 - win]}) == (0,)
        # cart released and emptied once, no order left in CREATING, exactly one order per round
        assert order_db.one("SELECT checkout_order_id FROM carts WHERE user_id = %(u)s", {"u": s.user_id}) == (None,)
        assert order_db.one("SELECT count(*) FROM cart_items ci JOIN carts c ON c.id = ci.cart_id WHERE c.user_id = %(u)s",
                            {"u": s.user_id}) == (0,)
        assert order_db.all("SELECT status, count(*) FROM orders WHERE user_id = %(u)s GROUP BY status",
                            {"u": s.user_id}) == [("CONFIRMED", rnd + 1)]
        # stock held once per round, by the winner only
        assert reservation(cat_db, oid) == ("HELD", False)
        assert available(gw, book["id"]) == stock - qty * (rnd + 1)
    assert gw.get("/api/v1/orders", headers=s.headers).json()["total"] == rounds


def test_same_key_while_in_progress_then_replay(gw, shopper, make_book):
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    p = preview(gw, s).json()
    key = f"k-{uuid.uuid4().hex}"
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", post_order(gw, s, body_from(s, p), key=key, fault="delay_before_tx2:3")))
    t.start()
    time.sleep(1.0)
    busy = post_order(gw, s, body_from(s, p), key=key)
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "CHECKOUT_IN_PROGRESS"
    t.join()
    assert out["r"].status_code == 201
    replay = post_order(gw, s, body_from(s, p), key=key)
    assert replay.status_code == 201 and replay.json() == out["r"].json()


def test_catalog_committed_but_response_lost_then_same_key(gw, admin, shopper, make_book, cat_db, order_db):
    """Timeout != "Catalog did not commit": TX-F always emits the release; the key is FAILED and may run again
    (AC-INV-08: new order, new code; the first reservation stays RELEASED)."""
    s = shopper()
    book = make_book(stock=6)
    add(gw, s, book["id"], 2)
    p = preview(gw, s).json()
    key = f"k-{uuid.uuid4().hex}"
    r = post_order(gw, s, body_from(s, p), key=key, fault="lose_reserve_response")
    assert r.status_code == 503 and r.json()["error"]["code"] == "CATALOG_UNAVAILABLE"
    first = order_db.one("SELECT id::text, order_code, status FROM orders WHERE user_id = %(u)s", {"u": s.user_id})
    assert first[2] == "FAILED"
    assert wait_until(lambda: reservation(cat_db, first[0]) == ("RELEASED", False))   # reserve had committed; release came via outbox
    assert available(gw, book["id"]) == 6
    assert gw.get("/api/v1/cart", headers=s.headers).json()["total_items"] == 2
    assert order_db.one("SELECT status FROM idempotency_keys WHERE user_id = %(u)s AND idempotency_key = %(k)s", {"u": s.user_id, "k": key}) == ("FAILED",)
    again = post_order(gw, s, body_from(s, p), key=key)
    assert again.status_code == 201 and again.json()["order_id"] != first[0] and again.json()["order_code"] != first[1]
    assert reservation(cat_db, first[0]) == ("RELEASED", False) and reservation(cat_db, again.json()["order_id"])[0] == "HELD"
    assert available(gw, book["id"]) == 4


def test_repro_04_same_failed_key_twice_concurrently(gw, shopper, make_book):
    """REPRO-04 (baseline: 4/6 rounds created 2 orders): only ONE request may take over a FAILED key."""
    s = shopper()
    book = make_book(stock=30)
    for rnd in range(3):
        add(gw, s, book["id"], 2)
        p = preview(gw, s).json()
        key = f"k-{uuid.uuid4().hex}"
        assert post_order(gw, s, body_from(s, p), key=key, fault="lose_reserve_response").status_code == 503
        expected = 30 - 2 * rnd
        assert wait_until(lambda: available(gw, book["id"]) == expected)
        res = parallel(2, lambda i: post_order(gw, s, body_from(s, p), key=key, fault="delay_before_tx2:1"))
        ok = {r.json()["order_id"] for r in res if r.status_code == 201}
        others = [r.json()["error"]["code"] for r in res if r.status_code != 201]
        assert len(ok) == 1 and set(others) <= {"CHECKOUT_IN_PROGRESS"}, [r.text for r in res]
        assert available(gw, book["id"]) == expected - 2


def test_saga_loses_conditional_tx2_to_recovery(gw, shopper, make_book, order_db, catalog_internal):
    """BR-CHK-10, Saga side: while the Saga waits before TX2, the order is failed by the recovery transition (simulated with
    the same conditional SQL + the release the outbox would deliver). TX2 updates 0 rows -> 503 CHECKOUT_ABORTED, no items,
    no voucher use, no ORDER_PLACED; stock released once."""
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    p = preview(gw, s).json()
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", post_order(gw, s, body_from(s, p), fault="delay_before_tx2:5")))
    t.start()
    row = wait_until(lambda: order_db.one("SELECT id::text FROM orders WHERE user_id = %(u)s AND status = 'CREATING'", {"u": s.user_id}), 10, 0.1)
    assert row and wait_until(lambda: available(gw, book["id"]) == 3, 5, 0.1)          # reserve done, Saga now sleeping
    oid = row[0]
    assert order_db.one("UPDATE orders SET status = 'FAILED' WHERE id = %(o)s AND status = 'CREATING' RETURNING id", {"o": oid})
    order_db.all("""INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, reason)
                    VALUES (%(o)s, 'CREATING', 'FAILED', 'SYSTEM', 'RECOVERY (simulated in test)') RETURNING id""", {"o": oid})
    order_db.all("UPDATE idempotency_keys SET status = 'FAILED' WHERE order_id = %(o)s RETURNING id", {"o": oid})
    order_db.all("UPDATE carts SET checkout_order_id = NULL, checkout_locked_at = NULL WHERE checkout_order_id = %(o)s RETURNING id", {"o": oid})
    assert catalog_internal.post(f"/internal/reservations/{oid}/release", json={"reason": "CHECKOUT_FAILED"}).status_code == 200
    t.join()
    assert out["r"].status_code == 503 and out["r"].json()["error"]["code"] == "CHECKOUT_ABORTED"
    assert order_db.one("SELECT status FROM orders WHERE id = %(o)s", {"o": oid}) == ("FAILED",)
    assert order_db.one("SELECT count(*) FROM order_items WHERE order_id = %(o)s", {"o": oid}) == (0,)
    assert outbox(order_db, oid) == []
    assert available(gw, book["id"]) == 5
    assert gw.get("/api/v1/cart", headers=s.headers).json()["total_items"] == 2


def test_reservation_consumed_is_terminal_not_retried(gw, admin, shopper, make_book, order_db, catalog_internal, order_direct):
    """AC-CAN-03 race seen from the outbox: the parcel was handed over (Catalog CONSUMED; the hand-over itself is P6-06 and is
    simulated through Catalog's A2 endpoint) while an admin cancelled. 409 RESERVATION_CONSUMED is neither retried forever
    nor treated as success: the event is SKIPPED with its reason, counted for the alert, and later events still go out."""
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 1)
    oid = place(gw, s)[0].json()["order_id"]
    assert gw.post(f"/api/v1/admin/orders/{oid}/start-processing", headers=admin).status_code == 200
    assert catalog_internal.post(f"/internal/reservations/{oid}/consume").status_code == 200
    before = order_metric(order_direct, "outbox_dispatch_total", destination="catalog", outcome="terminal")
    assert gw.post(f"/api/v1/admin/orders/{oid}/cancel", headers=admin, json={"reason": "Hủy trùng lúc bàn giao"}).status_code == 200

    def settled():
        ev = {e[1]: e for e in outbox(order_db, oid)}
        return ev if ev["RELEASE_RESERVATION"][3] == "SKIPPED" and ev["ORDER_CANCELLED"][3] == "DISPATCHED" else None
    ev = wait_until(settled, 30)
    assert ev, outbox(order_db, oid)
    assert ev["RELEASE_RESERVATION"][4] == 1 and "RESERVATION_CONSUMED" in ev["RELEASE_RESERVATION"][5]
    assert available(gw, book["id"]) == 4                                                  # not silently restocked
    assert order_metric(order_direct, "outbox_dispatch_total", destination="catalog", outcome="terminal") == before + 1
