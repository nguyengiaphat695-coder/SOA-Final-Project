"""UC15/UC20 through Gateway, with real delivered orders and a disposable Catalog database."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
import pytest

from tests.conftest import get_config
from tests.p604.conftest import _db, docker, wait_healthy
from tests.p606.test_fulfillment import await_record, expect, get_shipment, prepare, shipping_event


@pytest.fixture(scope="module", autouse=True)
def isolated_stack():
    stack = get_config("TEST_STACK_PREFIX", "")
    assert stack.startswith("bs3p-p607-") or stack == "bs3p-p610-qa"
    assert get_config("SMTP_HOST", "") == "mailpit"
    assert get_config("VNPAY_HASH_SECRET", "").startswith("TESTONLY")


@pytest.fixture
def buy(http_client, admin_headers, customer_factory, place_order):
    def place(book, deliver=True):
        user, owner = customer_factory()
        expect(http_client.post("/api/v1/cart/items", headers=owner, json={"book_id": book["id"], "quantity": 1}))
        placed, _ = place_order(owner, user["address_id"], "COD")
        oid = expect(placed, 201)["order_id"]
        if deliver:
            shipment = await_record(lambda: get_shipment(http_client, oid, owner))
            prepare(http_client, admin_headers, oid, shipment)
            expect(shipping_event(http_client, admin_headers, shipment, "DELIVERED"))
        return user, owner, oid

    return place


def error(reply, status, code):
    assert expect(reply, status)["error"]["code"] == code


def stats(client, book):
    result = expect(client.get(f"/api/v1/books/{book['id']}"))
    return (result["rating_avg"], result["rating_count"])


def test_eligibility_owner_delivery_and_internal_auth(http_client, admin_headers, buy, book_factory, customer_factory):
    client = http_client
    book, other_book = book_factory(), book_factory()
    user, owner, oid = buy(book)
    pending, nondelivered, _ = buy(book, deliver=False)
    _, unverified = customer_factory(ready=False)
    url = f"/api/v1/books/{book['id']}/reviews"
    data = {"rating": 5}
    error(client.post(url, json=data), 401, "UNAUTHORIZED")
    error(client.post(url, headers=admin_headers, json=data), 403, "FORBIDDEN")
    error(client.post(url, headers=unverified, json=data), 403, "EMAIL_NOT_VERIFIED")
    error(client.post(url, headers=nondelivered, json=data), 403, "REVIEW_NOT_ELIGIBLE")
    error(client.post(f"/api/v1/books/{other_book['id']}/reviews", headers=owner, json=data), 403, "REVIEW_NOT_ELIGIBLE")
    _, stranger = customer_factory()
    error(client.post(url, headers=stranger, json=data), 403, "REVIEW_NOT_ELIGIBLE")
    # Additional IDs in the body cannot substitute for the signed customer or the requested book.
    expect(client.post(url, headers=stranger, json={**data, "user_id": user["id"], "order_id": oid}), 422)
    path = "/internal/orders/review-eligibility"
    config = {"X-Internal-Token": get_config("INTERNAL_SERVICE_TOKEN", ""), "X-Service-Name": "catalog-service"}
    query = {"user_id": user["id"], "book_id": book["id"]}
    assert client.get(path, headers=config, params=query).status_code == 403
    with httpx.Client(base_url=get_config("ORDER_INTERNAL_URL", "")) as direct:
        expect(direct.get(path, params=query), 403)
        expect(direct.get(path, headers={**config, "X-Service-Name": "payment-service"}, params=query), 403)
        assert expect(direct.get(path, headers=config, params=query)) == {"eligible": True, "order_id": oid}
        assert expect(direct.get(path, headers=config, params={**query, "user_id": pending["id"]})) == {"eligible": False}
    assert stats(client, book) == (None, 0)
    book_path, order_path = f"/api/v1/books/{book['id']}", f"/api/v1/orders/{oid}"
    available = expect(client.get(book_path))["available"]
    order_snapshot = expect(client.get(order_path, headers=owner))["order"]
    result = expect(client.post(url, headers=owner, json=data), 201)
    assert result["status"] == "VISIBLE"
    assert expect(client.get(book_path))["available"] == available
    assert expect(client.get(order_path, headers=owner))["order"] == order_snapshot
    assert _db("CATALOG_DB_NAME", "catalog_db").one(
        "SELECT order_id::text,user_id::text FROM reviews WHERE id=%(id)s", {"id": result["id"]}) == (oid, user["id"])


def test_validation_privacy_idor_and_inactive_book(http_client, admin_headers, buy, book_factory, customer_factory):
    client = http_client
    book = book_factory()
    user, owner, order_id = buy(book)
    _, stranger = customer_factory(ready=False)
    book_url = f"/api/v1/books/{book['id']}"
    url = book_url + "/reviews"
    expect(client.patch(f"/api/v1/admin/books/{book['id']}/status", headers=admin_headers, json={"is_active": False}))
    for invalid in [{"rating": n} for n in (0, 6, 2.5, True, "5")] + [{"rating": 4, "comment": "a" * 1001}]:
        expect(client.post(url, headers=owner, json=invalid), 422)
    marker = '<img src=x onerror="alert(1)">'
    comment = marker + "a" * (1000 - len(marker))
    result = expect(client.post(url, headers=owner, json={"rating": 4, "comment": comment}), 201)
    public = expect(client.get(url))["items"]
    assert len(public) == 1
    item = public[0]
    assert set(item) == {"reviewer_display_name", "rating", "comment", "created_at", "edited_at", "verified_purchase"}
    assert item["verified_purchase"] and item["comment"] == comment and item["rating"] == 4
    assert item["reviewer_display_name"] != user["full_name"] and "." in item["reviewer_display_name"]
    assert user["email"] not in str(public) and order_id not in str(public) and user["id"] not in str(public)
    private = f"/api/v1/reviews/{result['id']}"
    error(client.put(private, headers=stranger, json={"rating": 1}), 404, "REVIEW_NOT_FOUND")
    error(client.delete(private, headers=stranger), 404, "REVIEW_NOT_FOUND")
    assert expect(client.get(url + "/me", headers=stranger)) == {"review": None}
    assert expect(client.get(url + "/me", headers=owner))["review"]["id"] == result["id"]
    assert stats(client, book) == (4.0, 1)


def test_concurrent_duplicate_soft_delete_and_repost(http_client, book_factory, buy):
    client = http_client
    book = book_factory()
    _, owner, _ = buy(book)
    url = f"/api/v1/books/{book['id']}/reviews"
    barrier = Barrier(2)

    def post():
        barrier.wait(timeout=5)
        return client.post(url, headers=owner, json={"rating": 5})

    with ThreadPoolExecutor(max_workers=2) as pool:
        answers = [pool.submit(post) for _ in range(2)]
        first, second = sorted((a.result() for a in answers), key=lambda r: r.status_code)
    review = expect(first, 201)
    error(second, 409, "REVIEW_EXISTS")
    write = f"/api/v1/reviews/{review['id']}"
    edit = expect(client.put(write, headers=owner, json={"rating": 3, "comment": "Chỉnh sửa"}))
    assert edit["edited_at"] and edit["status"] == "VISIBLE"
    assert expect(client.get(url))["items"][0]["edited_at"]
    assert stats(client, book) == (3.0, 1)
    assert client.delete(write, headers=owner).status_code == 204
    assert expect(client.get(url))["items"] == []
    assert stats(client, book) == (None, 0)
    db = _db("CATALOG_DB_NAME", "catalog_db")
    assert db.one("SELECT status,deleted_at IS NOT NULL FROM reviews WHERE id=%(id)s", {"id": review["id"]}) == ("DELETED", True)
    error(client.put(write, headers=owner, json={"rating": 4}), 404, "REVIEW_NOT_FOUND")
    assert expect(client.post(url, headers=owner, json={"rating": 4}), 201)["id"] != review["id"]
    assert stats(client, book) == (4.0, 1)


def test_admin_moderation_counts_and_audit(http_client, admin_headers, book_factory, buy):
    client, admin = http_client, admin_headers
    book = book_factory()
    _, owner, _ = buy(book)
    _, second, _ = buy(book)
    url = f"/api/v1/books/{book['id']}/reviews"
    first = expect(client.post(url, headers=owner, json={"rating": 1}), 201)
    expect(client.post(url, headers=second, json={"rating": 5}), 201)
    assert stats(client, book) == (3.0, 2)
    private, moderate = f"/api/v1/reviews/{first['id']}", f"/api/v1/admin/reviews/{first['id']}"
    expect(client.get("/api/v1/admin/reviews", headers=owner), 403)
    expect(client.get(moderate + "/moderations", headers=owner), 403)
    expect(client.put(private, headers=admin, json={"rating": 2}), 403)
    expect(client.post(moderate + "/hide", headers=owner, json={"reason": "Test"}), 403)
    expect(client.post(moderate + "/hide", headers=admin, json={"reason": "   "}), 422)
    expect(client.post(moderate + "/hide", headers=admin, json={"reason": "Lý do QA"}))
    assert stats(client, book) == (5.0, 1)
    assert [item["rating"] for item in expect(client.get(url))["items"]] == [5]
    error(client.delete(private, headers=owner), 409, "REVIEW_HIDDEN")
    error(client.post(url, headers=owner, json={"rating": 2}), 409, "REVIEW_EXISTS")
    assert expect(client.put(private, headers=owner, json={"rating": 2, "comment": "Sửa khi ẩn"}))["status"] == "HIDDEN"
    assert stats(client, book) == (5.0, 1)
    queue = expect(client.get("/api/v1/admin/reviews", headers=admin, params={"book_id": book["id"], "rating": 2, "status": "HIDDEN"}))
    assert [item["id"] for item in queue["items"]] == [first["id"]]
    expect(client.post(moderate + "/unhide", headers=admin, json={"reason": "Đã xử lý"}))
    assert stats(client, book) == (3.5, 2)
    error(client.post(moderate + "/unhide", headers=admin), 409, "INVALID_REVIEW_STATE")
    history = expect(client.get(moderate + "/moderations", headers=admin))["items"]
    assert [(item["action"], item["reason"]) for item in history] == [("HIDE", "Lý do QA"), ("UNHIDE", "Đã xử lý")]
    assert all(item["admin_id"] and item["created_at"] for item in history)
    assert expect(client.get(url + "/me", headers=owner))["review"]["comment"] == "Sửa khi ẩn"


def test_order_unavailable_no_write_or_cache(http_client, book_factory, buy):
    client = http_client
    book = book_factory()
    _, owner, _ = buy(book)
    url = f"/api/v1/books/{book['id']}/reviews"
    first = expect(client.post(url, headers=owner, json={"rating": 4}), 201)
    assert client.delete(f"/api/v1/reviews/{first['id']}", headers=owner).status_code == 204
    prefix = get_config("TEST_STACK_PREFIX", "")
    container = f"{prefix}-order-service"
    assert docker("inspect", "-f", '{{index .Config.Labels "com.docker.compose.project"}}', container).strip() == prefix
    docker("stop", container)
    try:
        error(client.post(url, headers=owner, json={"rating": 5}), 503, "ORDER_UNAVAILABLE")
        assert expect(client.get(url))["items"] == []
        assert stats(client, book) == (None, 0)
        assert _db("CATALOG_DB_NAME", "catalog_db").one(
            "SELECT count(*) FROM reviews WHERE book_id=%(id)s", {"id": book["id"]}) == (1,)
    finally:
        docker("start", container)
        wait_healthy(container)
    expect(client.post(url, headers=owner, json={"rating": 5}), 201)


def test_gateway_serves_review_interfaces(http_client):
    for path, marker in {"/book.html": 'id="book-review-form"', "/admin.html": 'id="tab-reviews"',
                         "/js/reviews.js": "bindAdminReviews"}.items():
        response = http_client.get(path)
        assert response.status_code == 200 and marker in response.text
