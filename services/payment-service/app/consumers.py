"""Order outbox consumers. Each route commits before returning success."""
from sqlalchemy import text

from app import attempts
from bookstore_shared.errors import ApiError


async def create_cod(db, body):
    async with db.begin():
        await attempts.lock(db, f"cod:{body.order_id}")
        args = {"o": body.order_id, "code": body.order_code, "user": body.user_id, "amount": body.amount}
        row = (await db.execute(text("""
            INSERT INTO cod_records (order_id,order_code,user_id,amount,status)
            VALUES (:o,:code,:user,:amount,'COD_PENDING') ON CONFLICT (order_id) DO NOTHING RETURNING *
        """), args)).mappings().first()
        if row:
            await attempts.log(db, "COD_EVENT", cod_id=row["id"], note="CREATE_COD")
            return 201, {"cod_id": row["id"], "status": row["status"]}
        existing = (await db.execute(text("SELECT * FROM cod_records WHERE order_id=:o"), args)).mappings().one()
        if not existing["is_tombstone"] and (existing["order_code"], existing["user_id"], existing["amount"]) != (
                body.order_code, body.user_id, body.amount):
            raise ApiError(409, "COD_CONFLICT", "Thông tin COD không khớp")
        return 200, {"cod_id": existing["id"], "status": existing["status"]}


async def cancel_cod(db, order_id):
    async with db.begin():
        await attempts.lock(db, f"cod:{order_id}")
        row = (await db.execute(text("""
            INSERT INTO cod_records (order_id,status,is_tombstone,cancelled_at)
            VALUES (:o,'CANCELLED',true,now())
            ON CONFLICT (order_id) DO UPDATE SET status='CANCELLED',cancelled_at=now(),updated_at=now()
            WHERE cod_records.status='COD_PENDING'
            RETURNING id,status
        """), {"o": order_id})).mappings().first()
        if row:
            await attempts.log(db, "COD_EVENT", cod_id=row["id"], note="CANCEL_COD")
        else:
            row = (await db.execute(text("SELECT id,status FROM cod_records WHERE order_id=:o"),
                                    {"o": order_id})).mappings().one()
            if row["status"] != "CANCELLED":
                raise ApiError(409, "COD_ALREADY_COLLECTED", "COD đã được thu")
        return {"cod_id": row["id"], "status": row["status"]}


async def collect_cod(db, order_id, collected_at):
    async with db.begin():
        await attempts.lock(db, f"cod:{order_id}")
        args = {"order": order_id, "at": collected_at}
        row = (await db.execute(text("""
            UPDATE cod_records SET status='COLLECTED',collected_at=:at,updated_at=now()
            WHERE order_id=:order AND status='COD_PENDING' RETURNING id,status
        """), args)).mappings().first()
        if row is not None:
            await attempts.log(db, "COD_EVENT", cod_id=row["id"], status="COLLECTED", note="COLLECT_COD")
        else:
            row = (await db.execute(text("SELECT id,status FROM cod_records WHERE order_id=:order"), args)).mappings().first()
            if row is None or row["status"] not in {"COLLECTED", "SETTLED"}:
                raise ApiError(409, "NOT_READY", "COD chưa sẵn sàng ghi nhận")
        return {"cod_id": row["id"], "status": row["status"]}


async def request_refund(db, body):
    async with db.begin():
        await attempts.lock(db, f"attempt:{body.order_id}")
        attempt = await attempts.load(db, body.attempt_id, for_update=True)
        if attempt is None or attempt["order_id"] != body.order_id:
            raise ApiError(404, "PAYMENT_NOT_FOUND", "Không tìm thấy lần thử của đơn")
        args = {"id": attempt["id"], "amount": attempt["amount"], "role": body.role, "reason": body.reason,
                "actor": body.requested_by, "actor_id": body.requested_by_id, "note": body.note}
        existing = (await db.execute(text("SELECT id,status FROM refunds WHERE attempt_id=:id"), args)).mappings().first()
        if existing:
            return 200, {"refund_id": existing["id"], "status": existing["status"]}
        if attempt["status"] != "PAID":
            raise ApiError(409, "ATTEMPT_NOT_PAID", "Chưa nhận được tiền cho lần thử")
        row = (await db.execute(text("""
            INSERT INTO refunds (attempt_id,amount,attempt_role,reason,requested_by_type,requested_by_id,request_note)
            VALUES (:id,:amount,:role,:reason,:actor,:actor_id,:note) RETURNING id,status
        """), args)).mappings().one()
        await db.execute(text("UPDATE payment_attempts SET status='REFUND_PENDING',updated_at=clock_timestamp() WHERE id=:id"), args)
        await attempts.log(db, "REFUND_EVENT", attempt_id=attempt["id"], refund_id=row["id"],
                           status="REFUND_PENDING", actor=body.requested_by_id, note="REQUEST_REFUND")
        return 201, {"refund_id": row["id"], "status": row["status"]}
