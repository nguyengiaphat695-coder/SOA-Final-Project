import httpx
import pytest

# P6-04: checkout creates the VNPay order (PENDING_PAYMENT, 30-minute deadline) but the payment link, return URL and IPN
# belong to Payment S4/S5 in P6-05 ("Không triển khai toàn bộ VNPay trước P6-05"). strict=True: these tests must be
# re-enabled, not silently pass, once P6-05 lands.
pytestmark = pytest.mark.xfail(strict=True, reason="P6-05: VNPay payment link / return / IPN not implemented yet")


def test_vnpay_invalid_signature_rejected(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    vnpay_order_factory,
    vnpay_callback_builder,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=6)
    cust = customer_factory()
    _, cust_headers = cust
    order = vnpay_order_factory(cust, book["id"], 1)

    bad_params = vnpay_callback_builder(order["payment_url"], "00", "00")
    bad_params["vnp_SecureHash"] = "0" * 128

    ret_res = http_client.get("/api/v1/payments/vnpay/return", params=bad_params)
    assert ret_res.status_code == 400
    assert ret_res.json()["error"]["code"] == "INVALID_SIGNATURE"

    ipn_res = http_client.get("/api/v1/payments/vnpay/ipn", params=bad_params)
    assert ipn_res.status_code == 200
    assert ipn_res.json()["RspCode"] == "97"

    ord_check = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust_headers).json()
    assert ord_check["status"] == "PENDING_PAYMENT"


def test_vnpay_ipn_success_creates_shipment_and_is_idempotent(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    vnpay_order_factory,
    vnpay_callback_builder,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=6)
    cust = customer_factory()
    _, cust_headers = cust
    order = vnpay_order_factory(cust, book["id"], 1)

    ok_params = vnpay_callback_builder(order["payment_url"], "00", "00")

    ipn_first = http_client.get("/api/v1/payments/vnpay/ipn", params=ok_params)
    assert ipn_first.status_code == 200
    assert ipn_first.json()["RspCode"] == "00"

    ord_after = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust_headers).json()
    assert ord_after["status"] == "CONFIRMED"
    assert ord_after["payment_status"] == "PAID"

    ship_after = http_client.get(f"/api/v1/shipments/order/{order['id']}", headers=cust_headers)
    assert ship_after.status_code == 200
    assert ship_after.json()["status"] == "READY_TO_SHIP"

    ipn_dup = http_client.get("/api/v1/payments/vnpay/ipn", params=ok_params)
    assert ipn_dup.status_code == 200
    assert ipn_dup.json()["RspCode"] == "02"

    ret_after = http_client.get("/api/v1/payments/vnpay/return", params=ok_params)
    assert ret_after.status_code == 200
    assert ret_after.json()["status"] == "PAID"


def test_vnpay_return_url_success_confirms_order(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    vnpay_order_factory,
    vnpay_callback_builder,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=6)
    cust = customer_factory()
    _, cust_headers = cust
    order = vnpay_order_factory(cust, book["id"], 1)

    ok_params = vnpay_callback_builder(order["payment_url"], "00", "00")
    ret_res = http_client.get("/api/v1/payments/vnpay/return", params=ok_params)
    assert ret_res.status_code == 200
    assert ret_res.json()["status"] == "PAID"

    ord_after = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust_headers).json()
    assert ord_after["status"] == "CONFIRMED"
    assert ord_after["payment_status"] == "PAID"

    ship_after = http_client.get(f"/api/v1/shipments/order/{order['id']}", headers=cust_headers)
    assert ship_after.status_code == 200
    assert ship_after.json()["status"] == "READY_TO_SHIP"


def test_vnpay_failed_callback_cancels_order_and_releases_stock(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    vnpay_order_factory,
    vnpay_callback_builder,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=5)
    cust = customer_factory()
    _, cust_headers = cust
    order = vnpay_order_factory(cust, book["id"], 2)

    book_mid = http_client.get(f"/api/v1/books/{book['id']}").json()
    assert book_mid["available"] == 3

    fail_params = vnpay_callback_builder(order["payment_url"], "24", "02")
    ipn_fail = http_client.get("/api/v1/payments/vnpay/ipn", params=fail_params)
    assert ipn_fail.status_code == 200
    assert ipn_fail.json()["RspCode"] == "00"

    ord_final = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust_headers).json()
    assert ord_final["status"] == "CANCELLED"
    assert ord_final["payment_status"] == "FAILED"

    book_final = http_client.get(f"/api/v1/books/{book['id']}").json()
    assert book_final["available"] == 5
