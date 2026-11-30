import math
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.clients import sync_order_delivery_result
from app.database import get_db
from app.exceptions import AppException
from app.models import Shipment, TrackingEvent
from app.schemas import ShipmentListView, ShipmentStatusBody, ShipmentView
from app.security import TokenUser, require_admin

router = APIRouter(prefix="/api/v1/shipments/admin", tags=["Admin Shipments"], dependencies=[Depends(require_admin)])

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "READY_TO_SHIP": {"PICKED_UP"},
    "PICKED_UP": {"IN_TRANSIT"},
    "IN_TRANSIT": {"OUT_FOR_DELIVERY"},
    "OUT_FOR_DELIVERY": {"DELIVERED", "RETURNED"},
}

SHIPMENT_TO_ORDER_STATUS: dict[str, str] = {
    "PICKED_UP": "PROCESSING",
    "IN_TRANSIT": "SHIPPING",
    "OUT_FOR_DELIVERY": "SHIPPING",
    "DELIVERED": "DELIVERED",
    "RETURNED": "RETURNED",
}


@router.get("/all", response_model=ShipmentListView)
async def list_all_shipments(
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> ShipmentListView:
    stmt = select(Shipment).options(selectinload(Shipment.tracking_events))
    count_stmt = select(func.count(Shipment.id))

    filters = []
    if status_filter:
        filters.append(Shipment.status == status_filter.strip().upper())
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Shipment.tracking_code.ilike(pattern),
                Shipment.order_code.ilike(pattern),
                Shipment.recipient_name.ilike(pattern),
            )
        )

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = int((await db.execute(count_stmt)).scalar_one())
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    stmt = stmt.order_by(Shipment.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    items = list((await db.execute(stmt)).scalars().all())
    return ShipmentListView(
        items=[ShipmentView.model_validate(s) for s in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.patch("/{shipment_id}/status", response_model=ShipmentView)
async def update_shipment_status(
    shipment_id: uuid.UUID,
    payload: ShipmentStatusBody,
    _: TokenUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Shipment:
    res = await db.execute(
        select(Shipment)
        .options(selectinload(Shipment.tracking_events))
        .where(Shipment.id == shipment_id)
        .with_for_update()
    )
    shipment = res.scalar_one_or_none()
    if shipment is None:
        raise AppException(status.HTTP_404_NOT_FOUND, "SHIPMENT_NOT_FOUND", "Không tìm thấy vận đơn")

    allowed = ALLOWED_TRANSITIONS.get(shipment.status, set())
    if payload.status not in allowed:
        raise AppException(
            status.HTTP_409_CONFLICT,
            "INVALID_SHIPMENT_TRANSITION",
            f"Không thể chuyển vận đơn từ '{shipment.status}' sang '{payload.status}'",
        )

    order_sync_status = SHIPMENT_TO_ORDER_STATUS[payload.status]
    await sync_order_delivery_result(shipment.order_id, order_sync_status)

    shipment.status = payload.status
    if payload.status == "DELIVERED":
        shipment.delivered_at = datetime.now(timezone.utc)

    event = TrackingEvent(
        shipment_id=shipment.id,
        status=payload.status,
        location=payload.location.strip() if payload.location else shipment.province,
        description=payload.description.strip(),
        created_by="admin",
    )
    db.add(event)
    await db.commit()

    refreshed = await db.execute(
        select(Shipment)
        .options(selectinload(Shipment.tracking_events))
        .where(Shipment.id == shipment_id)
        .execution_options(populate_existing=True)
    )
    return refreshed.scalar_one()
