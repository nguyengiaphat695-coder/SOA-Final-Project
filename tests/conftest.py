import hashlib
import hmac
import os
import re
import secrets
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
import httpx
import pytest


def load_env_defaults() -> dict[str, str]:
    values: dict[str, str] = {}
    test_file = os.getenv("TEST_ENV_FILE")
    if not test_file:
        return values
    env_path = Path(test_file)
    if env_path.name in {".env", ".env.demo"}:
        raise RuntimeError("Set TEST_ENV_FILE to an isolated test configuration")
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip()
    return values


ENV_FILE = load_env_defaults()


def get_config(key: str, default: str) -> str:
    return os.getenv(key) or ENV_FILE.get(key) or default


def pytest_collection_modifyitems(items):
    if get_config("TEST_STACK_PREFIX", "") != "bs3p-p610-qa":
        return
    # These checks assert fresh seed and an empty report before business fixtures create rows.
    def priority(item):
        folder = item.path.parent.name
        return {"p608": 0, "p609": 1}.get(folder, 2)
    items.sort(key=priority)


def sign_vnpay_params(params: dict[str, str], secret: str) -> str:
    filtered = {
        k: str(v)
        for k, v in params.items()
        if k.startswith("vnp_") and k not in {"vnp_SecureHash", "vnp_SecureHashType"} and v is not None and v != ""
    }
    sorted_items = sorted(filtered.items(), key=lambda x: x[0])
    hash_data = "&".join(f"{k}={urllib.parse.quote_plus(v)}" for k, v in sorted_items)
    return hmac.new(secret.encode("utf-8"), hash_data.encode("utf-8"), hashlib.sha512).hexdigest()


def parse_vnpay_payment_url(payment_url: str) -> dict[str, str]:
    parsed = urllib.parse.urlparse(payment_url)
    qs = urllib.parse.parse_qs(parsed.query)
    return {k: v[0] for k, v in qs.items() if v}


@pytest.fixture(scope="session")
def gateway_url() -> str:
    return get_config("GATEWAY_BASE_URL", "http://localhost:8080").rstrip("/")


@pytest.fixture(scope="session")
def vnpay_secret() -> str:
    secret = get_config("VNPAY_HASH_SECRET", "")
    if not secret.startswith("TESTONLY"):
        pytest.fail("VNPAY_HASH_SECRET must be a TESTONLY value on the isolated test stack")
    return secret


@pytest.fixture(scope="session")
def http_client(gateway_url: str) -> httpx.Client:
    with httpx.Client(base_url=gateway_url, timeout=15.0) as client:
        try:
            resp = client.get("/gateway/health")
        except httpx.HTTPError as exc:
            pytest.fail(f"Khong the ket noi API Gateway tai {gateway_url}: {exc}")
        assert resp.status_code == 200, f"Gateway health tra ve {resp.status_code}: {resp.text}"
        yield client


@pytest.fixture(scope="module")
def admin_headers(http_client: httpx.Client) -> dict[str, str]:
    # A full run lasts longer than the 15-minute access token. Authenticate once per module.
    admin_password = get_config("SEED_ADMIN_PASSWORD", "")
    if not admin_password:
        pytest.fail("Thieu SEED_ADMIN_PASSWORD trong .env hoac bien moi truong")
    resp = http_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@bookstore3p.vn", "password": admin_password},
    )
    assert resp.status_code == 200, f"Dang nhap admin that bai: {resp.text}"
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def verify_email_via_mailpit(http_client: httpx.Client, email: str) -> None:
    """P6-04: ordering needs a verified e-mail (BR-CHK-01). The test stack sends mail to Mailpit (BR-NTF-12)."""
    mailpit = get_config("MAILPIT_URL", "http://127.0.0.1:8025").rstrip("/")
    with httpx.Client(base_url=mailpit, timeout=10.0) as m:
        msgs: list = []
        for _ in range(80):
            msgs = m.get("/api/v1/search", params={"query": f'to:"{email}"'}).json().get("messages", [])
            if msgs:
                break
            time.sleep(0.25)
        assert msgs, f"Khong thay thu xac minh cho {email} trong Mailpit ({mailpit})"
        text = m.get(f"/api/v1/message/{msgs[0]['ID']}").json()["Text"]
    token = re.search(r"#token=([\w-]+)", text).group(1)
    res = http_client.post("/api/v1/auth/verify-email", json={"token": token})
    assert res.status_code == 200, f"Xac minh email that bai: {res.text}"


