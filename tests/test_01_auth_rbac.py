import secrets
import uuid
import httpx


def test_gateway_blocks_internal_endpoints(http_client: httpx.Client) -> None:
    r1 = http_client.get("/internal/orders/00000000-0000-0000-0000-000000000000/payment-result")
    r2 = http_client.post("/internal/inventory/reserve", json={"order_code": "X", "items": []})
    assert r1.status_code == 403
    assert r2.status_code == 403


def test_register_duplicate_login_wrong_password_and_rbac(http_client: httpx.Client, admin_headers: dict[str, str]) -> None:
    suffix = uuid.uuid4().hex[:8]
    email = f"rbac_{suffix}@test.bookstore3p.vn"
    password = secrets.token_urlsafe(18) + "a1"     # BR-AUTH-01: letters and digits (P6-02)

    reg = http_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Nguyen Thi Binh",
            "email": email,
            "phone": "0912345678",
            "password": password,
        },
    )
    assert reg.status_code == 201
    # P6-02 (API_SPECIFICATION 2.1): 201 {user_id, email, email_verified:false}; the baseline expected a full user
    # with "role". The role is still checked below through login.
    assert reg.json()["email_verified"] is False

    dup = http_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Nguyen Thi Binh",
            "email": email,
            "phone": "0912345678",
            "password": password,
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_EXISTS"

    bad_login = http_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword999"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    cust_login = http_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert cust_login.status_code == 200
    cust_data = cust_login.json()
    assert cust_data["user"]["role"] == "customer"
    cust_headers = {"Authorization": f"Bearer {cust_data['access_token']}"}

    # P6-04: admin order list is GET /api/v1/admin/orders (API_SPECIFICATION 2.3); baseline /api/v1/orders/admin/all is gone
    assert http_client.get("/api/v1/admin/orders", headers=cust_headers).status_code == 403
    assert http_client.get("/api/v1/admin/vouchers", headers=cust_headers).status_code == 403
    assert http_client.get("/api/v1/shipments/admin/all", headers=cust_headers).status_code == 403
    assert http_client.get("/api/v1/admin/payments/attempts", headers=cust_headers).status_code == 403
    # P6-03: catalogue management moved to /api/v1/admin/{collection} (API_SPECIFICATION 2.2)
    assert http_client.post("/api/v1/admin/categories", headers=cust_headers, json={"name": "Cam"}).status_code == 403

    assert http_client.get("/api/v1/admin/orders", headers=admin_headers).status_code == 200


def test_profile_and_address_crud(http_client: httpx.Client, customer_factory) -> None:
    _, headers = customer_factory()

    me = http_client.get("/api/v1/users/me", headers=headers)
    assert me.status_code == 200

    upd = http_client.put(
        "/api/v1/users/me",
        headers=headers,
        json={"full_name": "Khach Cap Nhat", "phone": "0988776655"},
    )
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Khach Cap Nhat"

    created = http_client.post(
        "/api/v1/users/me/addresses",
        headers=headers,
        json={
            "recipient_name": "Tran Minh",
            "recipient_phone": "0988776655",
            "province": "Hà Nội",
            "district": "Quận Cầu Giấy",      # P6-02: ignored (two-level address, BR-AUTH-12)
            "ward": "Phường Dịch Vọng",
            "street_address": "100 Xuân Thủy",
            "is_default": True,
        },
    )
    assert created.status_code == 201
    addr_id = created.json()["id"]
    assert created.json()["is_default"] is True
    assert created.json()["province"] == "Thành phố Hà Nội"     # canonical name of the 34 units (BR-AUTH-12)

    listed = http_client.get("/api/v1/users/me/addresses", headers=headers)
    assert listed.status_code == 200
    assert any(a["id"] == addr_id for a in listed.json())

    deleted = http_client.delete(f"/api/v1/users/me/addresses/{addr_id}", headers=headers)
    assert deleted.status_code == 204                 # P6-02: API_SPECIFICATION 2.1 DELETE address -> 204 (baseline: 200)
