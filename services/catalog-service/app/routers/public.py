"""UC07 — public catalogue: list/search/filter/sort (ACTIVE only), home blocks, detail, categories, publishers."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.books import NEW_DAYS, detail_view, get_book_row, list_books
from app.database import get_db
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1", tags=["Catalog"])
SortName = Query(default="newest", pattern="^(newest|price_asc|price_desc|discount|bestseller|rating)$")


@router.get("/books")
async def books(q: str | None = Query(default=None, max_length=200), category: str | None = None, publisher: str | None = None,
                price_min: int | None = Query(default=None, ge=0), price_max: int | None = Query(default=None, ge=0),
                in_stock: bool = False, featured: bool | None = None, sort: str = SortName,
                page: int = Query(default=1, ge=1), size: int = Query(default=20, ge=1),
                db: AsyncSession = Depends(get_db)) -> dict:
    """size above 50 is capped at 50 (BR-SRC-07); INACTIVE books never appear (BR-SRC-02)."""
    return await list_books(db, q=q, category=category, publisher=publisher, price_min=price_min, price_max=price_max,
                            in_stock=in_stock, featured=featured, sort=sort, page=page, size=size)


@router.get("/books/home")
async def home(db: AsyncSession = Depends(get_db)) -> dict:
    new = await list_books(db, sort="newest", size=12, extra_where=f"b.created_at >= now() - interval '{NEW_DAYS} days'")
    featured = await list_books(db, featured=True, sort="newest", size=12)
    # only books that were actually delivered in the window (BR-SRC-06); empty until Order sends DELIVERED (P6-04/06)
    best = await list_books(db, sort="bestseller", size=12, extra_where="EXISTS (SELECT 1 FROM stock_reservation_items i "
                            "JOIN stock_reservations r ON r.order_id = i.order_id WHERE i.book_id = b.id AND r.status = 'CONSUMED' "
                            "AND r.delivered_at >= now() - interval '30 days')")
    return {"new": new["items"], "featured": featured["items"], "bestsellers": best["items"]}


@router.get("/books/{book_ref}")
async def book_detail(book_ref: str, db: AsyncSession = Depends(get_db)) -> dict:
    """By id or slug, INACTIVE included (labelled) so old order links keep working (BR-CAT-11)."""
    row = await get_book_row(db, book_ref)
    if row is None:
        raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")
    return detail_view(row)


@router.get("/books/{book_id}/reviews")
async def book_reviews(book_id: str, page: int = Query(default=1, ge=1), db: AsyncSession = Depends(get_db)) -> dict:
    """Public fields only. Writing/moderating reviews is P6-07."""
    row = await get_book_row(db, book_id)
    if row is None:
        raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")
    rows = (await db.execute(text("""SELECT id, reviewer_display_name, rating, comment, created_at, edited_at FROM reviews
                                       WHERE book_id = :b AND status = 'VISIBLE' ORDER BY created_at DESC LIMIT 20 OFFSET :off"""),
                             {"b": row["id"], "off": (page - 1) * 20})).mappings().all()
    return {"items": [{**dict(r), "id": str(r["id"])} for r in rows], "page": page}


@router.get("/categories")
async def categories(db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.execute(text("""SELECT c.id, c.name, c.slug, c.description,
                                            (SELECT count(*) FROM books b WHERE b.category_id = c.id AND b.is_active) AS active_books
                                       FROM categories c ORDER BY c.name"""))).mappings().all()
    return [{**dict(r), "id": str(r["id"])} for r in rows]


@router.get("/publishers")
async def publishers(db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.execute(text("""SELECT p.id, p.name, p.slug, p.country,
                                            (SELECT count(*) FROM books b WHERE b.publisher_id = p.id AND b.is_active) AS active_books
                                       FROM publishers p ORDER BY p.name"""))).mappings().all()
    return [{**dict(r), "id": str(r["id"])} for r in rows]