@pytest.fixture(scope="session")
def customer_factory(http_client: httpx.Client) -> Callable[..., tuple[dict, dict[str, str]]]:
    """P6-04: by default the customer is ready to order — e-mail verified and one default address in the address book
    (orders take an address_id, never a free-form address: BR-CHK-02). user["address_id"] holds that address."""

    def _create_customer(ready: bool = True) -> tuple[dict, dict[str, str]]:
        suffix = uuid.uuid4().hex[:10]
        email = f"e2e_{suffix}@test.bookstore3p.vn"
        password = secrets.token_urlsafe(18) + "a1"     # BR-AUTH-01: letters and digits (P6-02)
        reg = http_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": f"Khach Thu Nghiem {suffix[:4]}",
                "email": email,
                "phone": f"09{uuid.uuid4().int % 100000000:08d}",
                "password": password,
            },
        )
        assert reg.status_code == 201, f"Dang ky khach that bai: {reg.text}"
        if ready:
            verify_email_via_mailpit(http_client, email)
        login = http_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, f"Dang nhap khach that bai: {login.text}"
        data = login.json()
        headers = {"Authorization": f"Bearer {data['access_token']}"}
        user = dict(data["user"], email=email)
        if ready:
            addr = http_client.post("/api/v1/users/me/addresses", headers=headers, json={
                "recipient_name": "Nguyen Van A", "recipient_phone": "0901234567", "province": "Thành phố Hồ Chí Minh",
                "ward": "Phường Tân Mỹ", "street_address": "19 Nguyễn Hữu Thọ", "is_default": True})
            assert addr.status_code == 201, f"Tao dia chi that bai: {addr.text}"
            user["address_id"] = addr.json()["id"]
        return user, headers

    return _create_customer


@pytest.fixture(scope="session")
def place_order(http_client: httpx.Client) -> Callable[..., tuple[httpx.Response, dict]]:
    """P6-04 checkout (UC10): preview, then POST /orders with exactly what the customer saw (BR-CHK-02, BR-PRC-03)."""

    def _place(headers: dict[str, str], address_id: str, payment_method: str = "COD", voucher_code: str | None = None,
               idempotency_key: str | None = None, fault: str | None = None) -> tuple[httpx.Response, dict]:
        pv = http_client.post("/api/v1/checkout/preview", headers=headers, json={"address_id": address_id, "voucher_code": voucher_code})
        assert pv.status_code == 200, f"Xem truoc don that bai: {pv.text}"
        p = pv.json()
        body = {"address_id": address_id, "address_version": p["address_version"], "payment_method": payment_method,
                "voucher_code": voucher_code,
                "seen": {"lines": [{"book_id": x["book_id"], "quantity": x["quantity"], "unit_price": x["unit_price"]} for x in p["lines"]],
                         "discount": p["discount"], "shipping_fee": p["shipping_fee"]}}
        extra = {"X-Test-Fault": fault} if fault else {}
        res = http_client.post("/api/v1/orders", headers={**headers, **extra, "Idempotency-Key": idempotency_key or f"t-{uuid.uuid4().hex}"},
                               json=body, timeout=60.0)
        return res, p

    return _place


@pytest.fixture(scope="session")
def catalog_refs(http_client: httpx.Client) -> tuple[str, str]:
    cats = http_client.get("/api/v1/categories")
    pubs = http_client.get("/api/v1/publishers")
    assert cats.status_code == 200 and len(cats.json()) > 0
    assert pubs.status_code == 200 and len(pubs.json()) > 0
    return cats.json()[0]["id"], pubs.json()[0]["id"]


