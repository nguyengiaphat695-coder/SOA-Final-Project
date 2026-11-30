from concurrent.futures import ThreadPoolExecutor
import threading
import uuid
import httpx


def test_order_idempotency_replay_and_conflict(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=5)
    _, cust_headers = customer_factory()
    idem_key = f"idem-{uuid.uuid4().hex}"

    http_client.post("/api/v1/cart/items", headers=cust_headers, json={"book_id": book["id"], "quantity": 2})

    first = http_client.post(
        "/api/v1/orders",
        headers={**cust_headers, "Idempotency-Key": idem_key},
        json={"shipping_address": shipping_address_hcm, "payment_method": "COD"},
    )
    assert first.status_code == 201
    first_body = first.json()
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["stock_quantity"] == 3

    replay = http_client.post(
        "/api/v1/orders",
        headers={**cust_headers, "Idempotency-Key": idem_key},
        json={"shipping_address": shipping_address_hcm, "payment_method": "COD"},
    )
    assert replay.status_code == 200
    assert replay.json()["id"] == first_body["id"]
    assert replay.json()["order_code"] == first_body["order_code"]
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["stock_quantity"] == 3

    conflict = http_client.post(
        "/api/v1/orders",
        headers={**cust_headers, "Idempotency-Key": idem_key},
        json={"shipping_address": shipping_address_hcm, "payment_method": "VNPAY"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_concurrent_last_stock_checkout_prevents_oversell(
    gateway_url: str,
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    shipping_address_hcm: dict[str, str],
) -> None:
    book = book_factory(stock_quantity=1)
    workers = 6
    buyer_headers: list[dict[str, str]] = []
    for _ in range(workers):
        _, headers = customer_factory()
        add_res = http_client.post(
            "/api/v1/cart/items",
            headers=headers,
            json={"book_id": book["id"], "quantity": 1},
        )
        assert add_res.status_code == 200
        buyer_headers.append(headers)

    barrier = threading.Barrier(workers)

    def _submit(headers: dict[str, str]) -> tuple[int, dict]:
        with httpx.Client(base_url=gateway_url, timeout=15.0) as local_client:
            barrier.wait(timeout=10.0)
            res = local_client.post(
                "/api/v1/orders",
                headers={**headers, "Idempotency-Key": f"race-{uuid.uuid4().hex}"},
                json={"shipping_address": shipping_address_hcm, "payment_method": "COD"},
            )
            try:
                body = res.json()
            except Exception:
                body = {}
            return res.status_code, body

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_submit, buyer_headers))

    statuses = [s for s, _ in results]
    success_count = sum(1 for s in statuses if s == 201)
    conflict_count = sum(1 for s in statuses if s == 409)

    assert success_count == 1, f"Ky vong dung 1 don thanh cong, nhan duoc: {results}"
    assert conflict_count == workers - 1, f"Cac don con lai phai tra ve 409, nhan duoc: {results}"

    final_book = http_client.get(f"/api/v1/books/{book['id']}").json()
    assert final_book["stock_quantity"] == 0
