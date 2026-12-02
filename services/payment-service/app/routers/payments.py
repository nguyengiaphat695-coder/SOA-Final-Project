import logging
import re
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import attempts, reconcile, vnpay
from app.config import get_settings
from app.database import get_db
from app.security import get_current_user
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1/payments", tags=["Payment"])
logger = logging.getLogger(__name__)
MESSAGES = {"00": "Confirm Success", "01": "Order not Found", "02": "Order already confirmed",
            "04": "Invalid Amount", "97": "Invalid Checksum", "99": "Unhandled or invalid result"}


async def _callback(db, raw, *, ipn):
    try:
        params = vnpay.parse_callback(raw)
        reason = None
    except (ValueError, UnicodeError) as exc:
        params = {}
        reason = "DUPLICATE_PARAMETER" if str(exc) == "DUPLICATE_PARAMETER" else "INVALID_PARAMETERS"
    settings = get_settings()
    signed = (reason is None and settings.vnpay_configured and vnpay.verify(
        vnpay.pay_canonical(params), params.get("vnp_SecureHash", ""), settings.vnpay_hash_secret
    ))
    ref = params.get("vnp_TxnRef", "")
    amount = params.get("vnp_Amount", "")
    required = ("vnp_TxnRef", "vnp_Amount", "vnp_ResponseCode", "vnp_TransactionStatus") if ipn else ("vnp_TxnRef", "vnp_Amount")
    attempt, status = None, None
    async with db.begin():
        if reason:
            rsp = "99"
        elif not signed:
            rsp, reason = "97", "BAD_SIGNATURE"
        elif params.get("vnp_TmnCode") != settings.vnpay_tmn_code:
            rsp, reason = "99", "WRONG_MERCHANT"
        elif any(not params.get(field) for field in required) or len(ref) > 64:
            rsp, reason = "99", "MISSING_OR_INVALID_FIELD"
        elif not re.fullmatch(r"[0-9]{1,12}", amount) or int(amount) == 0:
            rsp, reason = "04", "INVALID_AMOUNT"
        else:
            attempt = (await db.execute(text("SELECT * FROM payment_attempts WHERE txn_ref=:ref"),
                                        {"ref": ref})).mappings().first()
            if attempt is None:
                rsp, reason = "01", "UNKNOWN_REFERENCE"
            elif not vnpay.amount_matches(amount, attempt["amount"]):
                rsp, reason = "04", "AMOUNT_MISMATCH"
            elif ipn:
                await attempts.lock(db, f"attempt:{attempt['order_id']}")
                attempt = await attempts.load(db, attempt["id"], for_update=True)
                now = await attempts.db_now(db)
                decision = vnpay.classify_ipn(params, attempt["created_at"], now)
                rsp, status, reason = await attempts.apply(db, attempt, decision, source="IPN", params=params, now=now)
            else:
                rsp, status = "00", attempt["status"]
        payload = attempts.observation(params) if signed and reason != "WRONG_MERCHANT" else {}
        if not ipn:
            payload |= {key: key in params for key in ("vnp_SecureHashType", "vnp_PayDate")}
        await attempts.log(db, "IPN" if ipn else "RETURN", attempt_id=attempt["id"] if attempt else None,
                           payload=payload, signature=signed, code=rsp, status=status, note=reason)
    return rsp, attempt, status, reason


@router.get("/vnpay/ipn")
async def ipn(request: Request, db=Depends(get_db)):
    try:
        code, _, _, _ = await _callback(db, request.scope["query_string"], ipn=True)
        if get_settings().payment_test_profile and code == "00" and request.headers.get("X-Request-Id") == "test-payment-ipn-after-commit":
            import os
            os._exit(3)
    except SQLAlchemyError:
        logger.warning("VNPay IPN database transaction unavailable")
        code = "99"
    return {"RspCode": code, "Message": MESSAGES[code]}


@router.get("/vnpay/return")
async def verify_return(request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    code, attempt, status, reason = await _callback(db, request.scope["query_string"], ipn=False)
    if code != "00":
        raise ApiError(400, "INVALID_SIGNATURE", "Không xác minh được kết quả VNPay", {"reason": reason})
    return {"attempt_id": attempt["id"], "order_id": attempt["order_id"], "status": status}


@router.get("/attempts/{attempt_id}")
async def get_attempt(attempt_id: UUID, user=Depends(get_current_user), db=Depends(get_db)):
    async with db.begin():
        attempt = await attempts.load(db, attempt_id)
        if attempt is None or attempt["user_id"] != user.id:
            raise ApiError(404, "PAYMENT_NOT_FOUND", "Không tìm thấy lần thử")
    if attempt["status"] == "PENDING":
        await reconcile.query(attempt_id=attempt_id)
        async with db.begin():
            attempt = await attempts.load(db, attempt_id)
    return {key: attempt[key] for key in ("order_id", "status", "paid_at")}


@router.get("/orders/{order_id}")
async def list_order_payments(order_id: UUID, user=Depends(get_current_user), db=Depends(get_db)):
    async with db.begin():
        args = {"order": order_id, "user": user.id}
        attempt_rows = (await db.execute(text("""
            SELECT id AS attempt_id,txn_ref,status,amount,created_at,expires_at,paid_at,vnp_bank_code,vnp_transaction_no
            FROM payment_attempts WHERE order_id=:order AND user_id=:user ORDER BY created_at DESC,id
        """), args)).mappings().all()
        refund_rows = (await db.execute(text("""
            SELECT r.id AS refund_id,r.attempt_id,r.amount,r.attempt_role,r.reason,r.status,r.requested_at,r.completed_at
            FROM refunds r JOIN payment_attempts a ON a.id = r.attempt_id
            WHERE a.order_id=:order AND a.user_id=:user ORDER BY r.requested_at DESC,r.id
        """), args)).mappings().all()
        cod = (await db.execute(text("""
            SELECT id AS cod_id,status,amount,collected_at,settled_at,cancelled_at
            FROM cod_records WHERE order_id=:order AND user_id=:user
        """), args)).mappings().first()
    if not attempt_rows and cod is None:
        raise ApiError(404, "PAYMENT_NOT_FOUND", "Không tìm thấy thanh toán của đơn")
    return {"attempts": [dict(row) for row in attempt_rows], "refunds": [dict(row) for row in refund_rows],
            "cod": dict(cod) if cod else None}
