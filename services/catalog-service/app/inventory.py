"""Inventory core (BR-INV-01…16). Every function runs inside the caller's transaction and never calls the network.

Locking (BR-INV-13): reservation header first (when the operation concerns an order), then the books of the
operation with ONE `SELECT … ORDER BY id FOR UPDATE` (rows are locked in id order). Admin movements lock only the
book. Same order everywhere -> no deadlock. `books.stock_quantity` is the AVAILABLE (sellable) quantity; HELD
reservations are stock still physically in the warehouse. The ledger (inventory_logs) is append-only (trigger).
"""
import datetime as dt
import hashlib
import logging
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from bookstore_shared.errors import ApiError

log = logging.getLogger("bookstore.catalog.inventory")
REASONS = ("STOCKTAKE", "DAMAGED", "LOST", "CORRECTION")

INSERT_MOVE = text("""
INSERT INTO inventory_logs (book_id, movement_type, quantity, available_change, available_before, available_after,
                            reason_code, document_no, order_id, note, actor_type, actor_id)
VALUES (:book, :type, :qty, :change, :before, :after, :reason, :doc, :order, :note, :actor_type, :actor_id)
RETURNING id, created_at""")


async def lock_books(db: AsyncSession, ids) -> dict:
    ids = sorted({str(i) for i in ids})
    rows = (await db.execute(text("""SELECT id, title, isbn13, sale_price, stock_quantity, is_active, cover_url
                                       FROM books WHERE id = ANY(CAST(:ids AS uuid[])) ORDER BY id FOR UPDATE"""), {"ids": ids})).mappings().all()
    return {str(r["id"]): dict(r) for r in rows}


async def move(db: AsyncSession, book: dict, movement: str, quantity: int, change: int, *, reason=None, doc=None, order_id=None,
               note=None, actor: tuple = ("SYSTEM", None)) -> dict:
    before = book["stock_quantity"]
    after = before + change
    if after < 0:
        raise ApiError(422, "NEGATIVE_STOCK", "Tồn có thể bán không được âm", {"book_id": str(book["id"]), "available": before})
    if change:
        await db.execute(text("UPDATE books SET stock_quantity = :a, updated_at = now() WHERE id = :id"), {"a": after, "id": book["id"]})
    row = (await db.execute(INSERT_MOVE, {"book": book["id"], "type": movement, "qty": quantity, "change": change, "before": before,
                                          "after": after, "reason": reason, "doc": doc, "order": str(order_id) if order_id else None,
                                          "note": note, "actor_type": actor[0], "actor_id": str(actor[1]) if actor[1] else None})).one()
    book["stock_quantity"] = after
    return {"movement_id": str(row[0]), "book_id": str(book["id"]), "movement_type": movement, "quantity": quantity,
            "available_change": change, "available_before": before, "available_after": after, "created_at": row[1].isoformat()}


async def held_quantity(db: AsyncSession, book_id) -> int:
    return (await db.execute(text("""SELECT COALESCE(sum(i.quantity), 0) FROM stock_reservation_items i
                                       JOIN stock_reservations r ON r.order_id = i.order_id
                                      WHERE r.status = 'HELD' AND i.book_id = :b"""), {"b": str(book_id)})).scalar_one()


async def _one_book(db: AsyncSession, book_id) -> dict:
    books = await lock_books(db, [book_id])
    book = books.get(str(book_id))
    if book is None:
        raise ApiError(404, "BOOK_NOT_FOUND", "Sách không tồn tại")
    return book


# ------------------------------------------------------------------ admin movements (UC18, UC19)
async def receipt(db, book_id, quantity: int, document_no: str, note, admin_id) -> dict:
    book = await _one_book(db, book_id)
    return await move(db, book, "RECEIPT", quantity, quantity, doc=document_no, note=note, actor=("ADMIN", admin_id))


async def adjustment(db, book_id, change: int, reason_code: str, note: str, admin_id) -> dict:
    book = await _one_book(db, book_id)
    return await move(db, book, "ADJUSTMENT", abs(change), change, reason=reason_code, note=note, actor=("ADMIN", admin_id))


