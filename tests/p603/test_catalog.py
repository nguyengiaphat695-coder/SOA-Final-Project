"""UC07 / UC17 through the Gateway: ISBN, editions, names, authors, status, search/filter/sort, admin rights."""
import uuid

from .conftest import available, isbn13


def hyphenate(i: str) -> str:
    return f"{i[:3]}-{i[3]}-{i[4:8]}-{i[8:12]}-{i[12]}"


def test_isbn_normalised_checksum_and_unique(gw, make_book):
    """AC-CAT-01 + BR-CAT-02: hyphens removed, ISBN-10 converted to 978, wrong checksum 422, duplicates 409."""
    good = isbn13()
    book = make_book(isbn=hyphenate(good))
    assert book["isbn13"] == good
    bad = good[:-1] + str((int(good[-1]) + 1) % 10)
    r = make_book(isbn=bad, expect=422)
    assert r["error"]["code"] == "ISBN_INVALID"
    assert make_book(isbn="9781234567890", expect=422)["error"]["code"] == "ISBN_INVALID"
    dup = make_book(isbn=good, expect=409)
    assert dup["error"]["code"] == "ISBN_EXISTS"
    # ISBN-10 "0306406152" == ISBN-13 9780306406157: accepted once, the second form is a duplicate
    existing = gw.get("/api/v1/books", params={"q": "9780306406157"}).json()["total"]
    if existing == 0:
        b10 = make_book(isbn="0-306-40615-2")
        assert b10["isbn13"] == "9780306406157"
    assert make_book(isbn="9780306406157", expect=409)["error"]["code"] == "ISBN_EXISTS"


def test_two_editions_same_title(make_book):
    """AC-CAT-02: same title, different ISBN -> both created, distinct slugs (slug = name + ISBN-13)."""
    title = f"Ấn Bản Kiểm Thử {uuid.uuid4().hex[:4]}"
    a, b = make_book(title=title), make_book(title=title)
    assert a["slug"] != b["slug"] and a["slug"].endswith(a["isbn13"]) and b["slug"].endswith(b["isbn13"])


