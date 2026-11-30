import uuid
import httpx


def test_public_catalog_list_search_and_filters(http_client: httpx.Client) -> None:
    cats = http_client.get("/api/v1/categories")
    pubs = http_client.get("/api/v1/publishers")
    assert cats.status_code == 200 and len(cats.json()) >= 5
    assert pubs.status_code == 200 and len(pubs.json()) >= 5

    all_books = http_client.get("/api/v1/books", params={"page": 1, "page_size": 20})
    assert all_books.status_code == 200
    body = all_books.json()
    assert body["total"] >= 60
    sample = body["items"][0]

    search_res = http_client.get("/api/v1/books", params={"q": sample["isbn"]})
    assert search_res.status_code == 200
    assert any(b["id"] == sample["id"] for b in search_res.json()["items"])

    filter_res = http_client.get(
        "/api/v1/books",
        params={
            "category_id": sample["category_id"],
            "publisher_id": sample["publisher_id"],
            "min_price": 1000,
            "max_price": 2000000,
            "sort": "price_asc",
        },
    )
    assert filter_res.status_code == 200
    prices = [b["sale_price"] for b in filter_res.json()["items"]]
    assert prices == sorted(prices)


def test_admin_create_book_and_adjust_inventory(http_client: httpx.Client, admin_headers: dict[str, str], catalog_refs: tuple[str, str]) -> None:
    cat_id, pub_id = catalog_refs
    tag = uuid.uuid4().hex[:6].upper()
    isbn = f"978604{uuid.uuid4().int % 10000000:07d}"

    created = http_client.post(
        "/api/v1/books",
        headers=admin_headers,
        json={
            "isbn": isbn,
            "title": f"Kien Truc Microservices {tag}",
            "author": "TS. Pham Huynh",
            "category_id": cat_id,
            "publisher_id": pub_id,
            "publish_year": 2026,
            "pages": 320,
            "weight_grams": 450,
            "original_price": 250000,
            "sale_price": 199000,
            "stock_quantity": 15,
            "cover_url": "/assets/covers/clean-code.svg",
            "description": "Tai lieu thiet ke he thong phan tan",
            "is_featured": True,
        },
    )
    assert created.status_code == 201
    book = created.json()
    assert book["stock_quantity"] == 15

    inc = http_client.patch(
        f"/api/v1/books/{book['id']}/inventory",
        headers=admin_headers,
        json={"delta": 5, "reason": "NHAP_KHO_BO_SUNG"},
    )
    assert inc.status_code == 200
    assert inc.json()["stock_quantity"] == 20

    exact = http_client.patch(
        f"/api/v1/books/{book['id']}/inventory",
        headers=admin_headers,
        json={"stock_quantity": 12, "reason": "KIEM_KE"},
    )
    assert exact.status_code == 200
    assert exact.json()["stock_quantity"] == 12
