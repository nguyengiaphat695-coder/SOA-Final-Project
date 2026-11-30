import math
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.clients import notify_order_payment_result
from app.database import get_db
from app.exceptions import AppException
from app.models import Payment, PaymentLog
from app.schemas import PaymentListView, PaymentView, VNPayIPNResponse, VNPayReturnView
from app.security import TokenUser, get_current_user, require_admin
from app.vnpay_adapter import verify_vnpay_signature

router = APIRouter(prefix="/api/v1/payments", tags=["Payments"])


@router.get("/vnpay/return", response_model=VNPayReturnView)
async def vnpay_return(request: Request, db: AsyncSession = Depends(get_db)) -> VNPayReturnView:
    params = dict(request.query_params)
    txn_ref = params.get("vnp_TxnRef", "")
    res = await db.execute(select(Payment).where(Payment.txn_ref == txn_ref).with_for_update())
    payment = res.scalar_one_or_none()
    if payment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán")

    if not verify_vnpay_signature(params):
        db.add(
            PaymentLog(
                payment_id=payment.id,
                event_type="SIGNATURE_INVALID",
                raw_payload=params,
                is_valid_signature=False,
            )
        )
        await db.commit()
        raise AppException(status.HTTP_400_BAD_REQUEST, "INVALID_SIGNATURE", "Chữ ký VNPay không hợp lệ")

    vnp_amount_str = params.get("vnp_Amount", "0")
    try:
        vnp_amount = int(vnp_amount_str)
    except ValueError:
        vnp_amount = -1
    if vnp_amount != payment.amount * 100:
        raise AppException(status.HTTP_400_BAD_REQUEST, "INVALID_AMOUNT", "Số tiền giao dịch không khớp")

    if payment.status == "PENDING":
        response_code = params.get("vnp_ResponseCode", "")
        txn_status = params.get("vnp_TransactionStatus", "")
        new_status = "PAID" if (response_code == "00" and txn_status == "00") else "FAILED"

        await notify_order_payment_result(payment.order_id, new_status)

        payment.status = new_status
        payment.vnp_transaction_no = params.get("vnp_TransactionNo")
        payment.vnp_bank_code = params.get("vnp_BankCode")
        payment.vnp_response_code = response_code
        if new_status == "PAID":
            payment.paid_at = datetime.now(timezone.utc)

        db.add(
            PaymentLog(
                payment_id=payment.id,
                event_type="RETURN_CALLBACK",
                raw_payload=params,
                is_valid_signature=True,
            )
        )
        await db.commit()
        await db.refresh(payment)
    else:
        db.add(
            PaymentLog(
                payment_id=payment.id,
                event_type="RETURN_CALLBACK",
                raw_payload=params,
                is_valid_signature=True,
            )
        )
        await db.commit()

    msg = "Thanh toán VNPay thành công" if payment.status == "PAID" else "Thanh toán VNPay không thành công hoặc đã bị hủy"
    return VNPayReturnView(
        payment_id=payment.id,
        txn_ref=payment.txn_ref,
        order_id=payment.order_id,
        order_code=payment.order_code,
        amount=payment.amount,
        status=payment.status,
        vnp_response_code=payment.vnp_response_code,
        vnp_transaction_no=payment.vnp_transaction_no,
        message=msg,
    )


