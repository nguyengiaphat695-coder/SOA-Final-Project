"""Shipment state transitions and the append-only tracking history."""
from datetime import datetime, timedelta, timezone
from secrets import token_hex

from sqlalchemy import text

from app import clients, pricing
from bookstore_shared.errors import ApiError

DESCRIPTIONS = {
    "READY_TO_SHIP": "Vận đơn đã sẵn sàng bàn giao.",
    "PICKED_UP": "Đơn hàng đã được bàn giao.",
    "IN_TRANSIT": "Đơn hàng đang vận chuyển.",
    "OUT_FOR_DELIVERY": "Đơn hàng đang được giao.",
    "DELIVERED": "Đã giao hàng thành công.",
    "DELIVERY_FAILED": "Chưa giao được hàng.",
    "RETURNING": "Đơn hàng đang chuyển hoàn.",
    "RETURNED": "Cửa hàng đã nhận lại hàng.",
    "CANCELLED": "Vận đơn đã được hủy.",
}
PREVIOUS = {
    "IN_TRANSIT": {"PICKED_UP"}, "OUT_FOR_DELIVERY": {"IN_TRANSIT", "DELIVERY_FAILED"},
    "DELIVERED": {"OUT_FOR_DELIVERY"}, "DELIVERY_FAILED": {"OUT_FOR_DELIVERY"},
}


async def event(db, row, state, *, attempt=None, reason=None, location=None, actor=None, at=None):
    await db.execute(text("""
        INSERT INTO tracking_events (shipment_id,status,delivery_attempt_no,failure_reason,location,
                                     public_description,actor_type,actor_id,created_at)
        VALUES (:id,:s,:attempt,:reason,:location,:description,:type,:actor,coalesce(:at,clock_timestamp()))
    """), {"id": row["id"], "s": state, "attempt": attempt, "reason": reason, "location": location,
           "description": DESCRIPTIONS[state], "type": "ADMIN" if actor else "SYSTEM", "actor": actor, "at": at})


async def lock_order(db, order_id):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": str(order_id)})


async def by_order(db, order_id, *, lock=False):
    sql = "SELECT * FROM shipments WHERE order_id=:id"
    return (await db.execute(text(sql + (" FOR UPDATE" if lock else "")), {"id": order_id})).mappings().first()


async def by_id(db, shipment_id, *, lock=False):
    sql = "SELECT * FROM shipments WHERE id=:id AND NOT is_tombstone"
    row = (await db.execute(text(sql + (" FOR UPDATE" if lock else "")), {"id": shipment_id})).mappings().first()
    if row is None:
        raise ApiError(404, "SHIPMENT_NOT_FOUND", "Không tìm thấy vận đơn")
    return row


async def private_view(db, row):
    history = (await db.execute(text("""
        SELECT status,delivery_attempt_no,failure_reason,location,public_description AS description,created_at
        FROM tracking_events WHERE shipment_id=:id ORDER BY id
    """), {"id": row["id"]})).mappings().all()
    return {**row, "tracking_events": [dict(item) for item in history]}


async def public_view(db, code):
    row = (await db.execute(text("""
        SELECT id,tracking_code,province,estimated_delivery_date FROM shipments
        WHERE tracking_code=:code AND NOT is_tombstone
    """), {"code": code.strip().upper()})).mappings().first()
    if row is None:
        raise ApiError(404, "SHIPMENT_NOT_FOUND", "Không tìm thấy mã vận đơn")
    history = (await db.execute(text("""
        SELECT status,public_description,created_at AS at FROM tracking_events WHERE shipment_id=:id ORDER BY id
    """), {"id": row["id"]})).mappings().all()
    return {"tracking_code": row["tracking_code"], "status": history[-1]["status"], "province": row["province"],
            "estimated_delivery_date": row["estimated_delivery_date"], "events": [dict(item) for item in history]}


def command_result(row):
    return {"shipment_id": row["id"], "status": row["status"]}


async def create(db, body):
    async with db.begin():
        await lock_order(db, body.order_id)
        existing = await by_order(db, body.order_id)
        if existing is not None:
            return 200, command_result(existing)
        q = pricing.quote(body.address.province, body.items_count, 0)
        if q is None:
            raise ApiError(422, "PROVINCE_UNKNOWN", "Tỉnh/thành trong đơn chưa được hỗ trợ")
        row = (await db.execute(text("""
            INSERT INTO shipments (order_id,order_code,user_id,tracking_code,recipient_name,recipient_phone,
                                   province,full_address,shipping_fee,zone,estimated_delivery_date)
            VALUES (:o,:code,:user,:tracking,:name,:phone,:province,:address,:fee,:zone,:eta)
            RETURNING *
        """), {"o": body.order_id, "code": body.order_code, "user": body.user_id,
               "tracking": f"SHP3P-{token_hex(7).upper()}", "name": body.recipient.name, "phone": body.recipient.phone,
               "province": q["province"], "address": ", ".join(filter(None, (body.address.street_address, body.address.ward,
                                                                            q["province"]))),
               "fee": body.fee, "zone": q["zone"], "eta": datetime.now(timezone(timedelta(hours=7))).date()
               + timedelta(days=q["eta_days"]["max"])})).mappings().one()
        await event(db, row, "READY_TO_SHIP")
        return 201, command_result(row)


