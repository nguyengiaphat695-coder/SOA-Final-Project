import secrets
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from app.database import get_db
from app.exceptions import AppException
from app.models import Payment, PaymentLog
from app.schemas import InternalPaymentCreateBody, InternalPaymentCreateView, MessageView
from app.security import internal_caller, verify_internal_token
from app.vnpay_adapter import build_vnpay_payment_url

router = APIRouter(prefix="/internal/payments", tags=["Internal Payments"], dependencies=[Depends(verify_internal_token)])


@router.post("", response_model=InternalPaymentCreateView, status_code=status.HTTP_201_CREATED, dependencies=[Depends(internal_caller("order-service"))])
async def create_payment(payload: InternalPaymentCreateBody, db: AsyncSession = Depends(get_db)) -> InternalPaymentCreateView:
    existing_res = await db.execute(select(Payment).where(Payment.idempotency_key == payload.idempotency_key))
    existing = existing_res.scalar_one_or_none()
    if existing is not None:
        if existing.order_id != payload.order_id or existing.amount != payload.amount:
            raise AppException(status.HTTP_409_CONFLICT, "IDEMPOTENCY_CONFLICT", "Idempotency-Key đã được dùng cho giao dịch khác")
        return InternalPaymentCreateView(
            id=existing.id,
            txn_ref=existing.txn_ref,
            order_id=existing.order_id,
            method=existing.method,
            amount=existing.amount,
            status=existing.status,
            payment_url=existing.payment_url,
        )

    txn_ref = f"PAY3P{datetime.now(timezone.utc).strftime('%y%m%d%H%M%S')}{secrets.token_hex(3).upper()}"
    initial_status = "PENDING" if payload.method == "VNPAY" else "COD_PENDING"
    payment_url = None
    if payload.method == "VNPAY":
        if not get_settings().vnpay_configured:
            raise AppException(
                status.HTTP_409_CONFLICT,
                "VNPAY_NOT_CONFIGURED",
                "Thanh toán VNPay chưa được cấu hình, vui lòng chọn thanh toán khi nhận hàng (COD)",
            )
        payment_url = build_vnpay_payment_url(
            txn_ref=txn_ref,
            amount=payload.amount,
            order_code=payload.order_code,
            client_ip=payload.client_ip,
        )

    payment = Payment(
        txn_ref=txn_ref,
        order_id=payload.order_id,
        order_code=payload.order_code,
        user_id=payload.user_id,
        method=payload.method,
        amount=payload.amount,
        status=initial_status,
        idempotency_key=payload.idempotency_key,
        payment_url=payment_url,
    )
    db.add(payment)
    await db.flush()

    db.add(
        PaymentLog(
            payment_id=payment.id,
            event_type="CREATE_URL",
            raw_payload={
                "method": payload.method,
                "amount": payload.amount,
                "txn_ref": txn_ref,
            },
            is_valid_signature=True,
        )
    )
    await db.commit()
    await db.refresh(payment)

    return InternalPaymentCreateView(
        id=payment.id,
        txn_ref=payment.txn_ref,
        order_id=payment.order_id,
        method=payment.method,
        amount=payment.amount,
        status=payment.status,
        payment_url=payment.payment_url,
    )


@router.post("/order/{order_id}/cod-paid", response_model=MessageView, dependencies=[Depends(internal_caller("order-service"))])
async def mark_cod_paid(order_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> MessageView:
    res = await db.execute(
        select(Payment)
        .where(Payment.order_id == order_id, Payment.method == "COD")
        .order_by(Payment.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    payment = res.scalar_one_or_none()
    if payment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "PAYMENT_NOT_FOUND", "Không tìm thấy giao dịch COD cho đơn hàng")
    if payment.status == "PAID":
        return MessageView(message="Giao dịch COD đã thanh toán trước đó")
    if payment.status != "COD_PENDING":
        raise AppException(status.HTTP_409_CONFLICT, "INVALID_PAYMENT_STATE", "Trạng thái giao dịch không cho phép chốt thu hộ")

    payment.status = "PAID"
    payment.paid_at = datetime.now(timezone.utc)
    db.add(
        PaymentLog(
            payment_id=payment.id,
            event_type="COD_CONFIRM",
            raw_payload={"confirmed_by": "shipping_delivered"},
            is_valid_signature=True,
        )
    )
    await db.commit()
    return MessageView(message="Đã chốt thanh toán COD thành công")


@router.post("/order/{order_id}/cancel", response_model=MessageView, dependencies=[Depends(internal_caller("order-service"))])
async def cancel_payment_by_order(order_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> MessageView:
    res = await db.execute(
        select(Payment)
        .where(Payment.order_id == order_id)
        .order_by(Payment.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    payment = res.scalar_one_or_none()
    if payment is None:
        return MessageView(message="Không có giao dịch cần hủy")
    if payment.status in {"CANCELLED", "FAILED"}:
        return MessageView(message="Giao dịch đã đóng trước đó")
    if payment.status == "PAID":
        raise AppException(status.HTTP_409_CONFLICT, "PAYMENT_ALREADY_PAID", "Không thể hủy giao dịch đã thanh toán")

    payment.status = "CANCELLED"
    db.add(
        PaymentLog(
            payment_id=payment.id,
            event_type="CANCEL",
            raw_payload={"reason": "order_cancelled"},
            is_valid_signature=True,
        )
    )
    await db.commit()
    return MessageView(message="Đã hủy giao dịch thanh toán chờ")
