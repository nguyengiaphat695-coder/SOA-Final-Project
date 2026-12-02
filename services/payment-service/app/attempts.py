"""S4 and the shared payment evidence transaction."""
from datetime import timedelta, timezone
import hashlib
import json
from uuid import uuid4

from sqlalchemy import text

from app import vnpay
from app.config import get_settings
from bookstore_shared.errors import ApiError
from bookstore_shared.outbox import append_event

MONEY = {"PAID", "REFUND_PENDING", "REFUNDED"}
OPEN = {"PENDING", "UNCERTAIN"}
EVIDENCE = {"IPN", "QUERYDR", "ADMIN"}
ROUTES = {("order", f"ATTEMPT_{status}"): ("POST", "/internal/orders/{order_id}/payment-events")
          for status in ("PAID", "FAILED", "EXPIRED", "UNCERTAIN")}
ROUTES["order", "REFUND_COMPLETED"] = ("POST", "/internal/orders/{order_id}/payment-events")


async def lock(db, key):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


async def db_now(db):
    return (await db.execute(text("SELECT clock_timestamp()"))).scalar_one()


async def load(db, attempt_id, *, for_update=False):
    sql = "SELECT * FROM payment_attempts WHERE id=:id"
    return (await db.execute(text(sql + (" FOR UPDATE" if for_update else "")), {"id": attempt_id})).mappings().first()


async def log(db, event_type, *, attempt_id=None, payload=None, signature=None, code=None, status=None, actor=None,
              note=None, cod_id=None, refund_id=None):
    await db.execute(text("""
        INSERT INTO payment_logs (event_type,attempt_id,raw_payload,signature_valid,response_code,result_status,
                                  actor_id,note,cod_record_id,refund_id)
        VALUES (:type,:attempt,CAST(:payload AS jsonb),:signature,:code,:status,:actor,:note,:cod,:refund)
    """), {"type": event_type, "attempt": attempt_id, "payload": json.dumps(payload) if payload is not None else None,
           "signature": signature, "code": code, "status": status, "actor": actor, "note": note,
           "cod": cod_id, "refund": refund_id})


