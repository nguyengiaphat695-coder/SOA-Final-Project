"""Order side of S7/S8 and return inspection."""
from sqlalchemy import text

from app import events, orders
from app.saga import ORDER_COLUMNS
from bookstore_shared.errors import ApiError


async def transition(db, order, status, payment_status, *, delivered_at=None, actor=None):
    row = (await db.execute(text(f"""
        UPDATE orders SET status=:s, payment_status=:payment, delivered_at=:delivered, updated_at=now()
        WHERE id=:o RETURNING {ORDER_COLUMNS}
    """), {"s": status, "payment": payment_status, "delivered": delivered_at, "o": order["id"]})).mappings().one()
    await db.execute(text("""
        INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, actor_id, reason)
        VALUES (:o,:old,:s,:type,:actor,:reason)
    """), {"o": order["id"], "old": order["status"], "s": status, "type": "ADMIN" if actor else "SYSTEM",
           "actor": actor, "reason": "Kiểm tra hàng hoàn" if actor else "Vận chuyển mô phỏng"})
    return row


async def handover(db, order_id):
    async with db.begin():
        order = await orders._load(db, order_id, lock=True)
        if order and order["status"] == "SHIPPING":
            return {"accepted": True}
        if (not order or order["status"] != "PROCESSING"
                or (order["payment_method"] == "VNPAY" and order["payment_status"] != "PAID")):
            raise ApiError(409, "ORDER_NOT_HANDOVERABLE", "Đơn chưa đủ điều kiện bàn giao")
        row = await transition(db, order, "SHIPPING", order["payment_status"])
        rid = str(await events.reservation_id(db, row))
        await events.emit(db, order_id, "CONSUME_RESERVATION", "catalog", {"reservation_id": rid})
        await events.emit(db, order_id, "SHIPMENT_HANDED_OVER", "notification", events.mail(row, "SHIPMENT_HANDED_OVER"))
        return {"accepted": True}


async def shipping_event(db, order_id, body):
    async with db.begin():
        order = await orders._load(db, order_id, lock=True)
        if order and (order["status"] == body.type or (body.type == "RETURNING" and order["status"] == "RETURNED")):
            return {"status": body.type, "occurred_at": order["delivered_at"] or body.occurred_at}
        if not order or order["status"] != "SHIPPING":
            raise ApiError(409, "INVALID_STATE", "Đơn không còn trong quá trình giao")
        delivered = body.type == "DELIVERED"
        is_cod = order["payment_method"] == "COD"
        row = await transition(db, order, body.type, "PAID" if delivered and is_cod else order["payment_status"],
                               delivered_at=body.occurred_at if delivered else None)
        if delivered:
            when = row["delivered_at"].isoformat()
            if is_cod:
                await events.emit(db, order_id, "COLLECT_COD", "payment", {"order_id": str(order_id), "collected_at": when})
            rid = str(await events.reservation_id(db, row))
            await events.emit(db, order_id, "MARK_DELIVERED", "catalog", {"reservation_id": rid, "delivered_at": when})
        return {"status": body.type, "occurred_at": body.occurred_at}


async def inspect_return(db, order_id, lines, actor):
    async with db.begin():
        order = await orders._load(db, order_id, lock=True)
        orders._visible(order, None, admin=True)
        if order["status"] != "RETURNING":
            raise ApiError(409, "NOT_RETURNING", "Đơn không còn chờ kiểm tra hàng hoàn")
        quantities = dict((await db.execute(text(
            "SELECT book_id,quantity FROM order_items WHERE order_id=:o"
        ), {"o": order_id})).all())
        submitted = {line.book_id: line.restock_qty + line.write_off_qty for line in lines}
        if len(submitted) != len(lines) or submitted != quantities:
            raise ApiError(422, "QUANTITY_MISMATCH", "Kiểm đủ mỗi dòng và số lượng sách của đơn")
        for line in lines:
            await db.execute(text("""
                UPDATE order_items SET return_restock_qty=:restock,return_write_off_qty=:write_off
                WHERE order_id=:o AND book_id=:book
            """), {"o": order_id, "book": line.book_id, "restock": line.restock_qty, "write_off": line.write_off_qty})
        is_cod = order["payment_method"] == "COD"
        counted = order["counted_attempt_id"]
        if not is_cod and counted is None:
            raise ApiError(409, "PAYMENT_NOT_READY", "Đơn VNPay chưa có lần thử được tính")
        row = await transition(db, order, "RETURNED", "VOID" if is_cod else "REFUND_PENDING", actor=actor)
        rid = str(await events.reservation_id(db, row))
        await events.emit(db, order_id, "RETURN_INSPECTION", "catalog",
                          {"reservation_id": rid, "lines": [line.model_dump(mode="json") for line in lines]})
        await events.emit(db, order_id, "RETURNED_SHIPMENT", "shipping", {"order_id": str(order_id)})
        if is_cod:
            await events.emit(db, order_id, "CANCEL_COD", "payment", {"order_id": str(order_id), "reason": "DELIVERY_FAILED"})
        else:
            await orders.request_refund(db, row, counted, row["counted_attempt_amount"], "COUNTED",
                                        "DELIVERY_FAILED", "ADMIN", actor)
        return orders.order_view(row)
