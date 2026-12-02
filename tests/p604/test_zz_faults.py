"""Container-level faults on the TEST stack (run last; each test restores what it stops or pauses):
REPRO-11 / ORD-3 (Order dies after the reserve), AC-INV-09 (real recovery racing the Saga), AC-CHK-06 (Catalog hangs during
the reserve), Shipping hangs during S3 (worst-case timing), AC-NTF-02 (Notification down then back), AC-OBX-02 (Order
restarted in the middle of the cancel chain), AC-NTF-06 (admin re-sends a FAILED order mail)."""
import os
import threading
import time
import uuid

import httpx

from tests.p604.conftest import (add, available, body_from, docker, mails, order_metric, outbox, post_order, preview, place,
                                 reservation, wait_healthy, wait_until)

ORDER, CATALOG, SHIPPING, NOTIFICATION, MAILPIT = (f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-order-service", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-catalog-service", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-shipping-service",
                                                   f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-notification-service", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-mailpit")


def _alive(client) -> bool:
    try:
        return client.get("/livez").status_code == 200
    except httpx.HTTPError:
        return False


def _try_post(gw, s, body, key, fault):
    try:
        return post_order(gw, s, body, key=key, fault=fault)
    except httpx.HTTPError as exc:                       # the process died mid-request
        return exc


def test_repro_11_order_dies_after_reserve_then_recovery_and_same_key(gw, shopper, make_book, order_db, cat_db, order_direct):
    """Baseline: stock 10 -> 7, no order, the same key answered 409 ORDER_IN_PROGRESS forever. Now: the CREATING order is
    failed by REC-01 (threshold 40 s in the test stack), the hold is released through the outbox, and the same key runs a
    new Saga."""
    s = shopper()
    book = make_book(stock=10)
    add(gw, s, book["id"], 3)
    p = preview(gw, s).json()
    key = f"k-{uuid.uuid4().hex}"
    r = _try_post(gw, s, body_from(s, p), key, "crash_after_reserve")
    assert isinstance(r, Exception) or r.status_code >= 500
    wait_healthy(ORDER)
    oid = order_db.one("SELECT id::text FROM orders WHERE user_id = %(u)s", {"u": s.user_id})[0]
    assert order_db.one("SELECT status FROM orders WHERE id = %(o)s", {"o": oid}) == ("CREATING",)
    assert available(gw, book["id"]) == 7
    busy = post_order(gw, s, body_from(s, p), key=key)
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "CHECKOUT_IN_PROGRESS"
    assert wait_until(lambda: order_db.one("SELECT status FROM orders WHERE id = %(o)s", {"o": oid}) == ("FAILED",), 120, 2)
    hist = order_db.all("SELECT actor_type, reason FROM order_status_history WHERE order_id = %(o)s AND to_status = 'FAILED'", {"o": oid})
    assert len(hist) == 1 and hist[0][0] == "SYSTEM" and hist[0][1].startswith("RECOVERY")
    assert wait_until(lambda: available(gw, book["id"]) == 10, 30)
    assert reservation(cat_db, oid) == ("RELEASED", False)
    assert order_metric(order_direct, "order_recovered_creating_total") >= 1
    again = post_order(gw, s, body_from(s, p), key=key)
    assert again.status_code == 201 and again.json()["order_id"] != oid
    assert available(gw, book["id"]) == 7


