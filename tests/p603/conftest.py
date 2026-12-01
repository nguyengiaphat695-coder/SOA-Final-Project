"""P6-03 Catalog & Inventory — against a RUNNING test stack (never the original volume).

Env: GATEWAY_BASE_URL, CATALOG_INTERNAL_URL (catalog port published by a TEST override, e.g. http://127.0.0.1:18002),
STACK_DB_ADMIN_URL (test stack postgres superuser), TEST_ENV_FILE / INTERNAL_SERVICE_TOKEN / SEED_ADMIN_PASSWORD,
TARGET_DB_ADMIN_URL (disposable PostgreSQL for migration tests).
"""
import os
import pathlib
import secrets
import threading
import uuid
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest

psycopg = pytest.importorskip("psycopg")
ROOT = pathlib.Path(__file__).resolve().parents[2]


def _env_file() -> dict:
    p = os.getenv("TEST_ENV_FILE")
    out = {}
    if p and pathlib.Path(p).exists():
        for line in pathlib.Path(p).read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


ENV = _env_file()


def cfg(key: str, default: str | None = None) -> str:
    v = os.getenv(key) or ENV.get(key) or default
    if v is None:
        pytest.skip(f"{key} chưa đặt")
    return v


def isbn13(prefix: str = "9798") -> str:
    core = prefix + "".join(str(secrets.randbelow(10)) for _ in range(12 - len(prefix)))
    return core + str((10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core)) % 10) % 10)


def parallel(n: int, fn):
    barrier = threading.Barrier(n)
    out = [None] * n

    def run(i):
        barrier.wait()
        out[i] = fn(i)
    ts = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return out


class DB:
    def __init__(self, url: str):
        self.url = url

    def all(self, sql, params=None):
        with psycopg.connect(self.url, autocommit=True) as c:
            return c.execute(sql, params or {}).fetchall()

    def one(self, sql, params=None):
        rows = self.all(sql, params)
        return rows[0] if rows else None


@pytest.fixture(scope="session")
def gw():
    with httpx.Client(base_url=cfg("GATEWAY_BASE_URL").rstrip("/"), timeout=30) as c:
        yield c


@pytest.fixture(scope="session")
def admin(gw):
    r = gw.post("/api/v1/auth/login", json={"email": "admin@bookstore3p.vn", "password": cfg("SEED_ADMIN_PASSWORD")})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def customer(gw):
    email = f"p603_{uuid.uuid4().hex[:8]}@test.bookstore3p.vn"
    pw = secrets.token_urlsafe(10) + "a1"
    assert gw.post("/api/v1/auth/register", json={"full_name": "Khách P6-03", "email": email, "phone": "0912345678", "password": pw}).status_code == 201
    r = gw.post("/api/v1/auth/login", json={"email": email, "password": pw})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def internal():
    token = cfg("INTERNAL_SERVICE_TOKEN")
    with httpx.Client(base_url=cfg("CATALOG_INTERNAL_URL").rstrip("/"), timeout=30,
                      headers={"X-Internal-Token": token, "X-Service-Name": "order-service"}) as c:
        yield c


@pytest.fixture(scope="session")
def cat_db():
    p = urlsplit(cfg("STACK_DB_ADMIN_URL").replace("postgresql+psycopg://", "postgresql://"))
    return DB(urlunsplit((p.scheme, p.netloc, "/" + cfg("CATALOG_DB_NAME", "catalog_db"), "", "")))


@pytest.fixture(scope="session")
def refs(gw, admin):
    """A dedicated category/publisher per session so filter tests see only their own books."""
    tag = uuid.uuid4().hex[:6]
    cat = gw.post("/api/v1/admin/categories", headers=admin, json={"name": f"Thể loại kiểm thử {tag}"}).json()
    pub = gw.post("/api/v1/admin/publishers", headers=admin, json={"name": f"Nhã Nam Kiểm Thử {tag}"}).json()
    return {"category": cat["id"], "publisher": pub["id"], "tag": tag}


@pytest.fixture(scope="session")
def make_author(gw, admin):
    def _make(name: str, disambiguation: str | None = None) -> str:
        r = gw.post("/api/v1/admin/authors", headers=admin, json={"display_name": name, "disambiguation": disambiguation})
        assert r.status_code == 201, r.text
        return r.json()["id"]
    return _make


@pytest.fixture(scope="session")
def make_book(gw, admin, refs, make_author):
    def _make(title: str | None = None, *, stock: int = 0, price: int = 100000, original: int | None = None, authors=None,
              translators=(), isbn: str | None = None, category=None, publisher=None, expect: int = 201) -> dict:
        body = {"isbn": isbn or isbn13(), "title": title or f"Sách kiểm thử {uuid.uuid4().hex[:6]}",
                "author_ids": list(authors) if authors else [make_author("Tác Giả Kiểm Thử")], "translator_ids": list(translators),
                "category_id": category or refs["category"], "publisher_id": publisher or refs["publisher"], "publish_year": 2024,
                "pages": 200, "weight_grams": 250, "original_price": original or max(price, 120000), "sale_price": price,
                "cover_url": "/assets/covers/clean-code.svg", "description": "Dữ liệu kiểm thử"}
        r = gw.post("/api/v1/admin/books", headers=admin, json=body)
        assert r.status_code == expect, r.text
        if expect != 201:
            return r.json()
        book = r.json()["book"]
        if stock:
            rec = gw.post("/api/v1/admin/inventory/receipts", headers=admin,
                          json={"book_id": book["id"], "quantity": stock, "document_no": f"PN-{uuid.uuid4().hex[:6]}"})
            assert rec.status_code == 201, rec.text
        return book
    return _make


def available(gw, book_id) -> int:
    return gw.get(f"/api/v1/books/{book_id}").json()["available"]