@router.get("/vnpay/ipn", response_model=VNPayIPNResponse)
async def vnpay_ipn(request: Request, db: AsyncSession = Depends(get_db)) -> VNPayIPNResponse:
    params = dict(request.query_params)
    txn_ref = params.get("vnp_TxnRef", "")
    res = await db.execute(select(Payment).where(Payment.txn_ref == txn_ref).with_for_update())
    payment = res.scalar_one_or_none()
    if payment is None:
        return VNPayIPNResponse(RspCode="01", Message="Order not found")

    if not verify_vnpay_signature(params):
        db.add(
            PaymentLog(
                payment_id=payment.id,
                event_type="SIGNATURE_INVALID",
                raw_payload=params,
                is_valid_signature=False,
            )
        )
        await db.commit()
        return VNPayIPNResponse(RspCode="97", Message="Invalid Signature")

    try:
        vnp_amount = int(params.get("vnp_Amount", "0"))
    except ValueError:
        vnp_amount = -1
    if vnp_amount != payment.amount * 100:
        return VNPayIPNResponse(RspCode="04", Message="Invalid Amount")

    if payment.status != "PENDING":
        db.add(
            PaymentLog(
                payment_id=payment.id,
                event_type="IPN_CALLBACK",
                raw_payload=params,
                is_valid_signature=True,
            )
        )
        await db.commit()
        return VNPayIPNResponse(RspCode="02", Message="Order already confirmed")

    response_code = params.get("vnp_ResponseCode", "")
    txn_status = params.get("vnp_TransactionStatus", "")
    new_status = "PAID" if (response_code == "00" and txn_status == "00") else "FAILED"

    try:
        await notify_order_payment_result(payment.order_id, new_status)
    except Exception:
        return VNPayIPNResponse(RspCode="99", Message="Upstream order sync error")

    payment.status = new_status
    payment.vnp_transaction_no = params.get("vnp_TransactionNo")
    payment.vnp_bank_code = params.get("vnp_BankCode")
    payment.vnp_response_code = response_code
    if new_status == "PAID":
        payment.paid_at = datetime.now(timezone.utc)

    db.add(
        PaymentLog(
            payment_id=payment.id,
            event_type="IPN_CALLBACK",
            raw_payload=params,
            is_valid_signature=True,
        )
    )
    await db.commit()
    return VNPayIPNResponse(RspCode="00", Message="Confirm Success")


@router.get("/admin/all", response_model=PaymentListView)
async def list_all_payments(
    method: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> PaymentListView:
    stmt = select(Payment)
    count_stmt = select(func.count(Payment.id))

    filters = []
    if method:
        filters.append(Payment.method == method.strip().upper())
    if status_filter:
        filters.append(Payment.status == status_filter.strip().upper())
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(Payment.txn_ref.ilike(pattern), Payment.order_code.ilike(pattern)))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    stmt = stmt.order_by(Payment.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    items = list((await db.execute(stmt)).scalars().all())
    return PaymentListView(
        items=[PaymentView.model_validate(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/admin/{payment_id}/confirm-cod", response_model=PaymentView)
async def confirm_cod_payment(
    payment_id: uuid.UUID,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Payment:
    res = await db.execute(select(Payment).where(Payment.id == payment_id).with_for_update())
    payment = res.scalar_one_or_none()
    if payment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch")
    if payment.method != "COD":
        raise AppException(status.HTTP_409_CONFLICT, "NOT_COD_PAYMENT", "Chỉ xác nhận thu hộ cho giao dịch COD")
    if payment.status != "COD_PENDING":
        raise AppException(
            status.HTTP_409_CONFLICT,
            "INVALID_PAYMENT_STATE",
            f"Không thể xác nhận thu hộ khi giao dịch đang ở trạng thái '{payment.status}'",
        )

    await notify_order_payment_result(payment.order_id, "PAID")

    payment.status = "PAID"
    payment.paid_at = datetime.now(timezone.utc)
    db.add(
        PaymentLog(
            payment_id=payment.id,
            event_type="COD_CONFIRM",
            raw_payload={"confirmed_by": "admin"},
            is_valid_signature=True,
        )
    )
    await db.commit()
    await db.refresh(payment)
    return payment


@router.get("/order/{order_id}", response_model=PaymentView)
async def get_payment_by_order(
    order_id: uuid.UUID,
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Payment:
    res = await db.execute(
        select(Payment).where(Payment.order_id == order_id).order_by(Payment.created_at.desc()).limit(1)
    )
    payment = res.scalar_one_or_none()
    if payment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch thanh toán cho đơn hàng này")
    if current_user.role != "admin" and payment.user_id != current_user.id:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Bạn không có quyền xem giao dịch này")
    return payment
