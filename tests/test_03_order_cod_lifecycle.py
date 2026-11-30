import uuid
import httpx


def test_cart_shipping_and_cod_full_delivery_lifecycle(
    http_client: httpx.Client,
    admin_headers: dict[str, str],
    customer_factory,
    book_factory,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=10, original_price=130000, sale_price=100000)
    _, cust_headers = customer_factory()

    add_res = http_client.post(
        "/api/v1/cart/items",
        headers=cust_headers,
        json={"book_id": book["id"], "quantity": 2},
    )
    assert add_res.status_code == 200
    assert add_res.json()["subtotal"] == 200000

    ship_quote = http_client.post(
        "/api/v1/shipping/calculate",
        json={"province": shipping_address_hcm["province"], "item_count": 2, "subtotal": 200000},
    )
    assert ship_quote.status_code == 200
    assert ship_quote.json()["shipping_fee"] == 18000
    assert ship_quote.json()["is_free_shipping"] is False

    order_res = http_client.post(
        "/api/v1/orders",
        headers={**cust_headers, "Idempotency-Key": f"cod-{uuid.uuid4().hex}"},
        json={"shipping_address": shipping_address_hcm, "payment_method": "COD"},
    )
    assert order_res.status_code == 201
    order = order_res.json()
    assert order["status"] == "CONFIRMED"
    assert order["payment_method"] == "COD"
    assert order["payment_status"] == "UNPAID"
    assert order["subtotal"] == 200000
    assert order["shipping_fee"] == 18000
    assert order["total_amount"] == 218000
    assert order["tracking_code"]

    cart_after = http_client.get("/api/v1/cart", headers=cust_headers)
    assert cart_after.status_code == 200
    assert cart_after.json()["total_items"] == 0

    book_after = http_client.get(f"/api/v1/books/{book['id']}")
    assert book_after.status_code == 200
    assert book_after.json()["stock_quantity"] == 8

    ship_res = http_client.get(f"/api/v1/shipments/order/{order['id']}", headers=cust_headers)
    assert ship_res.status_code == 200
    shipment = ship_res.json()
    assert shipment["status"] == "READY_TO_SHIP"

    transitions = [
        ("PICKED_UP", "PROCESSING"),
        ("IN_TRANSIT", "SHIPPING"),
        ("OUT_FOR_DELIVERY", "SHIPPING"),
        ("DELIVERED", "DELIVERED"),
    ]
    for ship_status, expected_order_status in transitions:
        upd = http_client.patch(
            f"/api/v1/shipments/admin/{shipment['id']}/status",
            headers=admin_headers,
            json={
                "status": ship_status,
                "location": "Kho Phan Loai TP.HCM",
                "description": f"Cap nhat chang {ship_status}",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["status"] == ship_status

        ord_check = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust_headers)
        assert ord_check.status_code == 200
        assert ord_check.json()["status"] == expected_order_status

    final_order = http_client.get(f"/api/v1/orders/{order['id']}", headers=cust_headers).json()
    assert final_order["status"] == "DELIVERED"
    assert final_order["payment_status"] == "PAID"

    final_payment = http_client.get(f"/api/v1/payments/order/{order['id']}", headers=cust_headers)
    assert final_payment.status_code == 200
    assert final_payment.json()["status"] == "PAID"
