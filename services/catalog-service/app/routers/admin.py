"""UC17 (books, categories, publishers, authors) and UC18/UC19 (receipts, adjustments, stocktake, ledger). Admin only,
checked here in the backend (BR-AUTH-13)."""
import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import inventory
from app.books import detail_view, get_book_row, list_books, refresh_search_text
from app.database import get_db
from app.schemas import (AdjustmentBody, AuthorBody, BookBody, BookStatusBody, CategoryBody, PublisherBody, ReceiptBody,
                         StocktakeBody)
from app.security import require_admin
from app.utils import book_slug, fold, slugify_vi
from bookstore_shared.auth import Principal
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Catalog & Inventory"])


# ------------------------------------------------------------------ books
@router.get("/books")
async def admin_books(q: str | None = None, status: str = Query(default="all", pattern="^(all|active|inactive)$"),
                      page: int = Query(default=1, ge=1), size: int = Query(default=20, ge=1), _: Principal = Depends(require_admin),
                      db: AsyncSession = Depends(get_db)) -> dict:
    extra = {"all": "", "active": "b.is_active", "inactive": "NOT b.is_active"}[status]
    data = await list_books(db, q=q, include_inactive=True, page=page, size=size, extra_where=extra)
    if data["items"]:
        held = dict((await db.execute(text("""SELECT i.book_id::text, sum(i.quantity) FROM stock_reservation_items i
                                                JOIN stock_reservations r ON r.order_id = i.order_id
                                               WHERE r.status = 'HELD' AND i.book_id = ANY(CAST(:ids AS uuid[])) GROUP BY 1"""),
                                    {"ids": [b["id"] for b in data["items"]]})).all())
        for b in data["items"]:
            b["held"] = int(held.get(b["id"], 0))
    return data


