"""UC24 reconciliation, with evidence and audit writes in the payment transaction."""
from datetime import timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import text

from app import attempts, reconcile, vnpay
from app.database import get_db
from app.security import require_admin
from bookstore_shared.errors import ApiError
from bookstore_shared.reporting import report_period

router = APIRouter(prefix="/api/v1/admin/payments", tags=["Admin Payments"], dependencies=[Depends(require_admin)])


class ResolutionEvidence(BaseModel):
    reference: str = Field(min_length=3, max_length=100, pattern=r"\S")
    note: str | None = Field(default=None, max_length=390)
    txn_ref: str | None = Field(default=None, max_length=64)
    amount: int | None = Field(default=None, ge=5000, strict=True)
    transaction_no: str | None = Field(default=None, max_length=20)
    paid_at: AwareDatetime | None = None


class Resolve(BaseModel):
    result: Literal["PAID", "FAILED"]
    evidence: ResolutionEvidence


class Acknowledge(BaseModel):
    note: str = Field(min_length=3, max_length=500, pattern=r"\S")


async def _load(db, attempt_id, *, lock=False):
    row = await attempts.load(db, attempt_id)
    if row is None:
        raise ApiError(404, "PAYMENT_NOT_FOUND", "Không tìm thấy lần thử")
    if lock:
        await attempts.lock(db, f"attempt:{row['order_id']}")
        row = await attempts.load(db, attempt_id, for_update=True)
    return row


@router.get("/attempts")
async def queue(queue: Literal["UNCERTAIN", "LATE_SUCCESS", "CONFLICT", "CUSTOMER_CARE"] | None = None,
                page: int = Query(1, ge=1, le=100_000), size: int = Query(20, ge=1, le=100), db=Depends(get_db)):
    async with db.begin():
        rows = (await db.execute(text("""
            SELECT id AS attempt_id,order_id,order_code,txn_ref,amount,status,paid_at,review_flag,created_at,next_query_at,
                   count(*) OVER () AS queue_total
            FROM payment_attempts WHERE
              ((status='UNCERTAIN' AND (CAST(:queue AS varchar) IS NULL OR :queue='UNCERTAIN'))
               OR (review_flag IS NOT NULL AND review_resolved_at IS NULL
                   AND (CAST(:queue AS varchar) IS NULL OR review_flag=:queue)))
            ORDER BY created_at,id LIMIT :size OFFSET :offset
        """), {"queue": queue, "size": size, "offset": (page-1)*size})).mappings().all()
    return {"items": [{key: value for key, value in row.items() if key != "queue_total"} for row in rows],
            "page": page, "size": size, "total": rows[0]["queue_total"] if rows else 0}


@router.post("/attempts/{attempt_id}/reconcile")
async def run_query(attempt_id: UUID, db=Depends(get_db)):
    async with db.begin():
        row = await _load(db, attempt_id)
    result, state = await reconcile.query(attempt_id=attempt_id)
    if result in {"RESULT", "SKIPPED_RATE_LIMIT"}:
        if state is None:
            async with db.begin():
                state = (await _load(db, attempt_id))["status"]
        return {"status": state, "querydr": result}
    raise ApiError(502, "VNPAY_NO_RESULT", "VNPay chưa trả kết quả có thể xác minh", {"status": state or row["status"]})


