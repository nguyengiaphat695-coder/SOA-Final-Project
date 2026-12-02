"""UC25 COD settlement and UC26 simulated refund completion."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text

from app import attempts
from app.database import get_db
from app.security import require_admin
from bookstore_shared.errors import ApiError
from bookstore_shared.outbox import append_event

router = APIRouter(prefix="/api/v1/admin", tags=["Admin COD and refunds"], dependencies=[Depends(require_admin)])


class Settlement(BaseModel):
    cod_ids: list[UUID] = Field(min_length=1, max_length=100)
    settlement_ref: str = Field(min_length=1, max_length=50, pattern=r"\S")


class Completion(BaseModel):
    reference_no: str = Field(min_length=1, max_length=50, pattern=r"\S")
    note: str | None = Field(default=None, max_length=500)


@router.get("/cod-records")
async def cod_records(status: Literal["COD_PENDING", "COLLECTED", "SETTLED", "CANCELLED"] | None = None,
                      page: int = Query(1, ge=1, le=100_000), size: int = Query(20, ge=1, le=100), db=Depends(get_db)):
    rows = (await db.execute(text("""
        SELECT id,order_id,order_code,amount,status,collected_at,settled_at,settlement_ref,settled_by
        FROM cod_records WHERE NOT is_tombstone AND (CAST(:status AS text) IS NULL OR status=:status)
        ORDER BY updated_at DESC,id LIMIT :size OFFSET :offset
    """), {"status": status, "size": size, "offset": (page - 1) * size})).mappings().all()
    return {"items": [dict(row) for row in rows], "page": page, "size": size}


@router.post("/cod-records/settle")
async def settle(body: Settlement, admin=Depends(require_admin), db=Depends(get_db)):
    ids = sorted(set(body.cod_ids))
    async with db.begin():
        # Take row locks in ID order so overlapping settlement batches serialize.
        recorded = (await db.execute(text("""
            SELECT id,status FROM cod_records WHERE id IN :ids AND NOT is_tombstone ORDER BY id FOR UPDATE
        """).bindparams(bindparam("ids", expanding=True)), {"ids": ids})).all()
        eligible = [cod_id for cod_id, status in recorded if status == "COLLECTED"]
        if recorded and all(status == "COD_PENDING" for _, status in recorded):
            raise ApiError(409, "COD_NOT_COLLECTED", "COD chưa được thu khi giao hàng")
        if eligible:
            await db.execute(text("""
                UPDATE cod_records SET status='SETTLED',settled_at=now(),settlement_ref=:ref,settled_by=:admin,updated_at=now()
                WHERE id IN :ids
            """).bindparams(bindparam("ids", expanding=True)), {"ids": eligible, "ref": body.settlement_ref.strip(), "admin": admin.id})
            for cod_id in eligible:
                await attempts.log(db, "COD_EVENT", cod_id=cod_id, status="SETTLED", actor=admin.id, note="SETTLE_COD")
    return {"settled": eligible, "skipped": sorted(set(ids) - set(eligible))}


@router.get("/refunds")
async def refunds(status: Literal["REQUESTED", "COMPLETED"] | None = None,
                  page: int = Query(1, ge=1, le=100_000), size: int = Query(20, ge=1, le=100), db=Depends(get_db)):
    rows = (await db.execute(text("""
        SELECT r.id,r.attempt_id,a.order_id,a.order_code,r.amount,r.attempt_role,r.reason,r.status,
               r.requested_at,r.reference_no,r.completion_note,r.completed_at,r.completed_by
        FROM refunds r JOIN payment_attempts a ON a.id=r.attempt_id
        WHERE CAST(:status AS text) IS NULL OR r.status=:status
        ORDER BY r.requested_at DESC,r.id LIMIT :size OFFSET :offset
    """), {"status": status, "size": size, "offset": (page - 1) * size})).mappings().all()
    return {"items": [dict(row) for row in rows], "page": page, "size": size}


@router.post("/refunds/{refund_id}/complete")
async def complete(refund_id: UUID, body: Completion, admin=Depends(require_admin), db=Depends(get_db)):
    async with db.begin():
        key = (await db.execute(text("""
            SELECT a.order_id,r.attempt_id FROM refunds r JOIN payment_attempts a ON a.id=r.attempt_id WHERE r.id=:id
        """), {"id": refund_id})).mappings().first()
        if key is None:
            raise ApiError(404, "REFUND_NOT_FOUND", "Không tìm thấy yêu cầu hoàn tiền")
        await attempts.lock(db, f"attempt:{key['order_id']}")
        attempt = await attempts.load(db, key["attempt_id"], for_update=True)
        now = await attempts.db_now(db)
        row = (await db.execute(text("""
            UPDATE refunds SET status='COMPLETED',reference_no=:ref,completion_note=:note,completed_by=:admin,completed_at=:now
            WHERE id=:id AND status='REQUESTED' RETURNING amount
        """), {"id": refund_id, "ref": body.reference_no.strip(), "note": body.note, "admin": admin.id, "now": now})).mappings().first()
        if row is None:
            raise ApiError(409, "ALREADY_COMPLETED", "Yêu cầu hoàn tiền đã hoàn tất")
        if attempt["status"] != "REFUND_PENDING":
            raise ApiError(409, "NOT_READY", "Lần thử chưa chờ hoàn tiền")
        await db.execute(text("UPDATE payment_attempts SET status='REFUNDED',updated_at=:now WHERE id=:id"),
                         {"now": now, "id": attempt["id"]})
        await attempts.log(db, "REFUND_EVENT", attempt_id=attempt["id"], refund_id=refund_id,
                           actor=admin.id, status="REFUNDED", note="COMPLETE_REFUND")
        await append_event(db, aggregate_type="ORDER", aggregate_id=key["order_id"], event_type="REFUND_COMPLETED",
                           destination="order", payload={"type": "REFUND_COMPLETED", "order_id": str(key["order_id"]),
                                                         "attempt_id": str(attempt["id"]), "refund_id": str(refund_id),
                                                         "amount": row["amount"], "evidence": "ADMIN", "occurred_at": now.isoformat()})
    return {"refund_id": refund_id, "status": "COMPLETED", "completed_at": now}
