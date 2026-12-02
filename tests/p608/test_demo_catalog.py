"""P6-08 demo profile on disposable PostgreSQL and Gateway."""
import json
from pathlib import Path

from tests.conftest import get_config
from tests.p604.conftest import _db, docker, wait_healthy

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "services/catalog-service/app/demo_catalog.json"


def test_seed_profile_matches_manifest_and_receipts(http_client):
    stack = get_config("TEST_STACK_PREFIX", "")
    assert stack.startswith("bs3p-p608-") or stack == "bs3p-p610-qa"
    editions = json.loads(MANIFEST.read_text(encoding="utf-8"))["editions"]
    expected = {book["isbn13"]: book for book in editions}
    assert len(editions) == len(expected)
    assert 40 <= len(expected) <= 60
    for book in editions:
        cover = book["cover"]
        if cover["url"]:
            assert cover["url"].startswith("https://covers.openlibrary.org/b/id/")
            assert cover["url"].endswith("?default=false")
            assert cover["usage"] == "hotlink-guidance-only"
        if book["featured"]:
            assert cover["url"]
    db = _db("CATALOG_DB_NAME", "catalog_db")
    rows = db.all("""
        SELECT b.isbn13,b.title,b.publish_year,b.pages,b.cover_url,p.name,b.rating_count,
               l.quantity,l.available_before,l.available_after,l.actor_type
        FROM books b JOIN publishers p ON p.id=b.publisher_id
        JOIN inventory_logs l ON l.book_id=b.id AND l.document_no='P608-DEMO-OPENING'
        ORDER BY b.isbn13
    """)
    assert len(rows) == len(expected)
    for isbn, title, year, pages, cover, publisher, _, quantity, before, after, actor in rows:
        book = expected[isbn]
        assert (title, year, pages, cover, publisher) == (
            book["title"], book["year"], book["pages"], book["cover"]["url"] or "", book["publisher"])
        assert (quantity, before, after, actor) == (book["opening_stock"], 0, quantity, "SYSTEM")
    response = http_client.get("/api/v1/books", params={"size": 50})
    response.raise_for_status()
    catalog = response.json()
    assert catalog["total"] == len(expected)
    assert {book["isbn13"] for book in catalog["items"]} == expected.keys()
    assert all(book["rating_count"] == 0 for book in catalog["items"])
    for path, key in (("categories", "category"), ("publishers", "publisher")):
        response = http_client.get("/api/v1/" + path)
        response.raise_for_status()
        assert {item["name"] for item in response.json()} == {book[key] for book in editions}
    response = http_client.get("/api/v1/books/home")
    response.raise_for_status()
    home = response.json()
    assert {item["isbn13"] for item in home["featured"]} == {book["isbn13"] for book in editions if book["featured"]}
    assert home["bestsellers"] == []
    for slug in ["css/utilities.css", "assets/reading-room.webp", "js/admin-work.js"]:
        assert http_client.get("/" + slug).status_code == 200


def test_restart_neither_reseeds_books_nor_replenishes_stock(http_client):
    stack = get_config("TEST_STACK_PREFIX", "")
    assert stack.startswith("bs3p-p608-") or stack == "bs3p-p610-qa"
    app = stack + "-catalog-service"
    assert docker("inspect", "-f", '{{index .Config.Labels "com.docker.compose.project"}}', app).strip() == stack
    db = _db("CATALOG_DB_NAME", "catalog_db")
    sql = """
        SELECT b.id,b.stock_quantity,b.rating_count,b.rating_sum,
               count(l.id) FILTER (WHERE l.document_no='P608-DEMO-OPENING')
        FROM books b LEFT JOIN inventory_logs l ON l.book_id=b.id
        GROUP BY b.id ORDER BY b.id
    """
    before = db.all(sql)
    docker("restart", app)
    wait_healthy(app)
    assert db.all(sql) == before