@pytest.fixture(scope="module")
def book_factory(
    http_client: httpx.Client,
    admin_headers: dict[str, str],
    catalog_refs: tuple[str, str],
) -> Callable[..., dict]:
    cat_id, pub_id = catalog_refs

    def _valid_isbn13() -> str:
        # random TEST ISBN with a correct check digit (BR-CAT-02); titles are clearly test data, never a real book
        core = "9798" + f"{uuid.uuid4().int % 10**8:08d}"
        return core + str((10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core)) % 10) % 10)

    def _create_book(
        stock_quantity: int = 20,
        original_price: int = 120000,
        sale_price: int = 100000,
        is_featured: bool = False,
    ) -> dict:
        # P6-03: books are created by the admin catalogue API with author records (BR-CAT-05) and stock only enters
        # through a goods receipt with a document number (BR-CAT-15, BR-INV-03); the baseline posted stock directly.
        token = uuid.uuid4().hex[:8].upper()
        author = http_client.post("/api/v1/admin/authors", headers=admin_headers,
                                  json={"display_name": "Tac Gia Kiem Thu", "disambiguation": f"test {token}"})
        assert author.status_code == 201, f"Tao tac gia test that bai: {author.text}"
        resp = http_client.post(
            "/api/v1/admin/books",
            headers=admin_headers,
            json={
                "isbn": _valid_isbn13(),
                "title": f"Sach Kiem Thu E2E {token}",
                "author_ids": [author.json()["id"]],
                "category_id": cat_id,
                "publisher_id": pub_id,
                "publish_year": 2025,
                "pages": 240,
                "weight_grams": 300,
                "original_price": original_price,
                "sale_price": sale_price,
                "cover_url": "/assets/covers/de-men-phieu-luu-ky.svg",
                "description": f"Mo ta sach kiem thu {token}",
                "is_featured": is_featured,
            },
        )
        assert resp.status_code == 201, f"Tao sach test that bai: {resp.text}"
        book = resp.json()["book"]
        if stock_quantity:
            rec = http_client.post("/api/v1/admin/inventory/receipts", headers=admin_headers,
                                   json={"book_id": book["id"], "quantity": stock_quantity, "document_no": f"TEST-{token}"})
            assert rec.status_code == 201, f"Nhap kho test that bai: {rec.text}"
        book["stock_quantity"] = stock_quantity
        return book

    return _create_book


@pytest.fixture(scope="session")
def vnpay_order_factory(http_client: httpx.Client, place_order) -> Callable[..., dict]:
    """Checkout through Gateway with the isolated Payment service."""

    def _create(cust: tuple[dict, dict[str, str]], book_id: str, quantity: int, shipping_address: dict | None = None) -> dict:
        user, cust_headers = cust
        add_res = http_client.post("/api/v1/cart/items", headers=cust_headers, json={"book_id": book_id, "quantity": quantity})
        assert add_res.status_code == 200, add_res.text
        order_res, _ = place_order(cust_headers, user["address_id"], "VNPAY")
        assert order_res.status_code == 201, order_res.text
        order = dict(order_res.json())
        order["id"] = order["order_id"]
        assert order["status"] == "PENDING_PAYMENT"
        assert order["payment_url"], "Payment S4 did not return a link"
        return order

    return _create


@pytest.fixture(scope="session")
def vnpay_callback_builder(vnpay_secret: str) -> Callable[[str, str, str], dict[str, str]]:
    def _build(payment_url: str, response_code: str, txn_status: str) -> dict[str, str]:
        base = parse_vnpay_payment_url(payment_url)
        params = {
            "vnp_TmnCode": base["vnp_TmnCode"],
            "vnp_Amount": base["vnp_Amount"],
            "vnp_BankCode": "NCB",
            "vnp_BankTranNo": f"VNP{uuid.uuid4().hex[:8].upper()}",
            "vnp_CardType": "ATM",
            "vnp_OrderInfo": base["vnp_OrderInfo"],
            "vnp_PayDate": datetime.now(timezone(timedelta(hours=7))).strftime("%Y%m%d%H%M%S"),
            "vnp_ResponseCode": response_code,
            "vnp_TransactionNo": str(uuid.uuid4().int % 10**17 + 1),
            "vnp_TransactionStatus": txn_status,
            "vnp_TxnRef": base["vnp_TxnRef"],
        }
        params["vnp_SecureHash"] = sign_vnpay_params(params, vnpay_secret)
        return params

    return _build


@pytest.fixture
def shipping_address_hcm() -> dict[str, str]:
    return {
        "recipient_name": "Nguyen Van A",
        "recipient_phone": "0901234567",
        "province": "TP. Hồ Chí Minh",
        "district": "Quận 7",
        "ward": "Phường Tân Phong",
        "street_address": "19 Nguyễn Hữu Thọ",
    }
