"""Book queries and views (UC07, UC17). Explicit SQL; one place builds every book representation."""
import json
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.utils import fold, looks_like_isbn, normalize_isbn

MAX_PAGE = 50          # BR-SRC-07
NEW_DAYS = 30          # BR-SRC-05
BEST_DAYS = 30         # BR-SRC-06

PEOPLE = """(SELECT json_agg(json_build_object('id', a.id, 'name', a.display_name, 'role', ba.role, 'position', ba.position)
                             ORDER BY ba.role, ba.position)
               FROM book_authors ba JOIN authors a ON a.id = ba.author_id WHERE ba.book_id = b.id)"""
# Sold quantity = lines of orders DELIVERED in the last 30 days (delivery time recorded by Order's DELIVERED event,
# BR-INV-16). Reservations alone never count: a held or consumed-but-undelivered order is not a sale.
SOLD = f"""(SELECT COALESCE(sum(i.quantity), 0) FROM stock_reservation_items i JOIN stock_reservations r ON r.order_id = i.order_id
             WHERE i.book_id = b.id AND r.status = 'CONSUMED' AND r.delivered_at >= now() - interval '{BEST_DAYS} days')"""
SELECT = f"""
SELECT b.id, b.isbn13, b.title, b.slug, b.sale_price, b.original_price, b.cover_url, b.stock_quantity, b.is_featured, b.is_active,
       b.low_stock_threshold, b.created_at, b.updated_at, b.rating_count, b.rating_sum, b.publish_year, b.pages, b.weight_grams,
       b.description, c.id AS category_id, c.name AS category_name, c.slug AS category_slug,
       p.id AS publisher_id, p.name AS publisher_name, p.slug AS publisher_slug, {PEOPLE} AS people, {SOLD} AS sold_30d
  FROM books b JOIN categories c ON c.id = b.category_id JOIN publishers p ON p.id = b.publisher_id"""
SORTS = {
    "newest": "b.created_at DESC, b.id",
    "price_asc": "b.sale_price ASC, b.id",
    "price_desc": "b.sale_price DESC, b.id",
    "discount": "(b.original_price - b.sale_price)::numeric / b.original_price DESC, b.id",
    "bestseller": "sold_30d DESC, b.created_at DESC, b.id",
    "rating": "CASE WHEN b.rating_count = 0 THEN 0 ELSE b.rating_sum::numeric / b.rating_count END DESC, b.rating_count DESC, b.id",
}


def _people(row, role):
    raw = row["people"]
    if isinstance(raw, str):
        raw = json.loads(raw)
    return [{"id": p["id"], "display_name": p["name"]} for p in (raw or []) if p["role"] == role]


def discount_percent(original: int, sale: int) -> int:
    return round((original - sale) * 100 / original) if original else 0


def summary_view(r) -> dict:
    authors = _people(r, "AUTHOR")
    return {
        "id": str(r["id"]), "isbn13": r["isbn13"], "title": r["title"], "slug": r["slug"],
        "authors": [a["display_name"] for a in authors], "author_text": ", ".join(a["display_name"] for a in authors),
        "sale_price": r["sale_price"], "original_price": r["original_price"],
        "discount_percent": discount_percent(r["original_price"], r["sale_price"]), "cover_url": r["cover_url"],
        "available": r["stock_quantity"], "in_stock": r["stock_quantity"] > 0, "is_featured": r["is_featured"], "is_active": r["is_active"],
        "category": {"id": str(r["category_id"]), "name": r["category_name"], "slug": r["category_slug"]},
        "publisher": {"id": str(r["publisher_id"]), "name": r["publisher_name"], "slug": r["publisher_slug"]},
        "rating_avg": round(r["rating_sum"] / r["rating_count"], 1) if r["rating_count"] else None, "rating_count": r["rating_count"],
    }


