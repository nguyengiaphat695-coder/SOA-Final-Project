"""Cancellation (UC14) and order ownership.

Baseline expectations replaced in P6-04 (evidence: P6-04 report §12):
- cancel body {reason} -> {reason_code, note} (API_SPECIFICATION 2.3); COD payment_status CANCELLED -> VOID (BR-CAN);
- stock comes back through the outbox (RELEASE_RESERVATION), not inside the request, so the test waits for it;
- Payment processes COD cancellation. Shipping commands dispatch in integrated QA and stay queued in transition mode.
- A paid VNPay order cancelled before packing produces one refund request.
"""
import time
import uuid

import httpx
from tests.conftest import get_config
from tests.p604.conftest import wait_until


def _wait_available(http_client: httpx.Client, book_id: str, expected: int, timeout: float = 20.0) -> int:
    value = None
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = http_client.get(f"/api/v1/books/{book_id}").json()["available"]
        if value == expected:
            return value
        time.sleep(0.3)
    return value


def test_customer_cancel_cod_confirmed_releases_stock(
    http_client: httpx.Client,
    admin_headers: dict[str, str],
    customer_factory,
    book_factory,
    place_order,
) -> None:
    book = book_factory(stock_quantity=6)
    user, cust_a = customer_factory()

    http_client.post("/api/v1/cart/items", headers=cust_a, json={"book_id": book["id"], "quantity": 2})
    created, _ = place_order(cust_a, user["address_id"], "COD")
    assert created.status_code == 201, created.text
    order_id = created.json()["order_id"]
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 4

    cancelled = http_client.post(f"/api/v1/orders/{order_id}/cancel", headers=cust_a,
                                 json={"reason_code": "CHANGED_MIND", "note": "Khach doi y khong muon mua nua"})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["payment_status"] == "VOID"

    assert _wait_available(http_client, book["id"], 6) == 6
    again = http_client.post(f"/api/v1/orders/{order_id}/cancel", headers=cust_a, json={"reason_code": "CHANGED_MIND"})
    assert again.status_code == 409 and again.json()["error"]["code"] == "ALREADY_CANCELLED"

    outbox = http_client.get(f"/api/v1/admin/orders/{order_id}", headers=admin_headers).json()["outbox"]
    kinds = [(e["event_type"], e["destination"]) for e in outbox]
    assert kinds == [("CREATE_COD", "payment"), ("CREATE_SHIPMENT", "shipping"), ("ORDER_PLACED", "notification"),
                     ("RELEASE_RESERVATION", "catalog"), ("CANCEL_SHIPMENT", "shipping"), ("CANCEL_COD", "payment"),
                     ("ORDER_CANCELLED", "notification")]
    def cancelled_queue():
        result = http_client.get(f"/api/v1/admin/orders/{order_id}", headers=admin_headers).json()["outbox"]
        by_type = {e["event_type"]: e for e in result}
        return by_type if by_type["CANCEL_COD"]["status"] == "DISPATCHED" else None
    by_type = wait_until(cancelled_queue)
    assert by_type and by_type["CREATE_COD"]["status"] == "DISPATCHED"
    assert by_type["RELEASE_RESERVATION"]["status"] == "DISPATCHED"
    shipping_commands = [by_type[kind] for kind in ("CREATE_SHIPMENT", "CANCEL_SHIPMENT")]
    if get_config("TEST_STACK_PREFIX", "") == "bs3p-p610-qa":
        assert all(event["status"] == "DISPATCHED" for event in shipping_commands)
        shipment = http_client.get(f"/api/v1/shipments/by-order/{order_id}", headers=cust_a)
        assert shipment.status_code == 200 and shipment.json()["status"] == "CANCELLED"
    else:
        assert all(event["status"] == "PENDING" and event["last_error"].startswith("AWAITING_CONSUMER")
                   for event in shipping_commands)


def test_order_ownership_idor_blocked(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    place_order,
) -> None:
    book = book_factory(stock_quantity=6)
    user_a, cust_a = customer_factory()
    _, cust_b = customer_factory()
    http_client.post("/api/v1/cart/items", headers=cust_a, json={"book_id": book["id"], "quantity": 1})
    created, _ = place_order(cust_a, user_a["address_id"], "COD")
    assert created.status_code == 201
    order_id = created.json()["order_id"]

    missing_id = uuid.uuid4()
    for method, suffix, options in [("GET", "", {}), ("POST", "/cancel", {"json": {"reason_code": "OTHER"}})]:
        private = http_client.request(method, f"/api/v1/orders/{order_id}{suffix}", headers=cust_b, **options)
        missing = http_client.request(method, f"/api/v1/orders/{missing_id}{suffix}", headers=cust_b, **options)
        assert private.status_code == missing.status_code == 404
        assert private.json()["error"] == missing.json()["error"]
        assert private.json()["error"]["code"] == "ORDER_NOT_FOUND"
    assert all(o["id"] != order_id for o in http_client.get("/api/v1/orders", headers=cust_b).json()["items"])
    assert http_client.get(f"/api/v1/orders/{order_id}", headers=cust_a).json()["order"]["status"] == "CONFIRMED"


def test_customer_can_cancel_paid_vnpay_before_packing(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    vnpay_order_factory,
    vnpay_callback_builder,
    admin_headers,
) -> None:
    book = book_factory(stock_quantity=6)
    cust = customer_factory()
    for should_cancel in (True, False):
        order = vnpay_order_factory(cust, book["id"], 1)
        oid = order["id"]
        params = vnpay_callback_builder(order["payment_url"], "00", "00")
        assert http_client.get("/api/v1/payments/vnpay/ipn", params=params).json()["RspCode"] == "00"
        def detail():
            return http_client.get(f"/api/v1/orders/{oid}", headers=cust[1]).json()
        assert wait_until(lambda: detail()["order"]["payment_status"] == "PAID")
        if not should_cancel:
            assert http_client.post(f"/api/v1/admin/orders/{oid}/start-processing", headers=admin_headers).status_code == 200
        result = http_client.post(f"/api/v1/orders/{oid}/cancel", headers=cust[1], json={"reason_code": "CHANGED_MIND"})
        assert result.status_code == (200 if should_cancel else 409)
        data = detail()
        if should_cancel:
            assert (data["order"]["status"], data["order"]["payment_status"]) == ("CANCELLED", "REFUND_PENDING")
            assert len(data["refund_requests"]) == 1
            assert data["refund_requests"][0]["amount"] == order["total"]
            assert _wait_available(http_client, book["id"], 6) == 6
        else:
            assert data["order"]["status"] == "PROCESSING" and data["refund_requests"] == []
            assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 5