def test_ac_inv_09_recovery_worker_races_the_saga(gw, shopper, make_book, order_db, order_direct):
    """The Saga sleeps 60 s before TX2 (longer than the 40 s threshold + 15 s cycle): exactly one side ends the order."""
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    p = preview(gw, s).json()
    t0 = time.monotonic()
    r = post_order(order_direct, s, body_from(s, p), fault="delay_before_tx2:60", timeout=120)
    assert r.status_code == 503 and r.json()["error"]["code"] in ("CHECKOUT_TIMEOUT", "CHECKOUT_ABORTED") and time.monotonic() - t0 >= 60
    oid = order_db.one("SELECT id::text, status FROM orders WHERE user_id = %(u)s", {"u": s.user_id})
    assert oid[1] == "FAILED"
    hist = order_db.all("SELECT reason FROM order_status_history WHERE order_id = %(o)s AND to_status = 'FAILED'", {"o": oid[0]})
    assert len(hist) == 1 and hist[0][0].startswith("RECOVERY")
    assert [e[1] for e in outbox(order_db, oid[0])] == ["RELEASE_RESERVATION"]
    assert order_db.one("SELECT count(*) FROM order_items WHERE order_id = %(o)s", {"o": oid[0]}) == (0,)
    assert wait_until(lambda: available(gw, book["id"]) == 5)


def test_ac_chk_06_catalog_hangs_during_reserve(gw, shopper, make_book, order_db, cat_db):
    """Worst case S2: 3 tries x 3 s + backoff = ~9.6 s, inside the 25 s Saga deadline. The customer gets 503, the order is
    FAILED, and the release waits in the outbox until Catalog is back."""
    s = shopper()
    book = make_book(stock=8)
    add(gw, s, book["id"], 2)
    p = preview(gw, s).json()
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", post_order(gw, s, body_from(s, p), fault="sleep_after_lookup:2")))
    t0 = time.monotonic()
    t.start()
    time.sleep(0.8)
    docker("pause", CATALOG)
    try:
        t.join()
        elapsed = time.monotonic() - t0
        r = out["r"]
        assert r.status_code == 503 and r.json()["error"]["code"] == "CATALOG_UNAVAILABLE", r.text
        assert elapsed < 25, elapsed
        oid = order_db.one("SELECT id::text, status FROM orders WHERE user_id = %(u)s", {"u": s.user_id})
        assert oid[1] == "FAILED"
        ev = outbox(order_db, oid[0])
        assert [e[1] for e in ev] == ["RELEASE_RESERVATION"] and ev[0][3] == "PENDING"
    finally:
        docker("unpause", CATALOG)
    assert wait_until(lambda: outbox(order_db, oid[0])[0][3] == "DISPATCHED", 90, 1)
    assert reservation(cat_db, oid[0])[0] == "RELEASED"
    assert available(gw, book["id"]) == 8
    print(f"worst-case S2 timing: {elapsed:.1f}s")


def test_shipping_hangs_during_quote(gw, shopper, make_book, order_db):
    s = shopper()
    book = make_book(stock=6)
    add(gw, s, book["id"], 1)
    p = preview(gw, s).json()
    docker("pause", SHIPPING)
    try:
        t0 = time.monotonic()
        r = post_order(gw, s, body_from(s, p))
        elapsed = time.monotonic() - t0
    finally:
        docker("unpause", SHIPPING)
    assert r.status_code == 503 and r.json()["error"]["code"] == "SHIPPING_UNAVAILABLE"
    assert elapsed < 10, elapsed                                            # S3: 2 tries x 2 s + 0.2 s
    assert order_db.one("SELECT status FROM orders WHERE user_id = %(u)s", {"u": s.user_id}) == ("FAILED",)
    assert wait_until(lambda: available(gw, book["id"]) == 6)
    assert gw.get("/api/v1/cart", headers=s.headers).json()["total_items"] == 1


