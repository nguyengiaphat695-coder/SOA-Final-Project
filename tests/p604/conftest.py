"""P6-04 Cart, Voucher, Order Saga — against a RUNNING test stack (never the original volume).

Env (same as P6-03 plus): MAILPIT_URL, ORDER_INTERNAL_URL (order-service port published by the TEST override, used for
fault tests whose duration exceeds the gateway's 60 s proxy timeout). The stack must run with ORDER_TEST_FAULTS_ENABLED=true,
ORDER_RECOVERY_THRESHOLD_S=40, VNPAY_CHECKOUT_ENABLED=true and Mailpit (profile test). Fault tests stop/pause containers
with the docker CLI; they restore them in `finally`.
"""
import datetime as dt
import re
import subprocess
import time
import uuid
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest

from tests.p603.conftest import DB, cfg, isbn13, parallel  # noqa: F401  (re-exported for the P6-04 tests)

psycopg = pytest.importorskip("psycopg")


# ------------------------------------------------------------------ clients and databases
@pytest.fixture(scope="session")
def gw():
    with httpx.Client(base_url=cfg("GATEWAY_BASE_URL").rstrip("/"), timeout=60) as c:
        yield c


@pytest.fixture(scope="session")
def order_direct():
    """order-service without the gateway (long fault scenarios)."""
    with httpx.Client(base_url=cfg("ORDER_INTERNAL_URL").rstrip("/"), timeout=120) as c:
        yield c


@pytest.fixture(scope="session")
def mailpit():
    with httpx.Client(base_url=cfg("MAILPIT_URL").rstrip("/"), timeout=10) as c:
        yield c


@pytest.fixture(scope="session")
def admin(gw):
    r = gw.post("/api/v1/auth/login", json={"email": "admin@bookstore3p.vn", "password": cfg("SEED_ADMIN_PASSWORD")})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _db(name_key: str, default: str) -> DB:
    p = urlsplit(cfg("STACK_DB_ADMIN_URL").replace("postgresql+psycopg://", "postgresql://"))
    return DB(urlunsplit((p.scheme, p.netloc, "/" + cfg(name_key, default), "", "")))


@pytest.fixture(scope="session")
def order_db():
    return _db("ORDER_DB_NAME", "order_db")


@pytest.fixture(scope="session")
def cat_db():
    return _db("CATALOG_DB_NAME", "catalog_db")


@pytest.fixture(scope="session")
def auth_db():
    return _db("AUTH_DB_NAME", "auth_db")


@pytest.fixture(scope="session")
def ntf_db():
    return _db("NOTIFICATION_DB_NAME", "notification_db")


# ------------------------------------------------------------------ helpers
def wait_until(fn, timeout: float = 25.0, interval: float = 0.3):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    return last


def available(gw, book_id) -> int:
    return gw.get(f"/api/v1/books/{book_id}").json()["available"]