def fingerprint(body):
    contents = {
        "order_id": str(body.order_id), "order_code": body.order_code, "user_id": str(body.user_id),
        "amount": body.amount, "order_deadline_at": body.order_deadline_at.astimezone(timezone.utc).isoformat(),
    }
    return hashlib.sha256(json.dumps(contents, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _s4_view(attempt, url, replayed):
    return {"attempt_id": attempt["id"], "status": attempt["status"], "payment_url": url,
            "expires_at": attempt["expires_at"], "replayed": replayed}


async def create(db, body):
    async with db.begin():
        await lock(db, f"attempt:{body.order_id}")
        now = await db_now(db)
        params = {"order": body.order_id, "key": body.request_key, "hash": fingerprint(body)}
        replay = (await db.execute(text("""
            SELECT a.*, r.request_hash FROM payment_attempt_requests r
            JOIN payment_attempts a ON (a.order_id,a.id)=(r.order_id,r.attempt_id)
            WHERE r.order_id=:order AND r.request_key=:key
        """), params)).mappings().first()
        states = (await db.execute(text("""
            SELECT * FROM payment_attempts WHERE order_id=:order ORDER BY created_at,id
        """), params)).mappings().all()
        received = any(a["status"] in MONEY for a in states)
        blocked = any(a["status"] in {"FAILED", "EXPIRED"} and a["review_flag"] == "CONFLICT"
                      and a["review_resolved_at"] is None for a in states)
        if replay:
            if replay["request_hash"] != params["hash"]:
                raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Khóa đã được dùng với dữ liệu khác")
            payable = (body.order_open and now < body.order_deadline_at and now < replay["expires_at"]
                       and replay["status"] == "PENDING" and not received and not blocked)
            return 200, _s4_view(replay, replay["payment_url"] if payable else None, True)
        if not body.order_open:
            raise ApiError(409, "ORDER_NOT_PAYABLE", "Đơn hàng đã đóng")
        if received:
            raise ApiError(409, "PAYMENT_ALREADY_RECEIVED", "Đã ghi nhận tiền của đơn hàng")
        current = next((a for a in states if a["status"] in OPEN), None)
        if blocked or (current and (current["status"] == "UNCERTAIN" or now >= current["expires_at"])):
            raise ApiError(409, "PAYMENT_UNDER_RECONCILIATION", "Đang đối soát thanh toán")
        if now > body.order_deadline_at - timedelta(minutes=2):
            raise ApiError(409, "PAYMENT_WINDOW_CLOSED", "Đã hết thời gian tạo liên kết thanh toán")
        if not 5000 <= body.amount <= 9_999_999_999:
            raise ApiError(422, "AMOUNT_BELOW_MINIMUM" if body.amount < 5000 else "INVALID_AMOUNT", "Số tiền ngoài giới hạn VNPay")
        status_code = 200
        if current is None:
            settings = get_settings()
            if not settings.vnpay_configured:
                raise ApiError(503, "PAYMENT_UNAVAILABLE", "VNPay chưa được cấu hình")
            expires = min(now + timedelta(minutes=15), body.order_deadline_at).replace(microsecond=0)
            attempt_id = uuid4()
            txn_ref = f"BS3P{attempt_id.hex}"
            url = vnpay.payment_url(settings, txn_ref, body.amount, body.order_code, body.client_ip, now, expires)
            current = (await db.execute(text("""
                INSERT INTO payment_attempts (id,order_id,order_code,user_id,txn_ref,amount,vnp_create_date,
                                              expires_at,payment_url,created_at,updated_at,next_query_at)
                VALUES (:id,:order,:code,:user,:ref,:amount,:date,:expires,:url,:now,:now,NULL)
                RETURNING *
            """), {**params, "id": attempt_id, "code": body.order_code, "user": body.user_id,
                   "ref": txn_ref, "amount": body.amount,
                   "date": vnpay.date_string(now), "expires": expires, "url": url, "now": now})).mappings().one()
            await log(db, "CREATE_URL", attempt_id=current["id"], status="PENDING")
            status_code = 201
        elif (current["amount"], current["user_id"], current["order_code"]) != (body.amount, body.user_id, body.order_code):
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Dữ liệu đơn khác với lần thử còn mở")
        await db.execute(text("""
            INSERT INTO payment_attempt_requests (order_id,request_key,request_hash,attempt_id)
            VALUES (:order,:key,:hash,:attempt)
        """), {**params, "attempt": current["id"]})
        return status_code, _s4_view(current, current["payment_url"], False)


def bank_code(params):
    code = params.get("vnp_BankCode", "")
    return code if code and len(code) <= 20 and code.isascii() and code.isalnum() else None


def observation(params):
    """Only store bounded provider result fields. Exclude URLs, signatures, and free text."""
    keep = {"vnp_ResponseCode": 4, "vnp_TransactionStatus": 4, "vnp_TransactionNo": 20, "vnp_PayDate": 14}
    result = {}
    for key, limit in keep.items():
        value = params.get(key, "")
        if value and len(value) <= limit and value.isascii() and value.isdecimal():
            result[key] = value
    return result


async def conflict(db, attempt, now):
    await db.execute(text("""
        UPDATE payment_attempts SET review_flag='CONFLICT',review_resolved_at=NULL,review_resolved_by=NULL,
          next_query_at=CASE WHEN status IN ('FAILED','EXPIRED') THEN GREATEST(next_query_at,:now) ELSE next_query_at END,
          updated_at=:now WHERE id=:id
    """), {"id": attempt["id"], "now": now})


async def _same_ipn(db, attempt, params):
    return (await db.execute(text("""
        SELECT EXISTS (
            SELECT 1 FROM payment_logs WHERE attempt_id=:id AND event_type='IPN'
                AND signature_valid AND response_code IN ('00','02') AND result_status=:status
                AND raw_payload=CAST(:observation AS jsonb)
        )
    """), {"id": attempt["id"], "status": attempt["status"], "observation": json.dumps(observation(params))})).scalar_one()


async def apply(db, attempt, decision, *, source, params, now):
    """Apply verified evidence under the order advisory lock and attempt row lock."""
    status = attempt["status"]
    result = decision.result
    transaction_conflict = False
    code = observation(params).get("vnp_ResponseCode")
    provider_status = observation(params).get("vnp_TransactionStatus")
    if result == vnpay.Result.PAID:
        await lock(db, f"vnp_txn:{decision.transaction_no}")
        transaction_conflict = (await db.execute(text("""
            SELECT 1 FROM payment_attempts WHERE vnp_transaction_no=:number AND id<>:id
        """), {"number": decision.transaction_no, "id": attempt["id"]})).first()
        if transaction_conflict:
            result = vnpay.Result.INVALID
        elif status in MONEY and (attempt["vnp_transaction_no"], attempt["paid_at"]) == (decision.transaction_no, decision.paid_at):
            return "02", status, "DUPLICATE_RESULT"
    if status in MONEY:
        await conflict(db, attempt, now)
        return "99", status, "CONFLICT"
    if result == vnpay.Result.NOT_FINAL:
        if status in {"FAILED", "EXPIRED"}:
            await conflict(db, attempt, now)
        return "99", status, "NOT_FINAL"
    if result in (vnpay.Result.INVALID, vnpay.Result.UNCERTAIN, vnpay.Result.NO_RESULT):
        if status in ("FAILED", "EXPIRED"):
            if result != vnpay.Result.NO_RESULT:
                await conflict(db, attempt, now)
            return "99", status, "CONFLICT"
        if status == "UNCERTAIN":
            if result == vnpay.Result.UNCERTAIN and source == "IPN" and await _same_ipn(db, attempt, params):
                return "02", status, "DUPLICATE_RESULT"
            if result != vnpay.Result.NO_RESULT:
                await conflict(db, attempt, now)
            return "99", status, "TRANSACTION_CONFLICT" if transaction_conflict else "UNRESOLVED_RESULT"
        decision = vnpay.Decision(vnpay.Result.UNCERTAIN, flag="CONFLICT" if result == vnpay.Result.INVALID else decision.flag)
    if decision.result in (vnpay.Result.FAILED, vnpay.Result.EXPIRED) and status not in OPEN:
        if status == decision.result and (source != "IPN" or await _same_ipn(db, attempt, params)):
            return "02", status, "DUPLICATE_RESULT"
        await conflict(db, attempt, now)
        return "99", status, "CONFLICT"
    new = decision.result.value
    flag = "LATE_SUCCESS" if new == "PAID" and status != "PENDING" else decision.flag or attempt["review_flag"]
    await db.execute(text("""
        UPDATE payment_attempts SET status=:status,vnp_response_code=:code,vnp_transaction_status=:provider_status,
          vnp_transaction_no=:number,paid_at=:paid,vnp_bank_code=:bank,review_flag=:flag,
          review_resolved_at=NULL,review_resolved_by=NULL,
          next_query_at=CASE WHEN :retry_now AND last_query_at IS NULL THEN :now ELSE next_query_at END,
          updated_at=:now WHERE id=:id
    """), {"status": new, "code": code, "provider_status": provider_status, "number": decision.transaction_no,
           "paid": decision.paid_at, "bank": bank_code(params), "flag": flag, "id": attempt["id"], "now": now,
           "retry_now": new == "UNCERTAIN"})
    if flag == "LATE_SUCCESS":
        await log(db, "LATE_SUCCESS", attempt_id=attempt["id"], status=new, payload={"source": source, **observation(params)})
    await append_event(db, aggregate_type="ORDER", aggregate_id=attempt["order_id"], event_type=f"ATTEMPT_{new}",
                       destination="order", payload={"type": f"ATTEMPT_{new}", "order_id": attempt["order_id"],
                       "attempt_id": attempt["id"], "amount": attempt["amount"], "evidence": source,
                       "occurred_at": decision.paid_at or now})
    ack = "99" if result in (vnpay.Result.INVALID, vnpay.Result.NO_RESULT) else "00"
    return ack, new, "TRANSACTION_CONFLICT" if transaction_conflict else "RECORDED"