async def stocktake(db, book_id, counted_on_hand: int, note: str, admin_id) -> dict:
    """BR-INV-05: difference = counted - (available + held); counted < held -> refused."""
    book = await _one_book(db, book_id)
    held = await held_quantity(db, book_id)
    if counted_on_hand < held:
        raise ApiError(422, "BELOW_HELD", "Số đếm thực tế nhỏ hơn số đang giữ cho đơn; xử lý các đơn đang giữ trước",
                       {"held": held, "counted_on_hand": counted_on_hand})
    expected = book["stock_quantity"] + held
    diff = counted_on_hand - expected
    result = {"book_id": str(book_id), "counted_on_hand": counted_on_hand, "held": held, "available_before": book["stock_quantity"],
              "expected_on_hand": expected, "difference": diff, "movement": None}
    if diff:
        result["movement"] = await move(db, book, "ADJUSTMENT", abs(diff), diff, reason="STOCKTAKE",
                                        note=f"Kiểm kê: đếm {counted_on_hand}, sổ {expected}. {note}"[:255], actor=("ADMIN", admin_id))
    result["available_after"] = book["stock_quantity"]
    return result


# ------------------------------------------------------------------ reservations (S2, A2)
def request_hash(grouped: dict) -> str:
    canonical = ",".join(f"{bid}:{qty}" for bid, qty in sorted(grouped.items()))
    return hashlib.sha256(canonical.encode()).hexdigest()


def group_items(items) -> dict:
    grouped: dict[str, int] = {}
    for it in items:
        grouped[str(it["book_id"])] = grouped.get(str(it["book_id"]), 0) + int(it["quantity"])
    if not grouped:
        raise ApiError(422, "VALIDATION_ERROR", "Phiếu giữ kho cần ít nhất một dòng")
    bad = {b: q for b, q in grouped.items() if not 1 <= q <= 99}
    if bad:
        raise ApiError(422, "VALIDATION_ERROR", "Số lượng mỗi sách phải từ 1 đến 99", {"lines": bad})
    return grouped


async def reservation_items(db, order_id) -> list[dict]:
    rows = (await db.execute(text("""SELECT book_id, quantity, unit_price FROM stock_reservation_items WHERE order_id = :o ORDER BY book_id"""),
                             {"o": str(order_id)})).all()
    return [{"book_id": str(r[0]), "quantity": r[1], "unit_price": r[2]} for r in rows]


async def reserve(db, order_id: uuid.UUID, items) -> tuple[int, dict]:
    """BR-INV-06/07: all or nothing; same order + same content -> previous result; different content -> 409;
    RELEASED/CONSUMED (incl. a tombstone left by an early release) -> 409 RESERVATION_CLOSED."""
    grouped = group_items(items)
    h = request_hash(grouped)
    created = (await db.execute(text("""INSERT INTO stock_reservations (order_id, status, request_hash, held_at)
                                         VALUES (:o, 'HELD', :h, now()) ON CONFLICT (order_id) DO NOTHING RETURNING order_id"""),
                                {"o": str(order_id), "h": h})).first()
    if created is None:
        status, old_hash = (await db.execute(text("SELECT status, request_hash FROM stock_reservations WHERE order_id = :o FOR UPDATE"),
                                             {"o": str(order_id)})).one()
        if status != "HELD":
            raise ApiError(409, "RESERVATION_CLOSED", "Phiếu giữ kho của đơn này đã kết thúc, không giữ lại", {"status": status})
        if old_hash != h:
            raise ApiError(409, "RESERVATION_MISMATCH", "Mã đơn đã giữ kho với nội dung khác")
        return 200, {"order_id": str(order_id), "status": "HELD", "items": await reservation_items(db, order_id)}
    books = await lock_books(db, grouped.keys())
    missing = [b for b in grouped if b not in books]
    if missing:
        raise ApiError(422, "BOOK_NOT_FOUND", "Có sách không tồn tại", {"book_ids": missing})
    inactive = [b for b in grouped if not books[b]["is_active"]]
    if inactive:
        raise ApiError(409, "BOOK_INACTIVE", "Có sách đã ngừng kinh doanh", {"book_ids": inactive})
    short = [{"book_id": b, "title": books[b]["title"], "available": books[b]["stock_quantity"], "requested": q}
             for b, q in grouped.items() if books[b]["stock_quantity"] < q]
    if short:
        raise ApiError(409, "INSUFFICIENT_STOCK", "Không đủ tồn kho cho một số sách", {"lines": short})
    out = []
    for b in sorted(grouped):
        q = grouped[b]
        await move(db, books[b], "RESERVE", q, -q, order_id=order_id)
        await db.execute(text("""INSERT INTO stock_reservation_items (order_id, book_id, quantity, unit_price) VALUES (:o, :b, :q, :p)"""),
                         {"o": str(order_id), "b": b, "q": q, "p": books[b]["sale_price"]})
        out.append({"book_id": b, "quantity": q, "unit_price": books[b]["sale_price"]})
    return 201, {"order_id": str(order_id), "status": "HELD", "items": out}


