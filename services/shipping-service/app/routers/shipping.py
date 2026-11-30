import uuid
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.exceptions import AppException
from app.models import Shipment
from app.pricing import calculate_shipping_quote
from app.schemas import ShipmentView, ShippingCalculateBody, ShippingCalculateView
from app.security import TokenUser, get_current_user

router = APIRouter(prefix="/api/v1", tags=["Shipping & Tracking"])


@router.post("/shipping/calculate", response_model=ShippingCalculateView)
async def calculate_shipping(payload: ShippingCalculateBody) -> ShippingCalculateView:
    zone, fee, is_free, estimated_days, _ = calculate_shipping_quote(
        payload.province,
        payload.item_count,
        payload.subtotal,
    )
    return ShippingCalculateView(
        zone=zone,
        shipping_fee=fee,
        is_free_shipping=is_free,
        estimated_days=estimated_days,
    )


@router.get("/shipments/order/{order_id}", response_model=ShipmentView)
async def get_shipment_by_order(
    order_id: uuid.UUID,
    current_user: TokenUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Shipment:
    res = await db.execute(
        select(Shipment)
        .options(selectinload(Shipment.tracking_events))
        .where(Shipment.order_id == order_id)
    )
    shipment = res.scalar_one_or_none()
    if shipment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "SHIPMENT_NOT_FOUND", "Đơn hàng chưa có thông tin vận đơn")
    if current_user.role != "admin" and shipment.user_id != current_user.id:
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Bạn không có quyền theo dõi vận đơn này")
    return shipment


@router.get("/shipments/track/{tracking_code}", response_model=ShipmentView)
async def track_by_code(
    tracking_code: str,
    db: AsyncSession = Depends(get_db),
) -> Shipment:
    res = await db.execute(
        select(Shipment)
        .options(selectinload(Shipment.tracking_events))
        .where(Shipment.tracking_code == tracking_code.strip())
    )
    shipment = res.scalar_one_or_none()
    if shipment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "SHIPMENT_NOT_FOUND", "Không tìm thấy mã vận đơn")
    return shipment
