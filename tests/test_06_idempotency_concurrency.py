"""Idempotency (BR-CHK-04) and last-copy concurrency (INV-I-01).

Baseline expectations replaced in P6-04 (evidence: P6-04 report §12): the request body is address_id + seen (BR-CHK-02);
a replay returns the stored result itself — the original 201 and body (BR-CHK-04 "trả lại kết quả cũ"), the baseline
expected 200; the response field is order_id.
"""
from concurrent.futures import ThreadPoolExecutor
import threading
import uuid

import httpx


def test_order_idempotency_replay_and_conflict(
    http_client: httpx.Client,
    customer_factory,
    book_factory,
    place_order,
) -> None:
    book = book_factory(stock_quantity=5)
    user, cust_headers = customer_factory()
    idem_key = f"idem-{uuid.uuid4().hex}"
    http_client.post("/api/v1/cart/items", headers=cust_headers, json={"book_id": book["id"], "quantity": 2})

    first, preview = place_order(cust_headers, user["address_id"], "COD", idempotency_key=idem_key)
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 3

    body = {"address_id": user["address_id"], "address_version": preview["address_version"], "payment_method": "COD",
            "voucher_code": None,
            "seen": {"lines": [{"book_id": x["book_id"], "quantity": x["quantity"], "unit_price": x["unit_price"]} for x in preview["lines"]],
                     "discount": preview["discount"], "shipping_fee": preview["shipping_fee"]}}
    replay = http_client.post("/api/v1/orders", headers={**cust_headers, "Idempotency-Key": idem_key}, json=body)
    assert replay.status_code == 201
    assert replay.json() == first_body
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 3

    conflict = http_client.post("/api/v1/orders", headers={**cust_headers, "Idempotency-Key": idem_key},
                                json={**body, "payment_method": "VNPAY"})
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_concurrent_last_stock_checkout_prevents_oversell(
    gateway_url: str,
    http_client: httpx.Client,
    customer_factory,
    book_factory,
) -> None:
    book = book_factory(stock_quantity=1)
    workers = 6
    buyers: list[tuple[dict, dict[str, str], dict]] = []
    for _ in range(workers):
        user, headers = customer_factory()
        assert http_client.post("/api/v1/cart/items", headers=headers, json={"book_id": book["id"], "quantity": 1}).status_code == 200
        pv = http_client.post("/api/v1/checkout/preview", headers=headers, json={"address_id": user["address_id"]}).json()
        buyers.append((user, headers, pv))

    barrier = threading.Barrier(workers)

    def _submit(buyer) -> tuple[int, dict]:
        user, headers, pv = buyer
        body = {"address_id": user["address_id"], "address_version": pv["address_version"], "payment_method": "COD",
                "seen": {"lines": [{"book_id": x["book_id"], "quantity": x["quantity"], "unit_price": x["unit_price"]} for x in pv["lines"]],
                         "discount": pv["discount"], "shipping_fee": pv["shipping_fee"]}}
        with httpx.Client(base_url=gateway_url, timeout=60.0) as local_client:
            barrier.wait(timeout=10.0)
            res = local_client.post("/api/v1/orders", headers={**headers, "Idempotency-Key": f"race-{uuid.uuid4().hex}"}, json=body)
            try:
                return res.status_code, res.json()
            except Exception:
                return res.status_code, {}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_submit, buyers))

    statuses = [s for s, _ in results]
    assert statuses.count(201) == 1, f"Ky vong dung 1 don thanh cong, nhan duoc: {results}"
    losers = [b for s, b in results if s != 201]
    assert all(s == 409 for s in statuses if s != 201), results
    # a loser is refused either at step 0 (Catalog lookup already shows 0 left -> CART_NOT_READY, nothing created) or at
    # the reserve step (S2 -> INSUFFICIENT_STOCK, order FAILED + release tombstone); both leave stock untouched
    assert {b["error"]["code"] for b in losers} <= {"INSUFFICIENT_STOCK", "CART_NOT_READY"}, results
    assert http_client.get(f"/api/v1/books/{book['id']}").json()["available"] == 0
