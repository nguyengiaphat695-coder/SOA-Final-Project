"""Order mails through the outbox (BR-NTF-03/04, AC-NTF-01): one ORDER_PLACED / ORDER_CANCELLED per order, none for a
failed checkout, duplicates and late re-deliveries absorbed by event_key. Notification-down scenarios: test_zz_faults.py."""
import httpx
import pytest

from tests.p604.conftest import add, body_from, cfg, mails, place, post_order, preview, wait_until


@pytest.fixture(scope="session")
def ntf_internal():
    with httpx.Client(base_url=cfg("NOTIFICATION_URL").rstrip("/"), timeout=15,
                      headers={"X-Internal-Token": cfg("INTERNAL_SERVICE_TOKEN"), "X-Service-Name": "order-service"}) as c:
        yield c


def _order_mails(mailpit, email):
    return sorted(x for x in mails(mailpit, email) if "đơn hàng" in x.lower() or "Đơn hàng" in x)


def test_order_placed_then_cancelled_one_mail_each(gw, mailpit, shopper, make_book, ntf_db):
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    r, _ = place(gw, s)
    code, oid = r.json()["order_code"], r.json()["order_id"]
    assert wait_until(lambda: _order_mails(mailpit, s.email) == [f"BookStore3P - Đã nhận đơn hàng {code}"])
    assert gw.post(f"/api/v1/orders/{oid}/cancel", headers=s.headers, json={"reason_code": "CHANGED_MIND"}).status_code == 200
    assert wait_until(lambda: len(_order_mails(mailpit, s.email)) == 2)
    assert _order_mails(mailpit, s.email) == sorted([f"BookStore3P - Đã nhận đơn hàng {code}", f"BookStore3P - Đơn hàng {code} đã hủy"])
    rows = ntf_db.all("SELECT event_key, status, source_service FROM notifications WHERE event_key IN (%(a)s, %(b)s) ORDER BY event_key",
                      {"a": f"ORDER_CANCELLED:{code}", "b": f"ORDER_PLACED:{code}"})
    assert rows == [(f"ORDER_CANCELLED:{code}", "SENT", "ORDER"), (f"ORDER_PLACED:{code}", "SENT", "ORDER")]


def test_failed_checkout_sends_no_order_mail(gw, mailpit, shopper, make_book, set_price, ntf_db):
    s = shopper()
    book = make_book(stock=5, price=100000)
    add(gw, s, book["id"], 1)
    stale = preview(gw, s).json()
    set_price(book, 110000)
    assert post_order(gw, s, body_from(s, stale)).status_code == 409
    ok, _ = place(gw, s)
    code = ok.json()["order_code"]
    assert wait_until(lambda: len(_order_mails(mailpit, s.email)) == 1)
    assert _order_mails(mailpit, s.email) == [f"BookStore3P - Đã nhận đơn hàng {code}"]
    assert ntf_db.one("SELECT count(*) FROM notifications WHERE recipient_email = %(e)s AND type = 'ORDER_PLACED'", {"e": s.email}) == (1,)


def test_ac_ntf_01_duplicate_and_late_delivery_one_mail(gw, mailpit, shopper, make_book, order_db, ntf_internal, ntf_db):
    """The outbox is at-least-once: re-sending the very same event (worker died after HTTP, or a late duplicate after
    SENT) returns 200 and creates no second mail."""
    s = shopper()
    add(gw, s, make_book(stock=5)["id"], 1)
    r, _ = place(gw, s)
    code, oid = r.json()["order_code"], r.json()["order_id"]
    assert wait_until(lambda: len(_order_mails(mailpit, s.email)) == 1)
    payload = order_db.one("""SELECT payload FROM outbox_events WHERE aggregate_id = %(o)s AND event_type = 'ORDER_PLACED'""", {"o": oid})[0]
    for _ in range(2):
        dup = ntf_internal.post("/internal/notifications", json=payload)
        assert dup.status_code == 200, dup.text
    assert ntf_db.one("SELECT count(*), max(status) FROM notifications WHERE event_key = %(k)s", {"k": f"ORDER_PLACED:{code}"}) == (1, "SENT")
    assert not wait_until(lambda: len(_order_mails(mailpit, s.email)) > 1, 4)
