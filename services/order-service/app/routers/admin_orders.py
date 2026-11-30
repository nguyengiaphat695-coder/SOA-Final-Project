import math
import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.clients import cancel_payment_by_order, cancel_shipment_by_order, release_inventory
from app.database import get_db
from app.exceptions import AppException
from app.models import Order
from app.routers.orders import to_order_detail_view
from app.schemas import OrderDetailView, OrderListView, OrderStatusBody
from app.security import TokenUser, require_admin

router = APIRouter(prefix="/api/v1/orders/admin", tags=["Admin Orders"], dependencies=[Depends(require_admin)])


@router.get("/all", response_model=OrderListView)
async def list_all_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> OrderListView:
    stmt = select(Order).options(selectinload(Order.items))
    count_stmt = select(func.count(Order.id))

    filters = []
    if status_filter:
        filters.append(Order.status == status_filter.strip().upper())
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(Order.order_code.ilike(pattern))

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    stmt = stmt.order_by(Order.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    orders = list((await db.execute(stmt)).scalars().all())
    return OrderListView(
        items=[to_order_detail_view(o) for o in orders],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.patch("/{order_id}/status", response_model=OrderDetailView)
async def admin_update_order_status(
    order_id: uuid.UUID,
    payload: OrderStatusBody,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> OrderDetailView:
    res = await db.execute(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id).with_for_update()
    )
    order = res.scalar_one_or_none()
    if order is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng")

    target = payload.status
    if target == "CONFIRMED":
        if order.status != "PENDING_PAYMENT":
            raise AppException(status.HTTP_409_CONFLICT, "INVALID_ORDER_TRANSITION", "Chỉ xác nhận được đơn đang chờ thanh toán")
        if order.payment_method == "VNPAY" and order.payment_status != "PAID":
            raise AppException(status.HTTP_409_CONFLICT, "PAYMENT_REQUIRED", "Đơn VNPay chưa hoàn tất thanh toán")
        order.status = "CONFIRMED"
    elif target == "PROCESSING":
        if order.status != "CONFIRMED":
            raise AppException(status.HTTP_409_CONFLICT, "INVALID_ORDER_TRANSITION", "Chỉ chuyển sang đóng gói từ trạng thái CONFIRMED")
        order.status = "PROCESSING"
    elif target == "CANCELLED":
        if order.status in {"PROCESSING", "SHIPPING", "DELIVERED", "CANCELLED"}:
            raise AppException(
                status.HTTP_409_CONFLICT,
                "INVALID_ORDER_TRANSITION",
                f"Không thể hủy đơn đang ở trạng thái '{order.status}'",
            )
        if order.payment_method == "VNPAY" and order.payment_status == "PAID":
            raise AppException(
                status.HTTP_409_CONFLICT,
                "CANNOT_CANCEL_PAID_VNPAY",
                "Đơn hàng VNPay đã thanh toán không hỗ trợ hủy trực tiếp",
            )
        if not order.inventory_released:
            release_items = [
                {"book_id": str(item.book_id), "quantity": item.quantity}
                for item in order.items
            ]
            await release_inventory(order.order_code, release_items)
        order.status = "CANCELLED"
        order.inventory_released = True
        order.cancel_reason = (payload.reason or "Quản trị viên hủy đơn").strip()
        if order.payment_status == "UNPAID":
            order.payment_status = "CANCELLED"

    await db.commit()
    order_reloaded = (
        await db.execute(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == order_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()

    if target == "CANCELLED":
        try:
            await cancel_shipment_by_order(order_reloaded.id)
        except Exception:
            pass
        try:
            await cancel_payment_by_order(order_reloaded.id)
        except Exception:
            pass

    return to_order_detail_view(order_reloaded)