def test_category_publisher_names_unique_case_insensitive(gw, admin):
    tag = uuid.uuid4().hex[:6]
    assert gw.post("/api/v1/admin/categories", headers=admin, json={"name": f"Khoa Học {tag}"}).status_code == 201
    r = gw.post("/api/v1/admin/categories", headers=admin, json={"name": f"KHOA HỌC {tag.upper()}"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NAME_EXISTS"
    assert gw.post("/api/v1/admin/publishers", headers=admin, json={"name": f"NXB Mẫu {tag}"}).status_code == 201
    assert gw.post("/api/v1/admin/publishers", headers=admin, json={"name": f"nxb mẫu {tag}"}).status_code == 409


def test_same_name_authors_are_different_people(gw, make_author, make_book):
    name = f"Nguyễn Văn Trùng {uuid.uuid4().hex[:4]}"
    a1, a2 = make_author(name, "nhà văn"), make_author(name, "nhà nghiên cứu")
    assert a1 != a2
    b1, b2 = make_book(authors=[a1]), make_book(authors=[a2])
    d1 = gw.get(f"/api/v1/books/{b1['id']}").json()
    d2 = gw.get(f"/api/v1/books/{b2['id']}").json()
    assert d1["authors"][0]["id"] == a1 and d2["authors"][0]["id"] == a2
    ids = {b["id"] for b in gw.get("/api/v1/books", params={"q": name}).json()["items"]}
    assert {b1["id"], b2["id"]} <= ids


def test_authors_order_and_translators(gw, make_author, make_book):
    first, second, tr = make_author("Tác Giả Thứ Nhất"), make_author("Tác Giả Thứ Hai"), make_author("Người Dịch Kiểm Thử")
    book = make_book(authors=[second, first], translators=[tr])
    d = gw.get(f"/api/v1/books/{book['slug']}").json()
    assert [a["id"] for a in d["authors"]] == [second, first] and [t["id"] for t in d["translators"]] == [tr]
    for who in ("Tác Giả Thứ Nhất", "tac gia thu hai", "nguoi dich kiem thu"):       # each author; translator (extended)
        assert book["id"] in {b["id"] for b in gw.get("/api/v1/books", params={"q": who, "size": 50}).json()["items"]}


def test_delete_collections_only_when_unused(gw, admin, make_book, make_author):
    """AC-CAT-03."""
    cat = gw.post("/api/v1/admin/categories", headers=admin, json={"name": f"Tạm {uuid.uuid4().hex[:6]}"}).json()
    author = make_author("Tác Giả Đang Dùng")
    make_book(category=cat["id"], authors=[author])
    r = gw.delete(f"/api/v1/admin/categories/{cat['id']}", headers=admin)
    assert r.status_code == 409 and r.json()["error"]["code"] == "IN_USE"
    assert gw.delete(f"/api/v1/admin/authors/{author}", headers=admin).status_code == 409
    empty = gw.post("/api/v1/admin/categories", headers=admin, json={"name": f"Rỗng {uuid.uuid4().hex[:6]}"}).json()
    assert gw.delete(f"/api/v1/admin/categories/{empty['id']}", headers=admin).status_code == 204
    assert gw.delete(f"/api/v1/admin/books/{uuid.uuid4()}", headers=admin).status_code in (404, 405)   # no hard delete of books


def test_inactive_book_hidden_but_detail_kept(gw, admin, customer, make_book):
    """AC-CAT-04 (catalogue part + cart through the baseline Order service)."""
    title = f"Ngừng Bán {uuid.uuid4().hex[:6]}"
    book = make_book(title=title, stock=5)
    assert gw.patch(f"/api/v1/admin/books/{book['id']}/status", headers=admin, json={"is_active": False}).status_code == 200
    assert book["id"] not in {b["id"] for b in gw.get("/api/v1/books", params={"q": title}).json()["items"]}
    d = gw.get(f"/api/v1/books/{book['slug']}").json()
    assert d["book"]["is_active"] is False and d["book"]["status"] == "INACTIVE"
    cart = gw.post("/api/v1/cart/items", headers=customer, json={"book_id": book["id"], "quantity": 1})
    assert cart.status_code == 409
    admin_list = gw.get("/api/v1/admin/books", headers=admin, params={"q": title, "status": "inactive"}).json()
    assert [b["id"] for b in admin_list["items"]] == [book["id"]]
    assert gw.patch(f"/api/v1/admin/books/{book['id']}/status", headers=admin, json={"is_active": True}).status_code == 200
    assert book["id"] in {b["id"] for b in gw.get("/api/v1/books", params={"q": title}).json()["items"]}


def test_update_book_never_changes_stock(gw, admin, make_book, make_author):
    """BR-CAT-15: stock is not editable through the book form."""
    book = make_book(stock=7)
    d = gw.get(f"/api/v1/books/{book['id']}").json()
    body = {"isbn": book["isbn13"], "title": book["title"] + " (sửa)", "author_ids": [a["id"] for a in d["authors"]],
            "category_id": book["category"]["id"], "publisher_id": book["publisher"]["id"], "publish_year": 2024, "pages": 210,
            "weight_grams": 260, "original_price": 150000, "sale_price": 120000, "cover_url": book["cover_url"],
            "stock_quantity": 999, "available": 999}
    r = gw.put(f"/api/v1/admin/books/{book['id']}", headers=admin, json=body)
    assert r.status_code == 200 and r.json()["available"] == 7 and r.json()["book"]["sale_price"] == 120000


def test_admin_rights_enforced_in_backend(gw, customer):
    for method, path in (("GET", "/api/v1/admin/books"), ("POST", "/api/v1/admin/inventory/receipts"), ("GET", "/api/v1/admin/authors"),
                         ("GET", "/api/v1/admin/inventory/movements"), ("POST", "/api/v1/admin/categories")):
        assert gw.request(method, path, headers=customer, json={}).status_code == 403
        assert gw.request(method, path, json={}).status_code == 401


def test_search_basic_and_extended(gw, make_book, make_author, refs):
    """AC-SRC-01 / AC-SRC-03: name without accents, each author, ISBN with hyphens, publisher name (extended)."""
    a1, a2 = make_author("Lê Thị Đào"), make_author("Phạm Minh Khôi")
    book = make_book(title="Mắt Biếc Kiểm Thử " + refs["tag"], authors=[a1, a2])
    for q in ("mat biec kiem thu " + refs["tag"], "LÊ THỊ ĐÀO", "pham minh khoi", hyphenate(book["isbn13"]), "nha nam kiem thu " + refs["tag"]):
        items = gw.get("/api/v1/books", params={"q": q, "size": 50}).json()["items"]
        assert book["id"] in {b["id"] for b in items}, q
    seeded = gw.get("/api/v1/books", params={"q": "mat biec"}).json()["items"]
    assert any(b["isbn13"] == "9786041005143" for b in seeded)            # verified demo edition


def test_filters_sort_and_page_limit(gw, make_book, refs):
    """AC-SRC-04: category X, price 50k-150k, in stock, price ascending, 100 per page asked -> at most 50."""
    for price, stock in ((40000, 3), (60000, 2), (90000, 0), (120000, 5), (149000, 1), (200000, 4)):
        make_book(price=price, original=max(price, 210000), stock=stock)
    r = gw.get("/api/v1/books", params={"category": refs["category"], "price_min": 50000, "price_max": 150000, "in_stock": "true",
                                        "sort": "price_asc", "size": 100}).json()
    assert r["size"] == 50
    prices = [b["sale_price"] for b in r["items"]]
    assert prices == sorted(prices) and all(50000 <= p <= 150000 for p in prices)
    assert all(b["is_active"] and b["available"] > 0 and b["category"]["id"] == refs["category"] for b in r["items"])
    assert 90000 not in prices and {60000, 120000, 149000} <= set(prices)
    big = gw.get("/api/v1/books", params={"size": 100}).json()
    assert len(big["items"]) <= 50


def test_home_blocks(gw):
    h = gw.get("/api/v1/books/home").json()
    assert set(h) == {"new", "featured", "bestsellers"}
    assert all(b["is_featured"] for b in h["featured"]) and len(h["new"]) <= 12
    assert available(gw, h["featured"][0]["id"]) >= 0