async def _check_refs(db, body: BookBody):
    if (await db.execute(text("SELECT 1 FROM categories WHERE id = :i"), {"i": str(body.category_id)})).first() is None:
        raise ApiError(422, "CATEGORY_NOT_FOUND", "Thể loại không tồn tại")
    if (await db.execute(text("SELECT 1 FROM publishers WHERE id = :i"), {"i": str(body.publisher_id)})).first() is None:
        raise ApiError(422, "PUBLISHER_NOT_FOUND", "Nhà xuất bản không tồn tại")
    ids = [str(a) for a in [*body.author_ids, *body.translator_ids]]
    found = {r[0] for r in (await db.execute(text("SELECT id::text FROM authors WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids})).all()}
    missing = sorted(set(ids) - found)
    if missing:
        raise ApiError(422, "AUTHOR_NOT_FOUND", "Tác giả/người dịch không tồn tại", {"ids": missing})


async def _set_people(db, book_id, body: BookBody):
    await db.execute(text("DELETE FROM book_authors WHERE book_id = :b"), {"b": str(book_id)})
    for role, ids in (("AUTHOR", body.author_ids), ("TRANSLATOR", body.translator_ids)):
        for pos, aid in enumerate(ids, start=1):
            await db.execute(text("INSERT INTO book_authors (book_id, role, position, author_id) VALUES (:b, :r, :p, :a)"),
                             {"b": str(book_id), "r": role, "p": pos, "a": str(aid)})


def _isbn_or_422(body: BookBody) -> str:
    isbn13 = body.isbn13()
    if isbn13 is None:
        raise ApiError(422, "ISBN_INVALID", "ISBN không hợp lệ (cần ISBN-13 bắt đầu 978/979 đúng chữ số kiểm tra, hoặc ISBN-10 hợp lệ)")
    return isbn13


@router.post("/books", status_code=201)
async def create_book(body: BookBody, _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    isbn13 = _isbn_or_422(body)
    async with db.begin():
        await _check_refs(db, body)
        if (await db.execute(text("SELECT 1 FROM books WHERE isbn13 = :i"), {"i": isbn13})).first():
            raise ApiError(409, "ISBN_EXISTS", "ISBN đã có trong danh mục", {"isbn13": isbn13})
        try:
            book_id = (await db.execute(text("""
                INSERT INTO books (isbn13, title, slug, category_id, publisher_id, publish_year, pages, weight_grams, original_price,
                                   sale_price, stock_quantity, low_stock_threshold, cover_url, description, is_featured)
                VALUES (:isbn, :title, :slug, :cat, :pub, :year, :pages, :w, :op, :sp, 0, :thr, :cover, :desc, :feat) RETURNING id"""),
                {"isbn": isbn13, "title": body.title.strip(), "slug": book_slug(body.title, isbn13), "cat": str(body.category_id),
                 "pub": str(body.publisher_id), "year": body.publish_year, "pages": body.pages, "w": body.weight_grams,
                 "op": body.original_price, "sp": body.sale_price, "thr": body.low_stock_threshold, "cover": body.cover_url,
                 "desc": body.description, "feat": body.is_featured})).scalar_one()
        except IntegrityError:
            raise ApiError(409, "ISBN_EXISTS", "ISBN đã có trong danh mục", {"isbn13": isbn13})
        await _set_people(db, book_id, body)
        await refresh_search_text(db, [book_id])
        row = await get_book_row(db, str(book_id))
    return detail_view(row)


@router.put("/books/{book_id}")
async def update_book(book_id: uuid.UUID, body: BookBody, _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    """Info and prices only; any stock field in the body is ignored (BR-CAT-15)."""
    isbn13 = _isbn_or_422(body)
    async with db.begin():
        current = (await db.execute(text("SELECT isbn13 FROM books WHERE id = :i FOR UPDATE"), {"i": str(book_id)})).first()
        if current is None:
            raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")
        await _check_refs(db, body)
        if isbn13 != current[0]:
            # "Already in an order" = any reservation line in ANY state (HELD, RELEASED, CONSUMED), any ledger row tied to an
            # order, or a book migrated from the baseline (books.isbn kept): orders placed before the migration snapshot it.
            used = (await db.execute(text("""
                SELECT 1 WHERE EXISTS (SELECT 1 FROM stock_reservation_items WHERE book_id = :i)
                            OR EXISTS (SELECT 1 FROM inventory_logs WHERE book_id = :i AND order_id IS NOT NULL)
                            OR EXISTS (SELECT 1 FROM books WHERE id = :i AND isbn IS NOT NULL)"""), {"i": str(book_id)})).first()
            if used:
                raise ApiError(409, "ISBN_LOCKED", "Sách đã có trong đơn hàng; ấn bản khác (ISBN khác) phải là sách mới")
            if (await db.execute(text("SELECT 1 FROM books WHERE isbn13 = :i AND id <> :b"), {"i": isbn13, "b": str(book_id)})).first():
                raise ApiError(409, "ISBN_EXISTS", "ISBN đã có trong danh mục")
        await db.execute(text("""
            UPDATE books SET isbn13 = :isbn, title = :title, slug = :slug, category_id = :cat, publisher_id = :pub, publish_year = :year,
                             pages = :pages, weight_grams = :w, original_price = :op, sale_price = :sp, low_stock_threshold = :thr,
                             cover_url = :cover, description = :desc, is_featured = :feat, updated_at = now()
             WHERE id = :id"""),
            {"id": str(book_id), "isbn": isbn13, "title": body.title.strip(), "slug": book_slug(body.title, isbn13),
             "cat": str(body.category_id), "pub": str(body.publisher_id), "year": body.publish_year, "pages": body.pages,
             "w": body.weight_grams, "op": body.original_price, "sp": body.sale_price, "thr": body.low_stock_threshold,
             "cover": body.cover_url, "desc": body.description, "feat": body.is_featured})
        await _set_people(db, book_id, body)
        await refresh_search_text(db, [book_id])
        row = await get_book_row(db, str(book_id))
    return detail_view(row)


@router.patch("/books/{book_id}/status")
async def book_status(book_id: uuid.UUID, body: BookStatusBody, _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    """Stop/resume selling and featured flag. Books are never hard-deleted (BR-CAT-12)."""
    async with db.begin():
        res = await db.execute(text("""UPDATE books SET is_active = COALESCE(:a, is_active), is_featured = COALESCE(:f, is_featured),
                                                 updated_at = now() WHERE id = :id"""),
                               {"a": body.is_active, "f": body.is_featured, "id": str(book_id)})
        if res.rowcount == 0:
            raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")
        row = await get_book_row(db, str(book_id))
    return detail_view(row)


# ------------------------------------------------------------------ categories / publishers / authors
COLLECTIONS = {"categories", "publishers", "authors"}


@router.get("/authors")
async def list_authors(q: str | None = None, _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> list[dict]:
    """For the book form (pick authors/translators). Same names are separate people (disambiguation shown)."""
    rows = (await db.execute(text("""SELECT a.id, a.display_name, a.disambiguation,
                                            (SELECT count(*) FROM book_authors ba WHERE ba.author_id = a.id) AS books
                                       FROM authors a WHERE (CAST(:q AS text) IS NULL OR a.search_name LIKE :like)
                                      ORDER BY a.display_name, a.created_at LIMIT 200"""),
                             {"q": q, "like": f"%{fold(q or '')}%"})).mappings().all()
    return [{**dict(r), "id": str(r["id"])} for r in rows]


def _collection(name: str) -> str:
    if name not in COLLECTIONS:
        raise ApiError(404, "NOT_FOUND", "Danh mục không tồn tại")
    return name


async def _save_collection(db, collection: str, body: dict, item_id=None) -> dict:
    try:
        if collection == "authors":
            params = {"n": body["display_name"].strip(), "s": fold(body["display_name"]), "d": body.get("disambiguation")}
            if item_id is None:
                row = (await db.execute(text("""INSERT INTO authors (display_name, search_name, disambiguation) VALUES (:n, :s, :d)
                                                RETURNING id, display_name, disambiguation"""), params)).mappings().one()
            else:
                row = (await db.execute(text("""UPDATE authors SET display_name = :n, search_name = :s, disambiguation = :d, updated_at = now()
                                                 WHERE id = :id RETURNING id, display_name, disambiguation"""), {**params, "id": str(item_id)})).mappings().first()
        else:
            extra_col, extra_val = ("description", body.get("description")) if collection == "categories" else ("country", body.get("country", "Việt Nam"))
            params = {"n": body["name"].strip(), "slug": slugify_vi(body["name"]), "x": extra_val}
            if item_id is None:
                row = (await db.execute(text(f"""INSERT INTO {collection} (name, slug, {extra_col}) VALUES (:n, :slug, :x)
                                                 RETURNING id, name, slug, {extra_col}"""), params)).mappings().one()
            else:
                row = (await db.execute(text(f"""UPDATE {collection} SET name = :n, slug = :slug, {extra_col} = :x, updated_at = now()
                                                  WHERE id = :id RETURNING id, name, slug, {extra_col}"""), {**params, "id": str(item_id)})).mappings().first()
    except IntegrityError:
        raise ApiError(409, "NAME_EXISTS", "Tên đã tồn tại (không phân biệt hoa thường, dấu)")
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Không tìm thấy")
    return {**dict(row), "id": str(row["id"])}


def _parse(collection: str, payload: dict) -> dict:
    model = {"categories": CategoryBody, "publishers": PublisherBody, "authors": AuthorBody}[collection]
    try:
        return model.model_validate(payload).model_dump()
    except Exception as exc:
        raise ApiError(422, "VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ",
                       [{"loc": list(e.get("loc", ())), "msg": e.get("msg", "")} for e in getattr(exc, "errors", lambda: [])()])


@router.post("/{collection}", status_code=201)
async def create_collection_item(collection: str, payload: dict, _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    collection = _collection(collection)
    body = _parse(collection, payload)
    async with db.begin():
        return await _save_collection(db, collection, body)


@router.put("/{collection}/{item_id}")
async def update_collection_item(collection: str, item_id: uuid.UUID, payload: dict, _: Principal = Depends(require_admin),
                                 db: AsyncSession = Depends(get_db)) -> dict:
    collection = _collection(collection)
    body = _parse(collection, payload)
    async with db.begin():
        item = await _save_collection(db, collection, body, item_id)
        if collection in ("publishers", "authors"):          # names are part of search_text
            sql = ("SELECT id FROM books WHERE publisher_id = :i" if collection == "publishers"
                   else "SELECT book_id FROM book_authors WHERE author_id = :i")
            await refresh_search_text(db, [r[0] for r in (await db.execute(text(sql), {"i": str(item_id)})).all()])
    return item


@router.delete("/{collection}/{item_id}", status_code=204)
async def delete_collection_item(collection: str, item_id: uuid.UUID, _: Principal = Depends(require_admin),
                                 db: AsyncSession = Depends(get_db)) -> Response:
    """Only when no book refers to it (BR-CAT-07); otherwise move the books first."""
    collection = _collection(collection)
    ref = {"categories": "SELECT count(*) FROM books WHERE category_id = :i", "publishers": "SELECT count(*) FROM books WHERE publisher_id = :i",
           "authors": "SELECT count(*) FROM book_authors WHERE author_id = :i"}[collection]
    async with db.begin():
        locked = (await db.execute(text(f"SELECT id FROM {collection} WHERE id = :i FOR UPDATE"), {"i": str(item_id)})).first()
        if locked is None:
            raise ApiError(404, "NOT_FOUND", "Không tìm thấy")
        used = (await db.execute(text(ref), {"i": str(item_id)})).scalar_one()
        if used:
            raise ApiError(409, "IN_USE", f"Còn {used} sách tham chiếu; hãy chuyển sách sang mục khác trước", {"books": used})
        try:
            await db.execute(text(f"DELETE FROM {collection} WHERE id = :i"), {"i": str(item_id)})
        except IntegrityError:
            raise ApiError(409, "IN_USE", "Đang được tham chiếu")
    return Response(status_code=204)


# ------------------------------------------------------------------ inventory (UC18, UC19)
@router.post("/inventory/receipts", status_code=201)
async def create_receipt(body: ReceiptBody, admin: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        return await inventory.receipt(db, body.book_id, body.quantity, body.document_no, body.note, admin.user_id)


@router.post("/inventory/adjustments", status_code=201)
async def create_adjustment(body: AdjustmentBody, admin: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        return await inventory.adjustment(db, body.book_id, body.change, body.reason_code, body.note, admin.user_id)


@router.post("/inventory/stocktakes", status_code=201)
async def create_stocktake(body: StocktakeBody, admin: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        return await inventory.stocktake(db, body.book_id, body.counted_on_hand, body.note.strip(), admin.user_id)


@router.get("/inventory/low-stock")
async def low_stock(_: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    """BR-INV-15 (SHOULD): ACTIVE books with available <= their threshold; out of stock flagged."""
    rows = (await db.execute(text("""SELECT id, isbn13, title, stock_quantity AS available, low_stock_threshold
                                       FROM books WHERE is_active AND stock_quantity <= low_stock_threshold
                                      ORDER BY stock_quantity, title"""))).mappings().all()
    return {"items": [{**dict(r), "id": str(r["id"]), "out_of_stock": r["available"] == 0} for r in rows]}


@router.get("/inventory/movements")
async def movements(book_id: uuid.UUID | None = None, page: int = Query(default=1, ge=1), size: int = Query(default=50, ge=1, le=200),
                    _: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.execute(text("""SELECT l.id, l.book_id, b.title, l.movement_type, l.quantity, l.available_change, l.available_before,
                                            l.available_after, l.reason_code, l.document_no, l.order_id, l.note, l.actor_type, l.actor_id, l.created_at
                                       FROM inventory_logs l JOIN books b ON b.id = l.book_id
                                      WHERE CAST(:b AS uuid) IS NULL OR l.book_id = CAST(:b AS uuid)
                                      ORDER BY l.created_at DESC, l.id LIMIT :lim OFFSET :off"""),
                             {"b": str(book_id) if book_id else None, "lim": size, "off": (page - 1) * size})).mappings().all()
    items = []
    for r in rows:
        d = dict(r)
        for k in ("id", "book_id", "order_id", "actor_id"):
            d[k] = str(d[k]) if d[k] else None
        d["created_at"] = d["created_at"].isoformat()
        items.append(d)
    return {"items": items, "page": page}


@router.get("/catalog/summary")
async def catalog_summary(_: Principal = Depends(require_admin), db: AsyncSession = Depends(get_db)) -> dict:
    r = (await db.execute(text("""
        SELECT count(*) AS books, count(*) FILTER (WHERE is_active) AS active, count(*) FILTER (WHERE is_active AND stock_quantity = 0) AS out_of_stock,
               count(*) FILTER (WHERE is_active AND stock_quantity > 0 AND stock_quantity <= low_stock_threshold) AS low_stock,
               COALESCE(sum(stock_quantity), 0) AS available_units,
               COALESCE(sum(stock_quantity::bigint * original_price), 0) AS stock_list_value,
               (SELECT COALESCE(sum(i.quantity), 0) FROM stock_reservation_items i JOIN stock_reservations s ON s.order_id = i.order_id
                 WHERE s.status = 'HELD') AS held_units
          FROM books"""))).mappings().one()
    return {k: int(v) for k, v in r.items()}