def test_ac_ntf_02_notification_down_then_back(gw, mailpit, shopper, make_book, order_db):
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    docker("stop", NOTIFICATION)
    try:
        t0 = time.monotonic()
        r, _ = place(gw, s)
        assert r.status_code == 201 and time.monotonic() - t0 < 5          # ordering never waits for mail (BR-NTF-13)
        oid, code = r.json()["order_id"], r.json()["order_code"]
        assert wait_until(lambda: {e[1]: e for e in outbox(order_db, oid)}["ORDER_PLACED"][5] is not None, 30)   # a failed try recorded
        ev = {e[1]: e for e in outbox(order_db, oid)}["ORDER_PLACED"]
        assert ev[3] == "PENDING" and ev[5]
    finally:
        docker("start", NOTIFICATION)
        wait_healthy(NOTIFICATION)
    assert wait_until(lambda: {e[1]: e for e in outbox(order_db, oid)}["ORDER_PLACED"][3] == "DISPATCHED", 90, 1)
    assert wait_until(lambda: f"BookStore3P - Đã nhận đơn hàng {code}" in mails(mailpit, s.email), 30)
    assert mails(mailpit, s.email).count(f"BookStore3P - Đã nhận đơn hàng {code}") == 1


def test_ac_obx_02_cancel_chain_survives_order_restart(gw, mailpit, shopper, make_book, order_db):
    """While Notification is down, its head blocks Catalog. Order restart preserves the chain and deferred rows."""
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    docker("stop", NOTIFICATION)
    try:
        r, _ = place(gw, s)
        oid, code = r.json()["order_id"], r.json()["order_code"]
        assert gw.post(f"/api/v1/orders/{oid}/cancel", headers=s.headers, json={"reason_code": "CHANGE_ADDRESS"}).status_code == 200
        assert wait_until(lambda: next(e for e in outbox(order_db, oid) if e[1] == "ORDER_PLACED")[5], 30)
        release = next(e for e in outbox(order_db, oid) if e[1] == "RELEASE_RESERVATION")
        assert release[3:5] == ("PENDING", 0) and available(gw, book["id"]) == 3
        docker("restart", ORDER)
        wait_healthy(ORDER)
    finally:
        docker("start", NOTIFICATION)
        wait_healthy(NOTIFICATION)

    def done():
        ev = {e[1]: e for e in outbox(order_db, oid)}
        return ev if all(ev[t][3] == "DISPATCHED" for t in ("RELEASE_RESERVATION", "ORDER_PLACED", "ORDER_CANCELLED")) else None
    ev = wait_until(done, 120, 1)
    assert ev, outbox(order_db, oid)
    assert ev["ORDER_PLACED"][6] < ev["RELEASE_RESERVATION"][6] < ev["ORDER_CANCELLED"][6]
    if os.getenv("TEST_STACK_PREFIX") == "bs3p-p610-qa":
        ordered = outbox(order_db, oid)
        assert {row[3] for row in ordered} == {"DISPATCHED"}
        timestamps = [row[6] for row in ordered]
        assert all(left < right for left, right in zip(timestamps, timestamps[1:]))
    else:
        assert all(ev[t][3:5] == ("PENDING", 0) for t in ("CREATE_SHIPMENT", "CANCEL_SHIPMENT"))
    assert ev["CREATE_COD"][6] < ev["ORDER_PLACED"][6] < ev["CANCEL_COD"][6] < ev["ORDER_CANCELLED"][6]
    assert [e[1] for e in outbox(order_db, oid)] == ["CREATE_COD", "CREATE_SHIPMENT", "ORDER_PLACED", "RELEASE_RESERVATION",
                                                     "CANCEL_SHIPMENT", "CANCEL_COD", "ORDER_CANCELLED"]
    assert available(gw, book["id"]) == 5
    want = {f"BookStore3P - Đã nhận đơn hàng {code}", f"BookStore3P - Đơn hàng {code} đã hủy"}
    assert wait_until(lambda: want <= set(mails(mailpit, s.email)), 30)


