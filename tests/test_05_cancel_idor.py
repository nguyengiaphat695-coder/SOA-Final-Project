import uuid
import httpx


def test_customer_cancel_cod_confirmed_releases_stock(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=6)
    _, cust_a = customer_factory()

    http_client.post("/api/v1/cart/items", headers=cust_a, json={"book_id": book["id"], "quantity": 2})
    created = http_client.post(
        "/api/v1/orders",
        headers={**cust_a, "Idempotency-Key": f"cancel-{uuid.uuid4().hex}"},
        json={"shipping_address": shipping_address_hcm, "payment_method": "COD"},
    )
    assert created.status_code == 201
    order = created.json()
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["stock_quantity"] == 4

    cancelled = http_client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        headers=cust_a,
        json={"reason": "Khach doi y khong muon mua nua"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["payment_status"] == "CANCELLED"

    assert http_client.get(f"/api/v1/books/{book['id']}").json()["stock_quantity"] == 6
    assert http_client.get(f"/api/v1/shipments/order/{order['id']}", headers=cust_a).json()["status"] == "CANCELLED"
    assert http_client.get(f"/api/v1/payments/order/{order['id']}", headers=cust_a).json()["status"] == "CANCELLED"


def test_customer_cannot_cancel_paid_vnpay_and_idor_blocked(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    vnpay_order_factory,
    vnpay_callback_builder,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=6)
    _, cust_a = customer_factory()
    _, cust_b = customer_factory()

    order = vnpay_order_factory(cust_a, book["id"], 1, shipping_address_hcm)
    ok_params = vnpay_callback_builder(order["payment_url"], "00", "00")
    assert http_client.get("/api/v1/payments/vnpay/return", params=ok_params).status_code == 200

    deny_paid_cancel = http_client.post(
        f"/api/v1/orders/{order['id']}/cancel",
        headers=cust_a,
        json={"reason": "Thu huy don VNPay da thanh toan"},
    )
    assert deny_paid_cancel.status_code == 409
    assert deny_paid_cancel.json()["error"]["code"] == "CANNOT_CANCEL_PAID_VNPAY"

    assert http_client.get(f"/api/v1/orders/{order['id']}", headers=cust_b).status_code == 403
    assert (
        http_client.post(
            f"/api/v1/orders/{order['id']}/cancel",
            headers=cust_b,
            json={"reason": "IDOR cancel attempt"},
        ).status_code
        == 403
    )
    assert http_client.get(f"/api/v1/shipments/order/{order['id']}", headers=cust_b).status_code == 403
    assert http_client.get(f"/api/v1/payments/order/{order['id']}", headers=cust_b).status_code == 403