def docker(*args: str, check: bool = True) -> str:
    out = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", timeout=180)
    if check and out.returncode != 0:
        raise AssertionError(f"docker {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


def wait_healthy(container: str, timeout: float = 120.0) -> None:
    def ok():
        return docker("inspect", "-f", "{{.State.Health.Status}}", container, check=False).strip() == "healthy"
    assert wait_until(ok, timeout, 1.0), f"{container} not healthy"


class Shopper:
    def __init__(self, email: str, password: str, headers: dict, user_id: str, address_id: str | None):
        self.email, self.password, self.headers, self.user_id, self.address_id = email, password, headers, user_id, address_id


def verify_email(gw, mailpit, email: str) -> None:
    def find_messages():
        try:
            reply = mailpit.get("/api/v1/search", params={"query": f'to:"{email}"'}, timeout=2)
        except httpx.TransportError:
            return None  # Retry a transient read failure within the existing polling deadline.
        reply.raise_for_status()
        return reply.json().get("messages")

    msgs = wait_until(find_messages, 20, 0.25)
    assert msgs, f"no verification mail for {email}"
    text = mailpit.get(f"/api/v1/message/{msgs[0]['ID']}").json()["Text"]
    token = re.search(r"#token=([\w-]+)", text).group(1)
    assert gw.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200


@pytest.fixture(scope="session")
def shopper(gw, mailpit):
    def _make(*, verified: bool = True, province: str = "Thành phố Hồ Chí Minh", with_address: bool = True) -> Shopper:
        email = f"p604_{uuid.uuid4().hex[:10]}@test.bookstore3p.vn"
        pw = f"P604{uuid.uuid4().hex[:8]}a1"
        r = gw.post("/api/v1/auth/register", json={"full_name": "Khách P6-04", "email": email, "phone": "0912345678", "password": pw})
        assert r.status_code == 201, r.text
        if verified:
            verify_email(gw, mailpit, email)
        login = gw.post("/api/v1/auth/login", json={"email": email, "password": pw}).json()
        headers = {"Authorization": f"Bearer {login['access_token']}"}
        address_id = None
        if with_address:
            a = gw.post("/api/v1/users/me/addresses", headers=headers, json={
                "recipient_name": "Khách P6-04", "recipient_phone": "0912345678", "province": province,
                "ward": "Phường Bến Thành", "street_address": "1 Lê Lợi", "is_default": True})
            assert a.status_code == 201, a.text
            address_id = a.json()["id"]
        return Shopper(email, pw, headers, login["user"]["id"], address_id)
    return _make


@pytest.fixture(scope="session")
def refs(gw, admin):
    tag = uuid.uuid4().hex[:6]
    cat = gw.post("/api/v1/admin/categories", headers=admin, json={"name": f"Thể loại P6-04 {tag}"}).json()
    pub = gw.post("/api/v1/admin/publishers", headers=admin, json={"name": f"NXB P6-04 {tag}"}).json()
    author = gw.post("/api/v1/admin/authors", headers=admin, json={"display_name": "Tác Giả P6-04", "disambiguation": tag}).json()
    return {"category": cat["id"], "publisher": pub["id"], "author": author["id"]}


@pytest.fixture(scope="session")
def make_book(gw, admin, refs):
    def _make(*, stock: int = 10, price: int = 100000) -> dict:
        body = {"isbn": isbn13(), "title": f"Sách P6-04 {uuid.uuid4().hex[:6]}", "author_ids": [refs["author"]],
                "category_id": refs["category"], "publisher_id": refs["publisher"], "publish_year": 2024, "pages": 200,
                "weight_grams": 250, "original_price": max(price, 120000), "sale_price": price,
                "cover_url": "/assets/covers/clean-code.svg", "description": "Dữ liệu kiểm thử P6-04"}
        r = gw.post("/api/v1/admin/books", headers=admin, json=body)
        assert r.status_code == 201, r.text
        book = r.json()["book"]
        book["_body"] = body
        if stock:
            rec = gw.post("/api/v1/admin/inventory/receipts", headers=admin,
                          json={"book_id": book["id"], "quantity": stock, "document_no": f"PN-{uuid.uuid4().hex[:6]}"})
            assert rec.status_code == 201, rec.text
        return book
    return _make


@pytest.fixture(scope="session")
def set_price(gw, admin):
    def _set(book: dict, price: int) -> None:
        body = dict(book["_body"], sale_price=price, original_price=max(price, book["_body"]["original_price"]))
        r = gw.put(f"/api/v1/admin/books/{book['id']}", headers=admin, json=body)
        assert r.status_code == 200, r.text
        book["_body"] = body
    return _set


@pytest.fixture(scope="session")
def set_active(gw, admin):
    def _set(book_id: str, active: bool) -> None:
        r = gw.patch(f"/api/v1/admin/books/{book_id}/status", headers=admin, json={"is_active": active})
        assert r.status_code == 200, r.text
    return _set


def add(gw, s: Shopper, book_id: str, qty: int = 1):
    return gw.post("/api/v1/cart/items", headers=s.headers, json={"book_id": book_id, "quantity": qty})


def preview(gw, s: Shopper, voucher: str | None = None, address_id: str | None = None):
    return gw.post("/api/v1/checkout/preview", headers=s.headers, json={"address_id": address_id or s.address_id, "voucher_code": voucher})


def body_from(s: Shopper, p: dict, method: str = "COD", voucher: str | None = None) -> dict:
    return {"address_id": p["address"]["address_id"] if p.get("address") else s.address_id, "address_version": p["address_version"],
            "payment_method": method, "voucher_code": voucher,
            "seen": {"lines": [{"book_id": x["book_id"], "quantity": x["quantity"], "unit_price": x["unit_price"]} for x in p["lines"]],
                     "discount": p["discount"], "shipping_fee": p["shipping_fee"]}}


def post_order(client, s: Shopper, body: dict, key: str | None = None, fault: str | None = None, timeout: float = 60):
    h = {**s.headers, "Idempotency-Key": key or f"k-{uuid.uuid4().hex}"}
    if fault:
        h["X-Test-Fault"] = fault
    return client.post("/api/v1/orders", headers=h, json=body, timeout=timeout)


def place(gw, s: Shopper, method: str = "COD", voucher: str | None = None, key: str | None = None, fault: str | None = None):
    pv = preview(gw, s, voucher)
    assert pv.status_code == 200, pv.text
    return post_order(gw, s, body_from(s, pv.json(), method, voucher), key, fault), pv.json()


@pytest.fixture(scope="session")
def make_voucher(gw, admin):
    def _make(**kw) -> dict:
        now = dt.datetime.now(dt.timezone.utc)
        body = {"code": f"T{uuid.uuid4().hex[:9].upper()}", "name": "Voucher kiểm thử P6-04", "discount_type": "PERCENT",
                "discount_value": 10, "max_discount": None, "min_order_amount": 0,
                "starts_at": (now - dt.timedelta(hours=1)).isoformat(), "ends_at": (now + dt.timedelta(days=7)).isoformat(),
                "usage_limit_total": None, "usage_limit_per_user": 1, "is_active": True}
        body.update(kw)
        r = gw.post("/api/v1/admin/vouchers", headers=admin, json=body)
        assert r.status_code == 201, r.text
        return r.json()
    return _make


def outbox(order_db: DB, order_id: str):
    return order_db.all("""SELECT aggregate_seq, event_type, destination, status, attempts, last_error, completed_at
                             FROM outbox_events WHERE aggregate_type = 'ORDER' AND aggregate_id = %(o)s ORDER BY aggregate_seq""", {"o": order_id})


def reservation(cat_db: DB, reservation_id: str):
    row = cat_db.one("SELECT status, is_tombstone FROM stock_reservations WHERE order_id = %(r)s", {"r": reservation_id})
    return row


def mails(mailpit, email: str) -> list[str]:
    return [m["Subject"] for m in mailpit.get("/api/v1/search", params={"query": f'to:"{email}"'}).json().get("messages", [])]


@pytest.fixture(scope="session")
def catalog_internal():
    """Catalog A2 endpoints as Order would call them (used to simulate a Shipping hand-over that P6-06 will perform)."""
    with httpx.Client(base_url=cfg("CATALOG_INTERNAL_URL").rstrip("/"), timeout=30,
                      headers={"X-Internal-Token": cfg("INTERNAL_SERVICE_TOKEN"), "X-Service-Name": "order-service"}) as c:
        yield c


def order_metric(order_direct, name: str, **labels) -> float:
    text = order_direct.get("/metrics").text
    want = ",".join(f'{k}="{v}"' for k, v in labels.items())
    for line in text.splitlines():
        if line.startswith(name + ("{" + want + "}" if want else " ")) or (want and line.startswith(name + "{") and want in line):
            return float(line.rsplit(" ", 1)[1])
    return 0.0