def test_ac_obx_03_order_dies_after_catalog_http_and_replays_once(gw, shopper, make_book, order_db, cat_db,
                                                             catalog_internal, ntf_db):
    s = shopper()
    book = make_book(stock=5)
    add(gw, s, book["id"], 2)
    placed, _ = place(gw, s)
    assert placed.status_code == 201
    oid, code = placed.json()["order_id"], placed.json()["order_code"]
    assert wait_until(lambda: next(e for e in outbox(order_db, oid) if e[1] == "ORDER_PLACED")[3] == "DISPATCHED", 30)
    restarts = int(docker("inspect", "-f", "{{.RestartCount}}", ORDER))
    cancelled = gw.post(f"/api/v1/orders/{oid}/cancel", headers={**s.headers, "X-Request-ID": "test-order-outbox-after-send"},
                        json={"reason_code": "CHANGE_ADDRESS"})
    assert cancelled.status_code == 200
    assert wait_until(lambda: int(docker("inspect", "-f", "{{.RestartCount}}", ORDER)) > restarts, 30, 0.25)

    def release_state():
        return order_db.one("""SELECT status, attempts, claim_token IS NOT NULL, locked_until > now(), completed_at
                                FROM outbox_events WHERE aggregate_id = %(o)s AND event_type = 'RELEASE_RESERVATION'""", {"o": oid})

    def release_movements():
        return cat_db.one("SELECT count(*) FROM inventory_logs WHERE order_id = %(o)s AND movement_type = 'RELEASE'", {"o": oid})

    assert release_state() == ("PENDING", 1, True, True, None)
    assert reservation(cat_db, oid) == ("RELEASED", False) and release_movements() == (1,)
    cancel_key = {"k": f"ORDER_CANCELLED:{code}"}
    assert ntf_db.one("SELECT count(*) FROM notifications WHERE event_key = %(k)s", cancel_key) == (0,)
    follower = next(e for e in outbox(order_db, oid) if e[1] == "ORDER_CANCELLED")
    assert follower[3:5] == ("PENDING", 0)

    wait_healthy(ORDER)
    assert wait_until(lambda: release_state()[:3] == ("DISPATCHED", 2, False), 90)
    assert wait_until(lambda: next(e for e in outbox(order_db, oid) if e[1] == "ORDER_CANCELLED")[3] == "DISPATCHED", 40)
    assert ntf_db.one("SELECT count(*) FROM notifications WHERE event_key = %(k)s", cancel_key) == (1,)
    late = catalog_internal.post(f"/internal/reservations/{oid}/release", json={"reservation_id": oid, "reason": "ORDER_CANCELLED"})
    assert late.status_code == 200
    assert release_movements() == (1,) and available(gw, book["id"]) == 5


def test_ac_ntf_06_admin_resends_failed_order_mail(gw, admin, mailpit, shopper, make_book, ntf_db):
    """SMTP unreachable until the 6th attempt fails (test schedule 2/4/6/8/10 s) -> FAILED; SMTP back; admin re-sends."""
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    docker("stop", MAILPIT)
    try:
        r, _ = place(gw, s)
        code = r.json()["order_code"]
        key = f"ORDER_PLACED:{code}"
        assert wait_until(lambda: ntf_db.one("SELECT status FROM notifications WHERE event_key = %(k)s", {"k": key}) == ("FAILED",), 90, 1)
    finally:
        docker("start", MAILPIT)
        assert wait_until(lambda: _alive(mailpit), 60, 1)
    nid, attempts = ntf_db.one("SELECT id::text, attempt_count FROM notifications WHERE event_key = %(k)s", {"k": key})
    assert attempts == 6
    listed = gw.get("/api/v1/admin/notifications", headers=admin, params={"status": "FAILED"}).json()
    row = next(x for x in listed["items"] if x["id"] == nid)
    assert row["resendable"] is True
    rs = gw.post(f"/api/v1/admin/notifications/{nid}/resend", headers=admin)
    assert rs.status_code == 200, rs.text
    assert wait_until(lambda: ntf_db.one("SELECT status FROM notifications WHERE id = %(i)s", {"i": nid}) == ("SENT",), 30)
    assert wait_until(lambda: mails(mailpit, s.email).count(f"BookStore3P - Đã nhận đơn hàng {code}") == 1, 30)
