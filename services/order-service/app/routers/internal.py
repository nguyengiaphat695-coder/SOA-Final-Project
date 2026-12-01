import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.clients import cancel_payment_by_order, create_shipment, mark_cod_paid, release_inventory
from app.database import get_db
from app.exceptions import AppException
from app.models import Order
from app.schemas import InternalDeliveryResultBody, InternalPaymentResultBody, MessageView
from app.security import internal_caller, verify_internal_token

router = APIRouter(prefix="/internal/orders", tags=["Internal Orders"], dependencies=[Depends(verify_internal_token)])


@router.post("/{order_id}/payment-result", response_model=MessageView, dependencies=[Depends(internal_caller("payment-service"))])
async def sync_payment_result(
    order_id: uuid.UUID,
    payload: InternalPaymentResultBody,
    db: AsyncSession = Depends(get_db),
) -> MessageView:
    res = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id).with_for_update()
    )
    order = res.scalar_one_or_none()
    if order is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")

    if payload.status == "PAID":
        if order.payment_method == "COD":
            if order.status == "CANCELLED":
                raise AppException(
                    status.HTTP_409_CONFLICT,
                    "INVALID_ORDER_STATE",
                    "Không thể xác nhận thanh toán cho đơn COD đã hủy",
                )
            if order.payment_status == "PAID":
                return MessageView(message="Đơn hàng COD đã được xác nhận thanh toán trước đó")
            order.payment_status = "PAID"
            await db.commit()
            return MessageView(message="Đã cập nhật trạng thái thanh toán COD thành PAID")

        if order.payment_status == "PAID":
            return MessageView(message="Đơn hàng đã được xác nhận thanh toán trước đó")

        if order.status != "PENDING_PAYMENT":
            raise AppException(
                status.HTTP_409_CONFLICT,
                "INVALID_ORDER_STATE",
                f"Không thể chốt thanh toán cho đơn đang ở trạng thái '{order.status}'",
            )

        total_quantity = sum(item.quantity for item in order.items)
        full_addr = f"{order.street_address}, {order.ward}, {order.district}, {order.province}"
        shipment_payload = {
            "order_id": str(order.id),
            "order_code": order.order_code,
            "user_id": str(order.user_id),
            "recipient_name": order.recipient_name,
            "recipient_phone": order.recipient_phone,
            "province": order.province,
            "full_address": full_addr,
            "item_count": max(1, total_quantity),
            "subtotal": order.subtotal,
            "shipping_fee": order.shipping_fee,
        }

        order.status = "CONFIRMED"
        order.payment_status = "PAID"
        await db.commit()

        try:
            await create_shipment(shipment_payload)
        except Exception:
            pass
        return MessageView(message="Đã xác nhận thanh toán và kích hoạt tạo vận đơn")

    if order.status == "CANCELLED" and order.inventory_released:
        return MessageView(message="Đơn hàng đã được hủy và hoàn kho trước đó")

    if order.status != "PENDING_PAYMENT":
        raise AppException(
            status.HTTP_409_CONFLICT,
            "INVALID_ORDER_STATE",
            f"Không thể hủy đơn do thanh toán thất bại từ trạng thái '{order.status}'",
        )

    if not order.inventory_released:
        release_items = [
            {"book_id": str(item.book_id), "quantity": item.quantity}
            for item in order.items
        ]
        await release_inventory(order.order_code, release_items)

    order.status = "CANCELLED"
    order.payment_status = "FAILED"
    order.inventory_released = True
    order.cancel_reason = "Thanh toán VNPay thất bại hoặc đã hủy"
    await db.commit()
    return MessageView(message="Đã hủy đơn hàng và hoàn tồn kho do thanh toán thất bại")


@router.post("/{order_id}/delivery-result", response_model=MessageView, dependencies=[Depends(internal_caller("shipping-service"))])
async def sync_delivery_result(
    order_id: uuid.UUID,
    payload: InternalDeliveryResultBody,
    db: AsyncSession = Depends(get_db),
) -> MessageView:
    res = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id).with_for_update()
    )
    order = res.scalar_one_or_none()
    if order is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")

    if order.status == "CANCELLED":
        raise AppException(
            status.HTTP_409_CONFLICT,
            "INVALID_ORDER_STATE",
            "Không thể đồng bộ vận chuyển cho đơn hàng đã hủy",
        )

    target = payload.status
    if target == "PROCESSING":
        if order.status == "CONFIRMED":
            order.status = "PROCESSING"
    elif target == "SHIPPING":
        if order.status in {"CONFIRMED", "PROCESSING"}:
            order.status = "SHIPPING"
    elif target == "DELIVERED":
        if order.status in {"CONFIRMED", "PROCESSING", "SHIPPING"}:
            order.status = "DELIVERED"
        if order.status == "DELIVERED" and order.payment_method == "COD" and order.payment_status != "PAID":
            await mark_cod_paid(order.id)
            order.payment_status = "PAID"
    elif target == "RETURNED":
        if not order.inventory_released:
            release_items = [
                {"book_id": str(item.book_id), "quantity": item.quantity}
                for item in order.items
            ]
            await release_inventory(order.order_code, release_items)
        order.status = "CANCELLED"
        order.inventory_released = True
        order.cancel_reason = "Giao hàng thất bại / Hoàn hàng"
        if order.payment_method == "COD" and order.payment_status == "UNPAID":
            order.payment_status = "CANCELLED"
            try:
                await cancel_payment_by_order(order.id)
            except Exception:
                pass

    await db.commit()
    return MessageView(message="Đã đồng bộ trạng thái giao hàng")