async def release(db, order_id: uuid.UUID, reason: str) -> dict:
    """BR-INV-08/10: HELD -> add back exactly the held lines; RELEASED -> nothing; unknown order -> tombstone;
    CONSUMED -> refused (warning)."""
    reason = (reason or "UNSPECIFIED")[:30]
    tomb = (await db.execute(text("""INSERT INTO stock_reservations (order_id, status, is_tombstone, release_reason, released_at)
                                      VALUES (:o, 'RELEASED', true, :r, now()) ON CONFLICT (order_id) DO NOTHING RETURNING order_id"""),
                             {"o": str(order_id), "r": reason})).first()
    if tomb is not None:
        return {"order_id": str(order_id), "status": "RELEASED", "tombstone": True}
    status = (await db.execute(text("SELECT status FROM stock_reservations WHERE order_id = :o FOR UPDATE"), {"o": str(order_id)})).scalar_one()
    if status == "RELEASED":
        return {"order_id": str(order_id), "status": "RELEASED", "already_released": True}
    if status == "CONSUMED":
        log.warning("release ignored: reservation already consumed (order %s)", order_id)
        raise ApiError(409, "RESERVATION_CONSUMED", "Hàng đã bàn giao vận chuyển, không trả giữ kho")
    items = await reservation_items(db, order_id)
    books = await lock_books(db, [i["book_id"] for i in items])
    for it in items:
        await move(db, books[it["book_id"]], "RELEASE", it["quantity"], it["quantity"], order_id=order_id)
    await db.execute(text("""UPDATE stock_reservations SET status = 'RELEASED', released_at = now(), release_reason = :r, updated_at = now()
                              WHERE order_id = :o"""), {"o": str(order_id), "r": reason})
    return {"order_id": str(order_id), "status": "RELEASED", "items": items}


async def _header(db, order_id):
    return (await db.execute(text("SELECT status, delivered_at FROM stock_reservations WHERE order_id = :o FOR UPDATE"),
                             {"o": str(order_id)})).first()


async def consume(db, order_id: uuid.UUID) -> dict:
    """BR-INV-09: HELD -> CONSUMED at hand-over; available does not change (deducted once, at reserve)."""
    head = await _header(db, order_id)
    if head is None:
        raise ApiError(409, "NOT_READY", "Chưa có phiếu giữ kho cho đơn này")
    if head[0] == "CONSUMED":
        return {"order_id": str(order_id), "status": "CONSUMED", "already_consumed": True}
    if head[0] == "RELEASED":
        raise ApiError(409, "RESERVATION_CLOSED", "Phiếu giữ kho đã được trả, không tiêu thụ được")
    items = await reservation_items(db, order_id)
    books = await lock_books(db, [i["book_id"] for i in items])
    for it in items:
        await move(db, books[it["book_id"]], "CONSUME", it["quantity"], 0, order_id=order_id)
    await db.execute(text("UPDATE stock_reservations SET status = 'CONSUMED', consumed_at = now(), updated_at = now() WHERE order_id = :o"),
                     {"o": str(order_id)})
    return {"order_id": str(order_id), "status": "CONSUMED"}


