"""Order reads (UC13, UC21), cancellation (UC14, UC21 part of P6-04, BR-CAN) and start of packing (BR-ORD-05).

Every state change locks the order row and checks the source state in the same transaction (BR-ORD-04), writes a
history row (BR-ORD-03) and its outbox events in that transaction (BR-CAN-03). Cancellation never records a refund
as done: it writes the refund REQUEST (order_refund_requests) + the outbox command; Payment completes it (P6-05/06).
"""
from sqlalchemy import text

from app import events, vouchers
from app.saga import ORDER_COLUMNS
from bookstore_shared.errors import ApiError

CUSTOMER_REASONS = {"CHANGED_MIND": "Đổi ý", "ORDERED_BY_MISTAKE": "Đặt nhầm", "CHANGE_ADDRESS": "Muốn đổi địa chỉ", "OTHER": "Lý do khác"}
CUSTOMER_CANCELLABLE = {"PENDING_PAYMENT", "CONFIRMED"}
ADMIN_CANCELLABLE = {"PENDING_PAYMENT", "CONFIRMED", "PROCESSING"}


def _iso(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


def order_view(row) -> dict:
    d = {k: _iso(v) for k, v in dict(row).items()}
    for k in ("id", "user_id", "counted_attempt_id"):
        d[k] = str(d[k]) if d.get(k) else None
    d["total"] = d.get("total_amount")
    return d


def _visible(o, owner, *, admin: bool) -> None:
    """Use the same 404 for missing, non-owned and hidden customer orders (G-05, BR-CHK-08)."""
    if (o is None or (owner is not None and str(o["user_id"]) != str(owner))
            or (not admin and o["status"] in ("FAILED", "CREATING"))):
        raise ApiError(404, "ORDER_NOT_FOUND", "Đơn hàng không tồn tại")


async def _load(db, order_id, *, lock=False):
    return (await db.execute(text(f"SELECT {ORDER_COLUMNS} FROM orders WHERE id = :o" + (" FOR UPDATE" if lock else "")),
                             {"o": str(order_id)})).mappings().first()


async def detail(db, order_id, *, owner=None, admin=False) -> dict:
    async with db.begin():
        o = await _load(db, order_id)
        _visible(o, owner, admin=admin)
        items = (await db.execute(text("""SELECT book_id, title_snapshot, isbn_snapshot, authors_snapshot, cover_url_snapshot, unit_price,
                                                 quantity, line_total, return_restock_qty, return_write_off_qty
                                            FROM order_items WHERE order_id = :o ORDER BY title_snapshot"""), {"o": str(order_id)})).mappings().all()
        history = (await db.execute(text("""SELECT from_status, to_status, actor_type, reason, created_at FROM order_status_history
                                             WHERE order_id = :o ORDER BY id"""), {"o": str(order_id)})).mappings().all()
        voucher = (await db.execute(text("""SELECT voucher_code, discount_type, discount_value, max_discount, discount_amount, status
                                             FROM voucher_redemptions WHERE order_id = :o"""), {"o": str(order_id)})).mappings().first()
        refunds = (await db.execute(text("""SELECT attempt_id, attempt_role, reason, amount, status, requested_at, completed_at
                                             FROM order_refund_requests WHERE order_id = :o ORDER BY requested_at"""), {"o": str(order_id)})).mappings().all()
    out = {"order": order_view(o),
           "items": [{**{k: _iso(v) for k, v in dict(i).items()}, "book_id": str(i["book_id"])} for i in items],
           "history": [{k: _iso(v) for k, v in dict(h).items()} for h in history],
           "voucher": dict(voucher) if voucher else None,
           "refund_requests": [{**{k: _iso(v) for k, v in dict(r).items()}, "attempt_id": str(r["attempt_id"])} for r in refunds],
           "shipment": None, "payment": {"method": o["payment_method"], "status": o["payment_status"]}}
    if admin:
        out["outbox"] = [dict(r) | {"created_at": _iso(r["created_at"])} for r in (await _outbox(db, order_id))]
    return out


async def _outbox(db, order_id):
    async with db.begin():
        return (await db.execute(text("""SELECT aggregate_seq, event_type, destination, status, attempts, last_error, created_at
                                           FROM outbox_events WHERE aggregate_type = 'ORDER' AND aggregate_id = :o ORDER BY aggregate_seq"""),
                                 {"o": str(order_id)})).mappings().all()


async def list_orders(db, *, user_id=None, status=None, page=1, size=20, admin=False, queue=None, q=None) -> dict:
    where, params = [], {"lim": size, "off": (page - 1) * size}
    if user_id is not None:
        where.append("user_id = :u")
        params["u"] = str(user_id)
    if not admin:
        where.append("status NOT IN ('FAILED','CREATING')")          # BR-CHK-08
    if status:
        where.append("status = :s")
        params["s"] = status
    if queue == "to_pack":
        where.append("status = 'CONFIRMED'")
    elif queue == "failed":
        where.append("status = 'FAILED'")
    elif queue == "returning":
        where.append("status = 'RETURNING'")
    if q:
        where.append("order_code ILIKE :q")
        params["q"] = f"%{q.strip()}%"
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    async with db.begin():
        total = (await db.execute(text(f"SELECT count(*) FROM orders{clause}"), params)).scalar_one()
        rows = (await db.execute(text(f"""SELECT {ORDER_COLUMNS}, (SELECT count(*) FROM order_items i WHERE i.order_id = orders.id) AS item_lines
                                           FROM orders{clause} ORDER BY created_at DESC LIMIT :lim OFFSET :off"""), params)).mappings().all()
    return {"items": [order_view(r) for r in rows], "page": page, "size": size, "total": total}


async def cancel(db, order_id, *, actor_type: str, actor_id, reason_code: str | None = None, note: str | None = None, owner=None) -> dict:
    """BR-CAN table; outbox order: release stock -> cancel shipment -> cancel COD / request refund -> ORDER_CANCELLED mail."""
    async with db.begin():
        o = await _load(db, order_id, lock=True)
        _visible(o, owner, admin=False)
        o = dict(o)
        if o["status"] == "CANCELLED":
            raise ApiError(409, "ALREADY_CANCELLED", "Đơn hàng đã hủy trước đó")
        allowed = CUSTOMER_CANCELLABLE if actor_type == "CUSTOMER" else ADMIN_CANCELLABLE
        if o["status"] not in allowed:
            raise ApiError(409, "NOT_CANCELLABLE", f"Không thể hủy đơn ở trạng thái {o['status']}", {"status": o["status"]})
        if actor_type == "CUSTOMER":
            code, text_note = "CUSTOMER_REQUEST", CUSTOMER_REASONS[reason_code] + (f": {note}" if note else "")
        else:
            code, text_note = "ADMIN_REQUEST", note
        o = await cancel_locked(db, o, code, text_note, actor_type, actor_id)
    return order_view(o)


async def request_refund(db, order, attempt_id, amount, role, reason, actor_type, actor_id=None, note=None):
    """Record and enqueue an obligation only on the first request per attempt."""
    order_id = order["id"]
    inserted = (await db.execute(text("""
        INSERT INTO order_refund_requests (attempt_id,order_id,attempt_role,reason,amount)
        VALUES (:a,:o,:role,:reason,:amount) ON CONFLICT (attempt_id) DO NOTHING RETURNING attempt_id
    """), {"a": attempt_id, "o": order_id, "role": role, "reason": reason, "amount": amount})).first()
    if inserted is None:
        return False
    await events.emit(db, order_id, "REQUEST_REFUND", "payment", {
        "attempt_id": str(attempt_id), "order_id": str(order_id), "role": role, "reason": reason,
        "requested_by": actor_type, "requested_by_id": str(actor_id) if actor_id else None, "note": note,
    })
    mail = events.mail(order, "REFUND_REQUESTED")
    mail["event_key"] += f":{attempt_id}"
    mail["template_data"]["total"] = amount
    await events.emit(db, order_id, "REFUND_REQUESTED", "notification", mail)
    return True


async def cancel_locked(db, order, code, note, actor_type, actor_id=None):
    """Shared cancellation under the order lock, including UC30 expiry."""
    order_id, old_status = order["id"], order["status"]
    was_confirmed = old_status in ("CONFIRMED", "PROCESSING")
    paid_vnpay = order["payment_method"] == "VNPAY" and order["counted_attempt_id"] is not None
    description = (note or "")[:500]
    row = (await db.execute(text(f"""
        UPDATE orders SET status='CANCELLED',cancel_reason_code=:code,cancel_note=:note,
          payment_status=:payment,updated_at=now()
        WHERE id=:o AND status=:old RETURNING {ORDER_COLUMNS}
    """), {"code": code, "note": description, "payment": "REFUND_PENDING" if paid_vnpay else "VOID",
           "o": order_id, "old": old_status})).mappings().one()
    await db.execute(text("""
        INSERT INTO order_status_history (order_id,from_status,to_status,actor_type,actor_id,reason)
        VALUES (:o,:old,'CANCELLED',:actor,:id,:reason)
    """), {"o": order_id, "old": old_status, "actor": actor_type, "id": actor_id, "reason": description or code})
    await vouchers.release(db, order_id)
    rid = await events.reservation_id(db, row)
    await events.emit(db, order_id, "RELEASE_RESERVATION", "catalog", {"reservation_id": str(rid), "reason": "ORDER_CANCELLED"})
    if was_confirmed:
        await events.emit(db, order_id, "CANCEL_SHIPMENT", "shipping", {"order_id": str(order_id)})
    if row["payment_method"] == "COD" and was_confirmed:
        await events.emit(db, order_id, "CANCEL_COD", "payment", {"order_id": str(order_id), "reason": "ORDER_CANCELLED"})
    if paid_vnpay:
        await request_refund(db, row, row["counted_attempt_id"], row["counted_attempt_amount"], "COUNTED",
                             "ORDER_CANCELLED", actor_type, actor_id, description)
    await events.emit(db, order_id, "ORDER_CANCELLED", "notification", events.mail(row, "ORDER_CANCELLED"))
    return row


async def start_processing(db, order_id, admin_id) -> dict:
    """BR-ORD-05: CONFIRMED -> PROCESSING; a VNPay order must be paid."""
    async with db.begin():
        o = await _load(db, order_id, lock=True)
        if o is None:
            raise ApiError(404, "ORDER_NOT_FOUND", "Đơn hàng không tồn tại")
        if o["payment_method"] == "VNPAY" and o["payment_status"] != "PAID":
            raise ApiError(409, "NOT_PAID", "Đơn VNPay chưa thanh toán, chưa thể đóng gói")
        if o["status"] != "CONFIRMED":
            raise ApiError(409, "INVALID_STATE", f"Không thể đóng gói đơn ở trạng thái {o['status']}")
        o = (await db.execute(text(f"""UPDATE orders SET status = 'PROCESSING', updated_at = now() WHERE id = :o AND status = 'CONFIRMED'
                                        RETURNING {ORDER_COLUMNS}"""), {"o": str(order_id)})).mappings().one()
        await db.execute(text("""INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, actor_id, reason)
                                 VALUES (:o, 'CONFIRMED', 'PROCESSING', 'ADMIN', :a, 'Bắt đầu đóng gói')"""), {"o": str(order_id), "a": str(admin_id)})
    return order_view(o)


async def summary(db, period) -> dict:
    async with db.begin():
        counts = (await db.execute(text("""
            SELECT (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day, status, count(*) AS count,
                   COALESCE(sum(total_amount) FILTER (WHERE status IN ('CONFIRMED','PROCESSING','SHIPPING')), 0) AS open_value
            FROM orders
            WHERE (CAST(:start AS timestamptz) IS NULL OR created_at >= :start)
              AND (CAST(:end AS timestamptz) IS NULL OR created_at < :end)
            GROUP BY day, status ORDER BY day, status
        """), period)).all()
        revenue = (await db.execute(text("""
            SELECT COALESCE(sum(total_amount), 0) AS delivered_revenue,
                   COALESCE(sum(subtotal - discount_amount), 0) AS delivered_goods,
                   COALESCE(sum(shipping_fee), 0) AS delivered_shipping
            FROM orders WHERE status = 'DELIVERED'
              AND (CAST(:start AS timestamptz) IS NULL OR delivered_at >= :start)
              AND (CAST(:end AS timestamptz) IS NULL OR delivered_at < :end)
        """), period)).mappings().one()
        backlog = (await db.execute(text("""SELECT destination, count(*), min(created_at) FROM outbox_events WHERE status = 'PENDING'
                                             GROUP BY destination"""))).all()
    by_status, by_day = {}, {}
    for day, status, count, _ in counts:
        by_status[status] = by_status.get(status, 0) + count
        by_day.setdefault(day.isoformat(), {})[status] = count
    return {"orders_by_status": by_status, "orders_by_day": by_day,
            **{key: int(amount) for key, amount in revenue.items()},
            "open_orders_value": sum(int(row.open_value) for row in counts),
            "outbox_pending": {d: {"count": n, "oldest": _iso(t)} for d, n, t in backlog}}