async def update_status(db, row, state, at, *, failed_count=None, last_failure=None):
    return (await db.execute(text("""
        UPDATE shipments SET status=CAST(:s AS text),updated_at=clock_timestamp(),
            picked_up_at=CASE WHEN :s='PICKED_UP' THEN :at ELSE picked_up_at END,
            delivered_at=CASE WHEN :s='DELIVERED' THEN :at ELSE delivered_at END,
            returned_at=CASE WHEN :s='RETURNED' THEN :at ELSE returned_at END,
            cancelled_at=CASE WHEN :s='CANCELLED' THEN :at ELSE cancelled_at END,
            failed_attempt_count=coalesce(:count,failed_attempt_count),
            last_failure_reason=coalesce(:reason,last_failure_reason)
        WHERE id=:id RETURNING *
    """), {"id": row["id"], "s": state, "at": at, "count": failed_count, "reason": last_failure})).mappings().one()


async def cancel(db, order_id):
    async with db.begin():
        await lock_order(db, order_id)
        row = await by_order(db, order_id, lock=True)
        if row is None:
            row = (await db.execute(text("""
                INSERT INTO shipments (order_id,status,is_tombstone,cancelled_at)
                VALUES (:o,'CANCELLED',true,clock_timestamp()) RETURNING *
            """), {"o": order_id})).mappings().one()
        elif row["status"] == "READY_TO_SHIP":
            row = await update_status(db, row, "CANCELLED", datetime.now(timezone.utc))
            await event(db, row, "CANCELLED")
        elif row["status"] != "CANCELLED":
            raise ApiError(409, "ALREADY_PICKED_UP", "Vận đơn đã bàn giao")
        return command_result(row)


async def returned(db, order_id):
    async with db.begin():
        row = await by_order(db, order_id, lock=True)
        if row is None or row["status"] not in {"RETURNING", "RETURNED"}:
            raise ApiError(409, "NOT_READY", "Vận đơn chưa chờ hoàn hàng")
        if row["status"] == "RETURNING":
            row = await update_status(db, row, "RETURNED", datetime.now(timezone.utc))
            await event(db, row, "RETURNED")
        return command_result(row)


async def handover(db, shipment_id, actor):
    async with db.begin():
        row = await by_id(db, shipment_id, lock=True)
        if row["picked_up_at"] is None:
            if row["status"] != "READY_TO_SHIP":
                raise ApiError(409, "ORDER_NOT_HANDOVERABLE", "Vận đơn không thể bàn giao")
            await clients.handover(row["order_id"], shipment_id)
            at = datetime.now(timezone.utc)
            row = await update_status(db, row, "PICKED_UP", at)
            await event(db, row, "PICKED_UP", actor=actor, at=at)
        return await private_view(db, row)


async def advance(db, shipment_id, body, actor):
    async with db.begin():
        row = await by_id(db, shipment_id, lock=True)
        state, current = body.status, row["status"]
        count = row["failed_attempt_count"]
        attempt = body.delivery_attempt_no
        if state in {"OUT_FOR_DELIVERY", "DELIVERY_FAILED"}:
            if attempt is None:
                previous_failure = state == "DELIVERY_FAILED" and current in {"DELIVERY_FAILED", "RETURNING", "RETURNED"}
                attempt = count if previous_failure else count + 1
        existing = (await db.execute(text("""
            SELECT failure_reason FROM tracking_events WHERE shipment_id=:id AND status=:s
              AND delivery_attempt_no IS NOT DISTINCT FROM :attempt
        """), {"id": shipment_id, "s": state, "attempt": attempt})).mappings().first()
        if existing is not None:
            if existing["failure_reason"] != body.failure_reason:
                raise ApiError(409, "INVALID_TRANSITION", "Lần giao đã có kết quả khác")
            return await private_view(db, row)
        if current not in PREVIOUS[state] or (attempt is not None and attempt != count + 1):
            raise ApiError(409, "INVALID_TRANSITION", "Trạng thái hoặc lần giao không hợp lệ")
        failed = state == "DELIVERY_FAILED"
        returning = failed and (attempt == 3 or body.failure_reason == "REFUSED")
        at = datetime.now(timezone.utc)
        if state == "DELIVERED" or returning:
            at = await clients.shipping_event(row["order_id"], "RETURNING" if returning else state, at)
        row = await update_status(db, row, "RETURNING" if returning else state, at,
                                  failed_count=attempt if failed else None, last_failure=body.failure_reason)
        await event(db, row, state, attempt=attempt, reason=body.failure_reason, location=body.location, actor=actor, at=at)
        if returning:
            await event(db, row, "RETURNING", actor=actor, at=at)
        return await private_view(db, row)
