import uuid
import httpx

# P6-03: rewritten against API_SPECIFICATION 2.2 (the baseline used page_size/category_id/min_price, POST /api/v1/books
# with a free-text author and stock, and PATCH /books/{id}/inventory without document or reason code — all replaced by
# approved rules BR-CAT-02/05/15, BR-INV-03/04/05). The old evidence is kept in the P6-03 report.


def test_public_catalog_list_search_and_filters(http_client: httpx.Client) -> None:
    cats = http_client.get("/api/v1/categories")
    pubs = http_client.get("/api/v1/publishers")
    assert cats.status_code == 200 and len(cats.json()) >= 5
    assert pubs.status_code == 200 and len(pubs.json()) >= 5

    all_books = http_client.get("/api/v1/books", params={"page": 1, "size": 20})
    assert all_books.status_code == 200
    body = all_books.json()
    assert body["total"] >= 20
    sample = body["items"][0]

    search_res = http_client.get("/api/v1/books", params={"q": sample["isbn13"]})
    assert search_res.status_code == 200
    assert any(b["id"] == sample["id"] for b in search_res.json()["items"])

    filter_res = http_client.get(
        "/api/v1/books",
        params={
            "category": sample["category"]["id"],
            "publisher": sample["publisher"]["id"],
            "price_min": 1000,
            "price_max": 2000000,
            "sort": "price_asc",
        },
    )
    assert filter_res.status_code == 200
    prices = [b["sale_price"] for b in filter_res.json()["items"]]
    assert prices == sorted(prices)


def test_admin_create_book_and_inventory_movements(http_client: httpx.Client, admin_headers: dict[str, str], book_factory) -> None:
    book = book_factory(stock_quantity=15)
    detail = http_client.get(f"/api/v1/books/{book['id']}").json()
    assert detail["available"] == 15

    inc = http_client.post("/api/v1/admin/inventory/receipts", headers=admin_headers,
                           json={"book_id": book["id"], "quantity": 5, "document_no": f"PN-{uuid.uuid4().hex[:6]}"})
    assert inc.status_code == 201 and inc.json()["available_after"] == 20

    take = http_client.post("/api/v1/admin/inventory/stocktakes", headers=admin_headers,
                            json={"book_id": book["id"], "counted_on_hand": 12, "note": "Kiem ke cuoi ngay"})
    assert take.status_code == 201 and take.json()["difference"] == -8 and take.json()["available_after"] == 12
