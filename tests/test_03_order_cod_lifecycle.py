"""COD checkout and the asynchronous Shipping lifecycle (UC09/UC10/UC22)."""
import httpx

from tests.p604.conftest import wait_until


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

    def shipment_created():
        response = http_client.get(f"/api/v1/shipments/by-order/{order_id}", headers=cust_headers)
        return response if response.status_code != 404 else None

    ship_res = wait_until(shipment_created)
    assert ship_res is not None, "CREATE_SHIPMENT not consumed"
    assert ship_res.status_code == 200
    shipment = ship_res.json()
    assert shipment["status"] == "READY_TO_SHIP"
    started = http_client.post(f"/api/v1/admin/orders/{order_id}/start-processing", headers=admin_headers)
    assert started.status_code == 200, started.text
    ship_path = f"/api/v1/admin/shipments/{shipment['id']}"
    handed_over = http_client.post(ship_path + "/handover", headers=admin_headers)
    assert handed_over.status_code == 200, handed_over.text
    for ship_status in ("IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"):
        upd = http_client.post(ship_path + "/events", headers=admin_headers,
                                json={"status": ship_status, "location": "Kho TP.HCM"})
        assert upd.status_code == 200, upd.text
    final = http_client.get(f"/api/v1/orders/{order_id}", headers=cust_headers).json()["order"]
    assert final["status"] == "DELIVERED"
    assert final["payment_status"] == "PAID"