def detail_view(r) -> dict:
    book = summary_view(r)
    book.update({"publish_year": r["publish_year"], "pages": r["pages"], "weight_grams": r["weight_grams"], "description": r["description"],
                 "status": "ACTIVE" if r["is_active"] else "INACTIVE", "created_at": r["created_at"].isoformat(),
                 "low_stock_threshold": r["low_stock_threshold"]})
    return {"book": book, "authors": _people(r, "AUTHOR"), "translators": _people(r, "TRANSLATOR"),
            "rating_avg": book["rating_avg"], "rating_count": r["rating_count"], "available": r["stock_quantity"]}


def _as_uuid(v: str):
    try:
        return str(uuid.UUID(v))
    except (ValueError, TypeError):
        return None


async def list_books(db: AsyncSession, *, q=None, category=None, publisher=None, price_min=None, price_max=None, in_stock=False,
                     featured=None, sort="newest", page=1, size=20, include_inactive=False, extra_where: str = "") -> dict:
    size = max(1, min(int(size), MAX_PAGE))
    page = max(1, int(page))
    where, params = [], {}
    if not include_inactive:
        where.append("b.is_active")
    if q and q.strip():
        isbn = normalize_isbn(q) if looks_like_isbn(q) else None
        if isbn:
            where.append("b.isbn13 = :isbn")
            params["isbn"] = isbn
        else:
            for i, tok in enumerate(fold(q).split()[:8]):
                where.append(f"b.search_text LIKE :t{i}")
                params[f"t{i}"] = f"%{tok}%"
    for name, value, alias in (("category", category, "c"), ("publisher", publisher, "p")):
        if value:
            uid = _as_uuid(value)
            where.append(f"{alias}.id = CAST(:{name} AS uuid)" if uid else f"{alias}.slug = :{name}")
            params[name] = uid or value
    if price_min is not None:
        where.append("b.sale_price >= :pmin")
        params["pmin"] = int(price_min)
    if price_max is not None:
        where.append("b.sale_price <= :pmax")
        params["pmax"] = int(price_max)
    if in_stock:
        where.append("b.stock_quantity > 0")
    if featured is not None:
        where.append("b.is_featured = :feat")
        params["feat"] = bool(featured)
    if extra_where:
        where.append(extra_where)
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    order = SORTS.get(sort, SORTS["newest"])
    total = (await db.execute(text(f"SELECT count(*) FROM books b JOIN categories c ON c.id = b.category_id "
                                   f"JOIN publishers p ON p.id = b.publisher_id{clause}"), params)).scalar_one()
    rows = (await db.execute(text(f"{SELECT}{clause} ORDER BY {order} LIMIT :lim OFFSET :off"),
                             {**params, "lim": size, "off": (page - 1) * size})).mappings().all()
    return {"items": [summary_view(r) for r in rows], "page": page, "size": size, "total": total}


async def get_book_row(db: AsyncSession, ref: str):
    uid = _as_uuid(ref)
    cond = "b.id = CAST(:ref AS uuid)" if uid else "b.slug = :ref"
    return (await db.execute(text(f"{SELECT} WHERE {cond}"), {"ref": uid or ref})).mappings().first()


async def refresh_search_text(db: AsyncSession, book_ids) -> None:
    """search_text = folded title + authors + translators + publisher + ISBN-13 (BR-SRC-01 basic + extended)."""
    ids = [str(i) for i in book_ids]
    if not ids:
        return
    rows = (await db.execute(text(f"""SELECT b.id, b.title, b.isbn13, p.name AS publisher_name, {PEOPLE} AS people
                                        FROM books b JOIN publishers p ON p.id = b.publisher_id
                                       WHERE b.id = ANY(CAST(:ids AS uuid[]))"""), {"ids": ids})).mappings().all()
    for r in rows:
        raw = r["people"] if not isinstance(r["people"], str) else json.loads(r["people"])
        names = [p["name"] for p in (raw or [])]
        await db.execute(text("UPDATE books SET search_text = :s WHERE id = :id"),
                         {"s": fold(" ".join([r["title"], *names, r["publisher_name"], r["isbn13"]])), "id": r["id"]})