@router.post("/attempts/{attempt_id}/resolve")
async def resolve(attempt_id: UUID, body: Resolve, admin=Depends(require_admin), db=Depends(get_db)):
    async with db.begin():
        row = await _load(db, attempt_id, lock=True)
        now = await attempts.db_now(db)
        terminal_conflict = row["status"] in {"FAILED", "EXPIRED"} and row["review_flag"] == "CONFLICT" and row["review_resolved_at"] is None
        if (row["status"] != "UNCERTAIN" and not (terminal_conflict and body.result == "PAID")
                or now < row["created_at"] + timedelta(days=7)):
            raise ApiError(409, "NOT_RESOLVABLE", "Lần thử chưa đủ điều kiện chốt thủ công")
        evidence = body.evidence
        number = vnpay.transaction_number(evidence.transaction_no or "")
        params = {}
        if body.result == "PAID":
            if (not number or evidence.paid_at is None or evidence.amount != row["amount"] or evidence.txn_ref != row["txn_ref"]
                    or not row["created_at"] - timedelta(minutes=5) <= evidence.paid_at <= now + timedelta(minutes=5)):
                raise ApiError(422, "INVALID_PAYMENT_EVIDENCE", "Cần số giao dịch, thời điểm, mã tham chiếu và số tiền khớp")
            params.update(vnp_TransactionNo=number, vnp_PayDate=vnpay.date_string(evidence.paid_at))
        decision = vnpay.Decision(vnpay.Result(body.result), number if body.result == "PAID" else None,
                                  evidence.paid_at if body.result == "PAID" else None)
        ack, state, result = await attempts.apply(db, row, decision, source="ADMIN", params=params, now=now)
        await attempts.log(db, "MANUAL_RESOLUTION", attempt_id=attempt_id, actor=admin.id,
                           status=state, note=f"{evidence.reference} {evidence.note or ''}".strip(),
                           payload={"action": result, **attempts.observation(params)})
    if ack != "00":
        raise ApiError(409, "TRANSACTION_CONFLICT", "Bằng chứng mâu thuẫn với giao dịch đã ghi nhận")
    return {"status": state}


@router.post("/attempts/{attempt_id}/acknowledge")
async def acknowledge(attempt_id: UUID, body: Acknowledge, admin=Depends(require_admin), db=Depends(get_db)):
    async with db.begin():
        row = await _load(db, attempt_id, lock=True)
        if row["review_flag"] is None or row["review_resolved_at"] is not None:
            raise ApiError(409, "NOT_RESOLVABLE", "Không có cờ đối soát chưa xử lý")
        now = await attempts.db_now(db)
        await db.execute(text("""
            UPDATE payment_attempts SET review_resolved_at=:now,review_resolved_by=:actor,updated_at=:now WHERE id=:id
        """), {"now": now, "actor": admin.id, "id": attempt_id})
        await attempts.log(db, "MANUAL_RESOLUTION", attempt_id=attempt_id, actor=admin.id, note=body.note,
                           status=row["status"], payload={"action": "ACKNOWLEDGE", "flag": row["review_flag"]})
    return {"status": row["status"], "review_resolved_at": now}


@router.get("/summary")
async def summary(db=Depends(get_db), period=Depends(report_period)):
    async with db.begin():
        row = (await db.execute(text("""
            WITH bounds AS (SELECT CAST(:start AS timestamptz) AS start_at, CAST(:end AS timestamptz) AS end_at),
            receipts AS (
                SELECT coalesce(sum(amount),0) AS collected,
                       coalesce(sum(amount) FILTER (WHERE status='COLLECTED'),0) AS unsettled
                FROM cod_records, bounds WHERE status IN ('COLLECTED','SETTLED')
                  AND (start_at IS NULL OR collected_at >= start_at) AND (end_at IS NULL OR collected_at < end_at)
            )
            SELECT (SELECT coalesce(sum(amount),0) FROM payment_attempts, bounds
                       WHERE status IN ('PAID','REFUND_PENDING','REFUNDED')
                         AND (start_at IS NULL OR paid_at >= start_at) AND (end_at IS NULL OR paid_at < end_at)) AS vnpay_received,
                   receipts.collected AS cod_collected, receipts.unsettled AS cod_unsettled,
                   (SELECT coalesce(sum(amount),0) FROM cod_records, bounds WHERE status='SETTLED'
                       AND (start_at IS NULL OR settled_at >= start_at) AND (end_at IS NULL OR settled_at < end_at)) AS cod_settled,
                   (SELECT coalesce(sum(amount),0) FROM refunds, bounds WHERE status='REQUESTED'
                       AND (start_at IS NULL OR requested_at >= start_at) AND (end_at IS NULL OR requested_at < end_at)) AS refund_requested,
                   (SELECT coalesce(sum(amount),0) FROM refunds, bounds WHERE status='COMPLETED'
                       AND (start_at IS NULL OR completed_at >= start_at) AND (end_at IS NULL OR completed_at < end_at)) AS refunded
            FROM receipts
        """), period)).mappings().one()
    result = {key: int(amount) for key, amount in row.items()}
    result["total_received"] = result["vnpay_received"] + result["cod_collected"]
    result["net_received"] = result["total_received"] - result["refunded"]
    return result