async def delivered(db, order_id: uuid.UUID, when: dt.datetime) -> dict:
    """BR-INV-16: delivery time on the CONSUMED reservation, once (used by best sellers)."""
    head = await _header(db, order_id)
    if head is None or head[0] == "HELD":
        raise ApiError(409, "NOT_READY", "Phiếu chưa được tiêu thụ")
    if head[0] == "RELEASED":
        raise ApiError(409, "RESERVATION_CLOSED", "Phiếu giữ kho đã được trả")
    if head[1] is not None:
        return {"order_id": str(order_id), "delivered_at": head[1].isoformat(), "already_recorded": True}
    returned = (await db.execute(text("SELECT count(*) FROM stock_reservation_items WHERE order_id = :o AND return_restock_qty IS NOT NULL"),
                                 {"o": str(order_id)})).scalar_one()
    if returned:
        raise ApiError(409, "ALREADY_RETURNED", "Đơn hoàn hàng không có thời điểm giao")
    await db.execute(text("UPDATE stock_reservations SET delivered_at = :d, updated_at = now() WHERE order_id = :o"),
                     {"o": str(order_id), "d": when})
    return {"order_id": str(order_id), "delivered_at": when.isoformat()}


async def return_inspection(db, order_id: uuid.UUID, lines) -> dict:
    """BR-INV-11: per line restock + write-off = consumed quantity, once per line (UNIQUE ledger index as backstop)."""
    head = await _header(db, order_id)
    if head is None or head[0] == "HELD":
        raise ApiError(409, "NOT_READY", "Đơn chưa bàn giao vận chuyển")
    if head[0] == "RELEASED":
        raise ApiError(409, "RESERVATION_CLOSED", "Phiếu giữ kho đã được trả")
    if head[1] is not None:
        raise ApiError(409, "ALREADY_DELIVERED", "Đơn đã giao thành công, không nhập hàng hoàn")
    items = {r[0]: r for r in (await db.execute(text("""SELECT book_id::text, quantity, return_restock_qty, return_write_off_qty
                                                          FROM stock_reservation_items WHERE order_id = :o"""), {"o": str(order_id)})).all()}
    seen, todo = set(), []
    for ln in lines:
        b, restock, write_off = str(ln["book_id"]), int(ln["restock_qty"]), int(ln["write_off_qty"])
        if b not in items or b in seen or restock < 0 or write_off < 0 or restock + write_off != items[b][1]:
            raise ApiError(422, "QUANTITY_MISMATCH", "Số bán được + số hỏng phải bằng số đã xuất của đúng dòng đơn",
                           {"book_id": b, "consumed": items[b][1] if b in items else None})
        seen.add(b)
        if items[b][2] is not None:
            if (items[b][2], items[b][3]) != (restock, write_off):
                raise ApiError(409, "ALREADY_INSPECTED", "Dòng này đã được kiểm hàng hoàn với số khác", {"book_id": b})
            continue
        todo.append((b, restock, write_off))
    books = await lock_books(db, [t[0] for t in todo])
    for b, restock, write_off in todo:
        if restock:
            await move(db, books[b], "RETURN_RESTOCK", restock, restock, order_id=order_id)
        if write_off:
            await move(db, books[b], "RETURN_WRITE_OFF", write_off, 0, order_id=order_id)
        await db.execute(text("""UPDATE stock_reservation_items SET return_restock_qty = :r, return_write_off_qty = :w
                                  WHERE order_id = :o AND book_id = :b"""), {"r": restock, "w": write_off, "o": str(order_id), "b": b})
    return {"order_id": str(order_id), "inspected": [t[0] for t in todo], "already_inspected": sorted(seen - {t[0] for t in todo})}
