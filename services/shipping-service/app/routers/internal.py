import secrets
import uuid
from datetime import date, timedelta
from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.exceptions import AppException
from app.models import Shipment, TrackingEvent
from app.pricing import calculate_shipping_quote
from app.schemas import InternalShipmentCreateBody, MessageView, ShipmentView
from app.security import internal_caller, verify_internal_token

router = APIRouter(prefix="/internal/shipments", tags=["Internal Shipments"], dependencies=[Depends(verify_internal_token)])


@router.post("", response_model=ShipmentView, status_code=status.HTTP_201_CREATED, dependencies=[Depends(internal_caller("order-service"))])
async def create_shipment(payload: InternalShipmentCreateBody, db: AsyncSession = Depends(get_db)) -> Shipment:
    existing_res = await db.execute(
        select(Shipment)
        .options(selectinload(Shipment.tracking_events))
        .where(Shipment.order_id == payload.order_id)
    )
    existing = existing_res.scalar_one_or_none()
    if existing is not None:
        return existing

    zone, _, _, _, max_days = calculate_shipping_quote(
        payload.province,
        payload.item_count,
        payload.subtotal,
    )
    tracking_code = f"SHP3P-{secrets.token_hex(4).upper()}"
    shipment_id = uuid.uuid4()

    shipment = Shipment(
        id=shipment_id,
        tracking_code=tracking_code,
        order_id=payload.order_id,
        order_code=payload.order_code,
        user_id=payload.user_id,
        carrier_name="BookStore3P Express",
        recipient_name=payload.recipient_name,
        recipient_phone=payload.recipient_phone,
        province=payload.province,
        full_address=payload.full_address,
        zone=zone,
        shipping_fee=payload.shipping_fee,
        status="READY_TO_SHIP",
        estimated_delivery_date=date.today() + timedelta(days=max_days),
    )
    db.add(shipment)
    await db.flush()

    db.add(
        TrackingEvent(
            shipment_id=shipment_id,
            status="READY_TO_SHIP",
            location="Kho trung tâm BookStore3P",
            description="Vận đơn đã được tạo và sẵn sàng bàn giao cho đơn vị vận chuyển",
            created_by="system",
        )
    )
    await db.commit()

    res = await db.execute(
        select(Shipment)
        .options(selectinload(Shipment.tracking_events))
        .where(Shipment.id == shipment_id)
        .execution_options(populate_existing=True)
    )
    return res.scalar_one()


@router.post("/order/{order_id}/cancel", response_model=MessageView, dependencies=[Depends(internal_caller("order-service"))])
async def cancel_shipment_by_order(order_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> MessageView:
    res = await db.execute(select(Shipment).where(Shipment.order_id == order_id).with_for_update())
    shipment = res.scalar_one_or_none()
    if shipment is None:
        return MessageView(message="Đơn hàng chưa có vận đơn cần hủy")
    if shipment.status == "CANCELLED":
        return MessageView(message="Vận đơn đã được hủy trước đó")
    if shipment.status != "READY_TO_SHIP":
        raise AppException(
            status.HTTP_409_CONFLICT,
            "SHIPMENT_CANNOT_CANCEL",
            f"Không thể hủy vận đơn đang ở trạng thái '{shipment.status}'",
        )

    shipment.status = "CANCELLED"
    db.add(
        TrackingEvent(
            shipment_id=shipment.id,
            status="CANCELLED",
            location="Hệ thống BookStore3P",
            description="Vận đơn đã bị hủy do đơn hàng bị hủy trước khi giao",
            created_by="system",
        )
    )
    await db.commit()
    return MessageView(message="Đã hủy vận đơn thành công")
