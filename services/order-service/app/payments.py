"""Apply Payment evidence to Order under the same lock as cancellation."""
import asyncio
from contextlib import suppress
from datetime import timedelta
import logging
from uuid import UUID

from sqlalchemy import text

from app import clients, events, orders
from app.saga import ORDER_COLUMNS
from bookstore_shared.errors import ApiError

EVIDENCE = {"IPN", "QUERYDR", "ADMIN"}
OPEN = {"PENDING", "UNCERTAIN"}
MONEY = {"PAID", "REFUND_PENDING", "REFUNDED"}
logger = logging.getLogger(__name__)


async def record_paid_attempt(db, order, attempt_id, amount, evidence):
    """Callers hold SELECT FOR UPDATE on the order. Only Payment supplies evidence."""
    if order["payment_method"] != "VNPAY" or amount != order["total_amount"] or evidence not in EVIDENCE:
        raise ApiError(422, "INVALID_PAYMENT_EVIDENCE", "Bằng chứng hoặc số tiền không khớp với đơn")
    attempt_id = UUID(str(attempt_id))
    order_id = order["id"]
    counted = order["counted_attempt_id"]
    if counted == attempt_id:
        return "ALREADY_COUNTED"
    if counted is not None or order["status"] in {"CANCELLED", "FAILED"}:
        reason = "DUPLICATE_PAYMENT" if counted is not None else "LATE_PAYMENT"
        inserted = await orders.request_refund(db, order, attempt_id, amount, "EXCESS", reason, "SYSTEM")
        if inserted and counted is None:
            await db.execute(text("UPDATE orders SET payment_status='REFUND_PENDING',updated_at=now() WHERE id=:o"), {"o": order_id})
        return "EXCESS_REFUND_REQUESTED" if inserted else "ALREADY_REQUESTED"
    if order["status"] != "PENDING_PAYMENT":
        raise ApiError(409, "NOT_READY", "Đơn chưa sẵn sàng ghi nhận tiền")
    row = (await db.execute(text(f"""
        UPDATE orders SET status='CONFIRMED',payment_status='PAID',counted_attempt_id=:attempt,counted_attempt_amount=:amount,
                          updated_at=now()
        WHERE id=:o AND status='PENDING_PAYMENT' AND counted_attempt_id IS NULL RETURNING {ORDER_COLUMNS}
    """), {"o": order_id, "attempt": attempt_id, "amount": amount})).mappings().one()
    await db.execute(text("""
        UPDATE voucher_redemptions SET status='USED',used_at=now() WHERE order_id=:o AND status='RESERVED'
    """), {"o": order_id})
    await db.execute(text("""
        INSERT INTO order_status_history (order_id,from_status,to_status,actor_type,reason)
        VALUES (:o,'PENDING_PAYMENT','CONFIRMED','SYSTEM',:reason)
    """), {"o": order_id, "reason": f"VNPay {evidence}"})
    units = (await db.execute(text("SELECT coalesce(sum(quantity),0) FROM order_items WHERE order_id=:o"),
                              {"o": order_id})).scalar_one()
    await events.create_shipment(db, row, units)
    await events.emit(db, order_id, "PAYMENT_CONFIRMED", "notification", events.mail(row, "PAYMENT_CONFIRMED"))
    return "COUNTED"


async def receive(db, order_id, event):
    async with db.begin():
        order = await orders._load(db, order_id, lock=True)
        if not order or (event.order_id is not None and event.order_id != order_id):
            raise ApiError(409, "NOT_READY", "Không tìm thấy đơn của sự kiện thanh toán")
        if event.type == "REFUND_COMPLETED":
            return {"result": await complete_refund(db, order, event)}
        if event.type != "ATTEMPT_PAID":
            return {"result": "ACKNOWLEDGED"}
        return {"result": await record_paid_attempt(db, order, event.attempt_id, event.amount, event.evidence)}


async def complete_refund(db, order, event):
    if event.evidence != "ADMIN" or event.refund_id is None:
        raise ApiError(422, "INVALID_PAYMENT_EVIDENCE", "Thiếu bằng chứng hoàn tiền từ Admin")
    args = {"a": event.attempt_id, "o": order["id"], "at": event.occurred_at, "amount": event.amount}
    request = (await db.execute(text("""
        SELECT amount,status FROM order_refund_requests WHERE attempt_id=:a AND order_id=:o
    """), args)).mappings().first()
    if request is None or request["amount"] != event.amount:
        raise ApiError(409, "NOT_READY", "Yêu cầu hoàn tiền chưa khớp với đơn")
    if request["status"] == "COMPLETED":
        return "ALREADY_COMPLETED"
    await db.execute(text("""
        UPDATE order_refund_requests SET status='COMPLETED',completed_at=:at WHERE attempt_id=:a AND order_id=:o
    """), args)
    await db.execute(text("""
        UPDATE orders SET payment_status='REFUNDED',updated_at=now()
        WHERE id=:o AND (counted_attempt_id=:a OR (counted_attempt_id IS NULL AND NOT EXISTS (
            SELECT 1 FROM order_refund_requests WHERE order_id=:o AND status='REQUESTED'
        )))
    """), args)
    mail = events.mail(order, "REFUND_COMPLETED")
    mail["event_key"] += f":{event.attempt_id}"
    mail["template_data"]["total"] = event.amount
    await events.emit(db, order["id"], "REFUND_COMPLETED", "notification", mail)
    return "COMPLETED"


