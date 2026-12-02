"""P6-05 IPN and Return contract through Gateway and the Shipping consumer."""
from urllib.parse import urlsplit

import pytest

from tests.p604.conftest import wait_until
from tests.conftest import get_config


def test_vnpay_invalid_signature_rejected(http_client, customer_factory, book_factory, vnpay_order_factory,
                                          vnpay_callback_builder):
    book, cust = book_factory(stock_quantity=6), customer_factory()
    order = vnpay_order_factory(cust, book["id"], 1)
    bad = vnpay_callback_builder(order["payment_url"], "00", "00")
    bad["vnp_SecureHash"] = "0" * 128
    ret = http_client.get("/api/v1/payments/vnpay/return", params=bad)
    assert ret.status_code == 400 and ret.json()["error"]["code"] == "INVALID_SIGNATURE"
    ipn = http_client.get("/api/v1/payments/vnpay/ipn", params=bad)
    assert ipn.status_code == 200 and ipn.json()["RspCode"] == "97"
    detail = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust[1]).json()["order"]
    assert (detail["status"], detail["payment_status"]) == ("PENDING_PAYMENT", "UNPAID")
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 5


@pytest.fixture
def paid_vnpay(http_client, customer_factory, book_factory, vnpay_order_factory, vnpay_callback_builder):
    cust = customer_factory()
    order = vnpay_order_factory(cust, book_factory(stock_quantity=6)["id"], 1)
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    first = http_client.get("/api/v1/payments/vnpay/ipn", params=params)
    assert first.status_code == 200 and first.json()["RspCode"] == "00"
    oid, headers = order["id"], cust[1]
    assert wait_until(lambda: http_client.get(f"/api/v1/orders/{oid}", headers=headers).json()["order"]["status"] == "CONFIRMED")
    return oid, headers, params


def test_vnpay_ipn_success_creates_shipment_command_and_is_idempotent(http_client, admin_headers, paid_vnpay):
    oid, headers, params = paid_vnpay
    for _ in range(9):
        dup = http_client.get("/api/v1/payments/vnpay/ipn", params=params)
        assert dup.status_code == 200 and dup.json()["RspCode"] == "02"
    read = http_client.get("/api/v1/payments/vnpay/return", params=params)
    assert read.status_code == 200 and read.json()["status"] == "PAID"
    order = http_client.get(f"/api/v1/orders/{oid}", headers=headers).json()["order"]
    assert order["status"] == "CONFIRMED" and order["payment_status"] == "PAID"
    outbox = http_client.get(f"/api/v1/admin/orders/{oid}", headers=admin_headers).json()["outbox"]
    assert [e["event_type"] for e in outbox] == ["ORDER_PLACED", "CREATE_SHIPMENT", "PAYMENT_CONFIRMED"]


def test_vnpay_shipping_consumer_creates_ready_to_ship(http_client, paid_vnpay):
    oid, headers, _ = paid_vnpay
    def shipment_created():
        response = http_client.get(f"/api/v1/shipments/by-order/{oid}", headers=headers)
        return response if response.status_code != 404 else None

    shipment = wait_until(shipment_created)
    assert shipment is not None, "CREATE_SHIPMENT not consumed"
    assert shipment.status_code == 200
    assert shipment.json()["status"] == "READY_TO_SHIP"


def test_vnpay_return_url_success_is_read_only(http_client, customer_factory, book_factory, vnpay_order_factory,
                                                vnpay_callback_builder, admin_headers):
    book, cust = book_factory(stock_quantity=6), customer_factory()
    order = vnpay_order_factory(cust, book["id"], 1)
    endpoint = urlsplit(order["payment_url"])._replace(query="", fragment="").geturl()
    assert endpoint == get_config("VNPAY_PAYMENT_URL", "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html")
    params = vnpay_callback_builder(order["payment_url"], "00", "00")
    ret = http_client.get("/api/v1/payments/vnpay/return", params=params)
    assert ret.status_code == 200 and ret.json()["status"] == "PENDING"
    after = http_client.get(f"/api/v1/admin/orders/{order['id']}", headers=admin_headers).json()
    assert (after["order"]["status"], after["order"]["payment_status"]) == ("PENDING_PAYMENT", "UNPAID")
    assert [r["event_type"] for r in after["outbox"]] == ["ORDER_PLACED"]
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 5


def test_vnpay_failed_callback_preserves_order_and_reservation(http_client, customer_factory, book_factory,
                                                               vnpay_order_factory, vnpay_callback_builder):
    book, cust = book_factory(stock_quantity=5), customer_factory()
    order = vnpay_order_factory(cust, book["id"], 2)
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 3
    params = vnpay_callback_builder(order["payment_url"], "24", "02")
    ipn = http_client.get("/api/v1/payments/vnpay/ipn", params=params)
    assert ipn.status_code == 200 and ipn.json()["RspCode"] == "00"
    detail = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust[1]).json()["order"]
    assert (detail["status"], detail["payment_status"]) == ("PENDING_PAYMENT", "UNPAID")
    paid = http_client.get(f"/api/v1/payments/orders/{order['id']}", headers=cust[1]).json()["attempts"]
    assert len(paid) == 1 and paid[0]["status"] == "FAILED"
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 3
