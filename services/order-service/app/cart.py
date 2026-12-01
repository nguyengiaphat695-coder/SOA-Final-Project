"""Cart (BR-CART). One persistent cart per customer; it never holds stock. Prices and stock always come from Catalog
(S1) at read time; a line that is not OK stays visible, is excluded from the subtotal and blocks checkout."""
from sqlalchemy import text

from app import clients
from bookstore_shared.errors import ApiError

MAX_QTY = 99


async def get_or_create_cart(conn, user_id) -> dict:
    row = (await conn.execute(text("""INSERT INTO carts (user_id) VALUES (:u) ON CONFLICT (user_id) DO NOTHING
                                       RETURNING id, checkout_order_id"""), {"u": str(user_id)})).mappings().first()
    if row is None:
        row = (await conn.execute(text("SELECT id, checkout_order_id FROM carts WHERE user_id = :u"), {"u": str(user_id)})).mappings().one()
    return dict(row)


async def cart_lines(conn, user_id) -> tuple[dict | None, list[dict]]:
    cart = (await conn.execute(text("SELECT id, checkout_order_id FROM carts WHERE user_id = :u"), {"u": str(user_id)})).mappings().first()
    if cart is None:
        return None, []
    rows = (await conn.execute(text("SELECT book_id::text, quantity FROM cart_items WHERE cart_id = :c ORDER BY created_at, book_id"),
                               {"c": cart["id"]})).all()
    return dict(cart), [{"book_id": r[0], "quantity": r[1]} for r in rows]


def line_status(book: dict | None, qty: int) -> str:
    if book is None or not book["is_active"]:
        return "INACTIVE"
    if book["available"] <= 0:
        return "OUT_OF_STOCK"
    if qty > book["available"]:
        return "INSUFFICIENT"
    return "OK"


def priced(lines: list[dict], books: dict) -> dict:
    items, subtotal, ready = [], 0, bool(lines)
    for l in lines:
        b = books.get(l["book_id"])
        st = line_status(b, l["quantity"])
        price = b["sale_price"] if b else None
        line_total = price * l["quantity"] if (price is not None and st == "OK") else 0
        if st == "OK":
            subtotal += line_total
        else:
            ready = False
        items.append({"book_id": l["book_id"], "quantity": l["quantity"], "line_status": st, "unit_price": price, "line_total": line_total,
                      "available": b["available"] if b else 0,
                      "book": {"title": b["title"], "isbn13": b["isbn13"], "cover_url": b["cover_url"], "authors": b.get("authors", []),
                               "is_active": b["is_active"]} if b else None})
    return {"items": items, "subtotal": subtotal, "total_items": sum(l["quantity"] for l in lines), "checkout_ready": ready}


async def view(db, user_id) -> dict:
    async with db.begin():
        cart, lines = await cart_lines(db, user_id)
    try:
        books = await clients.lookup_books([l["book_id"] for l in lines])
    except clients.Unavailable:
        raise ApiError(503, "CATALOG_UNAVAILABLE", "Không lấy được giá hiện hành; giỏ hiển thị không giá, chưa thể đặt hàng",
                       {"items": [{**l, "unit_price": None, "line_status": "UNKNOWN"} for l in lines]})
    out = priced(lines, books)
    out["checkout_in_progress"] = bool(cart and cart["checkout_order_id"])
    return out


async def _book_or_error(book_id: str) -> dict:
    try:
        books = await clients.lookup_books([book_id])
    except clients.Unavailable:
        raise ApiError(503, "CATALOG_UNAVAILABLE", "Danh mục sách tạm thời gián đoạn, vui lòng thử lại")
    b = books.get(book_id)
    if b is None:
        raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")
    if not b["is_active"]:
        raise ApiError(409, "BOOK_INACTIVE", "Sách đã ngừng kinh doanh")
    return b


def _check_qty(b: dict, qty: int) -> None:
    limit = min(b["available"], MAX_QTY)
    if qty > limit:
        raise ApiError(409, "INSUFFICIENT_STOCK", f"Chỉ có thể đặt tối đa {limit} cuốn", {"available": b["available"], "max": limit})


async def add(db, user_id, book_id: str, qty: int) -> None:
    """BR-CART-02: ACTIVE book, 1 <= total quantity <= min(available, 99); adding again accumulates and is re-checked."""
    b = await _book_or_error(book_id)                       # network call outside any transaction
    async with db.begin():
        cart = await get_or_create_cart(db, user_id)
        current = (await db.execute(text("SELECT quantity FROM cart_items WHERE cart_id = :c AND book_id = :b FOR UPDATE"),
                                    {"c": cart["id"], "b": book_id})).scalar_one_or_none() or 0
        _check_qty(b, current + qty)
        await db.execute(text("""INSERT INTO cart_items (cart_id, book_id, quantity) VALUES (:c, :b, :q)
                                 ON CONFLICT (cart_id, book_id) DO UPDATE SET quantity = cart_items.quantity + :q, updated_at = now()"""),
                         {"c": cart["id"], "b": book_id, "q": qty})
        await db.execute(text("UPDATE carts SET updated_at = now() WHERE id = :c"), {"c": cart["id"]})


async def set_quantity(db, user_id, book_id: str, qty: int) -> None:
    b = await _book_or_error(book_id)
    _check_qty(b, qty)
    async with db.begin():
        res = await db.execute(text("""UPDATE cart_items SET quantity = :q, updated_at = now()
                                        WHERE book_id = :b AND cart_id = (SELECT id FROM carts WHERE user_id = :u)"""),
                               {"q": qty, "b": book_id, "u": str(user_id)})
        if res.rowcount == 0:
            raise ApiError(404, "CART_ITEM_NOT_FOUND", "Sách không có trong giỏ")


async def remove(db, user_id, book_id: str) -> None:
    async with db.begin():
        res = await db.execute(text("""DELETE FROM cart_items WHERE book_id = :b AND cart_id = (SELECT id FROM carts WHERE user_id = :u)"""),
                               {"b": book_id, "u": str(user_id)})
        if res.rowcount == 0:
            raise ApiError(404, "CART_ITEM_NOT_FOUND", "Sách không có trong giỏ")