async def retry(db, order_id, user_id, key, ip):
    async with db.begin():
        row = await orders._load(db, order_id)
        orders._visible(row, user_id, admin=False)
        if row["payment_method"] != "VNPAY" or row["payment_deadline_at"] is None:
            raise ApiError(409, "ORDER_NOT_PAYABLE", "Đơn không thể thanh toán qua VNPay")
    try:
        result = await clients.create_payment_attempt(dict(row), ip, f"pay:{key}")
    except clients.Unavailable as exc:
        raise ApiError(503, "PAYMENT_UNAVAILABLE", "Tạm thời không thể kết nối Payment") from exc
    if result.status not in (200, 201):
        error = result.body.get("error") or {}
        raise ApiError(result.status, result.code or "PAYMENT_UNAVAILABLE", error.get("message") or "Không thể tạo lần thử")
    async with db.begin():
        payable = (await db.execute(text("""
            SELECT status='PENDING_PAYMENT' AND payment_deadline_at > clock_timestamp() FROM orders WHERE id=:o
        """), {"o": order_id})).scalar_one()
    if not payable:
        if not result.body.get("replayed"):
            raise ApiError(409, "ORDER_NOT_PAYABLE", "Đơn đã đóng hoặc quá hạn")
        result.body["payment_url"] = None
    return result.status, result.body


def _verify_snapshot(snapshot, order):
    """Reject inconsistent S5 as unavailable, including a non-countable paid_attempt_id."""
    try:
        if UUID(snapshot["order_id"]) != order["id"]:
            return None
        rows = snapshot["attempts"]
        ids = {UUID(row["attempt_id"]) for row in rows}
        if len(ids) != len(rows) or any(type(row["amount"]) is not int or row["amount"] != order["total_amount"] for row in rows):
            return None
        for row in rows:
            if row["status"] not in OPEN | MONEY | {"FAILED", "EXPIRED"}:
                return None
            countable = row["status"] == "PAID" and row["evidence"] in EVIDENCE and bool(row["paid_at"])
            if countable is not row["countable"] or (row["status"] in MONEY) is not row["money_received"]:
                return None
        selected = next((row for row in rows if row["countable"]), None)
        if (snapshot["has_paid"] is any(row["money_received"] for row in rows)
                and snapshot["open_count"] == sum(row["status"] in OPEN for row in rows)
                and snapshot["paid_attempt_id"] == (selected["attempt_id"] if selected else None)):
            return rows, selected
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    return None


async def expire_order(db_factory, order_id):
    """Network first. Re-read and lock Order before interpreting the result of S5."""
    try:
        answer = await clients.reconcile_payment(order_id)
        snapshot = answer.body if answer.status == 200 else None
    except clients.Unavailable:
        snapshot = None
    async with db_factory() as db, db.begin():
        order = await orders._load(db, order_id, lock=True)
        if order is None or order["status"] != "PENDING_PAYMENT" or order["payment_method"] != "VNPAY":
            return
        now = (await db.execute(text("SELECT clock_timestamp()"))).scalar_one()
        if order["payment_deadline_at"] is None or now < order["payment_deadline_at"]:
            return
        checked = _verify_snapshot(snapshot, order)
        if checked is None:
            logger.warning("S5 unavailable or inconsistent for order %s", order_id)
        elif checked[1] is not None:
            picked = checked[1]
            await record_paid_attempt(db, order, picked["attempt_id"], picked["amount"], picked["evidence"])
            return
        if now < order["payment_deadline_at"] + timedelta(minutes=5):
            return
        reason = "PAYMENT_UNCONFIRMED"
        if checked is not None:
            rows, _ = checked
            if rows and all(row["status"] in {"FAILED", "EXPIRED"} for row in rows):
                reason = "PAYMENT_EXPIRED"
            elif not rows:
                migrated = (await db.execute(text("""
                    SELECT EXISTS (SELECT FROM order_status_history WHERE order_id=:o
                                   AND from_status IS NULL AND reason LIKE 'MIGRATION%')
                """), {"o": order_id})).scalar_one()
                if not migrated:
                    reason = "PAYMENT_EXPIRED"
        await orders.cancel_locked(db, order, reason, None, "SYSTEM")


async def expiry_loop(db_factory, stop):
    async def expire_one(order_id):
        try:
            await expire_order(db_factory, order_id)
        except Exception:
            logger.warning("Payment expiry failed for order %s", order_id)

    while not stop.is_set():
        try:
            async with db_factory() as db, db.begin():
                ids = (await db.execute(text("""
                    SELECT id FROM orders WHERE status='PENDING_PAYMENT'
                      AND payment_deadline_at <= clock_timestamp()
                    ORDER BY payment_deadline_at,id LIMIT 32
                """))).scalars().all()
            for start in range(0, len(ids), 8):
                if stop.is_set():
                    break
                await asyncio.gather(*(expire_one(order_id) for order_id in ids[start:start+8]))
        except Exception:
            logger.warning("Payment expiry scan failed; retrying")
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=5)
