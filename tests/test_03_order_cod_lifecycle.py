"""COD order (UC09/UC10/UC12). P6-04 delivers the order up to CONFIRMED; the shipment lifecycle is P6-06.

Baseline (evidence: P6-04 report §12): one test posted a free-form shipping_address and expected a tracking_code and the
whole delivery chain synchronously. P6-04 takes address_id + what the customer saw (BR-CHK-02), and the shipment is
created by the Shipping consumer of CREATE_SHIPMENT (P6-06), so that part is xfail(strict) until P6-06.
"""
import httpx
import pytest


def test_cart_shipping_quote_and_cod_order_confirmed(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    place_order,
) -> None:
    book = book_factory(stock_quantity=10, original_price=130000, sale_price=100000)
    user, cust_headers = customer_factory()

    add_res = http_client.post("/api/v1/cart/items", headers=cust_headers, json={"book_id": book["id"], "quantity": 2})
    assert add_res.status_code == 200
    assert add_res.json()["subtotal"] == 200000

    # S3 display estimate (P6-04: GET /api/v1/shipping/quote replaces the baseline POST /shipping/calculate)
    ship_quote = http_client.get("/api/v1/shipping/quote",
                                 params={"province": "Thành phố Hồ Chí Minh", "item_count": 2, "subtotal_after_discount": 200000})
    assert ship_quote.status_code == 200
    assert ship_quote.json()["fee"] == 18000
    assert ship_quote.json()["free_shipping"] is False

    order_res, preview = place_order(cust_headers, user["address_id"], "COD")
    assert order_res.status_code == 201, order_res.text
    order = order_res.json()
    assert order["status"] == "CONFIRMED"
    assert order["payment_method"] == "COD"
    assert order["payment_status"] == "UNPAID"
    assert order["subtotal"] == 200000
    assert order["shipping_fee"] == 18000
    assert order["total"] == 218000 == preview["total"]

    cart_after = http_client.get("/api/v1/cart", headers=cust_headers)
    assert cart_after.status_code == 200
    assert cart_after.json()["total_items"] == 0
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 8

    detail = http_client.get(f"/api/v1/orders/{order['order_id']}", headers=cust_headers)
    assert detail.status_code == 200
    d = detail.json()
    assert d["order"]["total_amount"] == 218000
    assert [(h["from_status"], h["to_status"]) for h in d["history"]] == [(None, "CREATING"), ("CREATING", "CONFIRMED")]
    assert d["items"][0]["isbn_snapshot"] == book["isbn13"] and d["items"][0]["unit_price"] == 100000


@pytest.mark.xfail(strict=True, reason="P6-06: Shipping consumes CREATE_SHIPMENT and drives the delivery lifecycle")
def test_cod_delivery_lifecycle_after_shipping(
    http_client: httpx.Client,
    admin_headers: dict[str, str],
    customer_factory,
    book_factory,
    place_order,
) -> None:
    book = book_factory(stock_quantity=10)
    user, cust_headers = customer_factory()
    http_client.post("/api/v1/cart/items", headers=cust_headers, json={"book_id": book["id"], "quantity": 1})
    order_res, _ = place_order(cust_headers, user["address_id"], "COD")
    assert order_res.status_code == 201
    order_id = order_res.json()["order_id"]

    ship_res = http_client.get(f"/api/v1/shipments/order/{order_id}", headers=cust_headers)
    assert ship_res.status_code == 200
    shipment = ship_res.json()
    assert shipment["status"] == "READY_TO_SHIP"
    for ship_status in ("PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"):
        upd = http_client.patch(f"/api/v1/shipments/admin/{shipment['id']}/status", headers=admin_headers,
                                json={"status": ship_status, "location": "Kho TP.HCM", "description": ship_status})
        assert upd.status_code == 200
    final = http_client.get(f"/api/v1/orders/{order_id}", headers=cust_headers).json()["order"]
    assert final["status"] == "DELIVERED"
    assert final["payment_status"] == "PAID"
